"""Sony ZV-E10 camera driver via gphoto2 CLI with persistent MJPEG Live View + USB PTP arbitration.

Designed for Raspberry Pi 3 connected to Sony ZV-E10 (USB ID 054c:0d97) over a
single USB-C cable in PC Remote mode:
- Live View uses a persistent `gphoto2 --capture-movie --stdout` stream parsed in RAM
  (15-25 FPS smooth preview, zero SD wear, no repeated USB PTP reconnect freezes).
- Before shutter capture (`capture_image`), the stream subprocess is cleanly stopped
  so USB PTP is released immediately for full 24MP `--capture-image-and-download`.
- Automatically falls back to `--capture-preview` if a camera does not support `--capture-movie`.
"""

from __future__ import annotations

import logging
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from app.camera.base import BaseCamera, CameraError

logger = logging.getLogger(__name__)

_JPEG_SOI = b"\xff\xd8"
_JPEG_EOI = b"\xff\xd9"


class GPhoto2Camera(BaseCamera):
    """Controls Sony ZV-E10 over USB-C PC Remote using gphoto2."""

    def __init__(self, gphoto2_bin: str = "gphoto2"):
        self._bin = gphoto2_bin
        self._usb_lock = threading.Lock()
        self._capture_pending = threading.Event()
        self._stop_stream_event = threading.Event()

        self._frame_lock = threading.Lock()
        self._last_frame: bytes | None = None
        self._last_frame_ts: float = 0.0

        self._movie_proc: subprocess.Popen | None = None
        self._movie_thread: threading.Thread | None = None
        self._movie_supported: bool = True

        shm = Path("/dev/shm")
        self._preview_dir = shm if shm.exists() and os.access(shm, os.W_OK) else Path(tempfile.gettempdir())
        self._preview_path = self._preview_dir / "photobooth_liveview.jpg"

    @property
    def driver_name(self) -> str:
        return "gphoto2 (Sony ZV-E10)"

    def is_connected(self) -> bool:
        try:
            res = subprocess.run(
                [self._bin, "--auto-detect"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if res.returncode != 0:
                return False
            lines = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
            return len(lines) > 2
        except Exception as exc:
            logger.debug("gphoto2 auto-detect failed: %s", exc)
            return False

    # ------------------------------------------------------------------
    # Persistent MJPEG Live View (`gphoto2 --capture-movie --stdout`)
    # ------------------------------------------------------------------
    def _start_movie_stream(self) -> None:
        if self._movie_thread is not None and self._movie_thread.is_alive():
            return
        self._stop_stream_event.clear()
        self._movie_thread = threading.Thread(
            target=self._movie_reader_loop,
            daemon=True,
            name="gphoto2-liveview-stream",
        )
        self._movie_thread.start()

    def _stop_movie_stream(self) -> None:
        self._stop_stream_event.set()
        proc = self._movie_proc
        self._movie_proc = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                    proc.wait(timeout=1.0)
                except Exception:
                    pass
        t = self._movie_thread
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=1.5)
        self._movie_thread = None

    def _movie_reader_loop(self) -> None:
        """Read continuous JPEG frames from `gphoto2 --capture-movie --stdout`."""
        while not self._stop_stream_event.is_set() and not self._capture_pending.is_set():
            proc: subprocess.Popen | None = None
            got_any_frame = False
            try:
                proc = subprocess.Popen(
                    [self._bin, "--capture-movie", "--stdout"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    bufsize=0,
                )
                self._movie_proc = proc
                assert proc.stdout is not None
                buf = bytearray()

                while not self._stop_stream_event.is_set() and not self._capture_pending.is_set():
                    chunk = proc.stdout.read(16384)
                    if not chunk:
                        break
                    buf.extend(chunk)

                    # Extract the latest complete JPEG frame (FFD8 ... FFD9)
                    while True:
                        soi = buf.find(_JPEG_SOI)
                        if soi < 0:
                            if len(buf) > 65536:
                                buf.clear()
                            break
                        if soi > 0:
                            del buf[:soi]
                        eoi = buf.find(_JPEG_EOI, 2)
                        if eoi < 0:
                            if len(buf) > 2_000_000:
                                buf.clear()
                            break
                        frame = bytes(buf[: eoi + 2])
                        del buf[: eoi + 2]
                        if len(frame) > 1000:
                            got_any_frame = True
                            with self._frame_lock:
                                self._last_frame = frame
                                self._last_frame_ts = time.monotonic()
            except Exception as exc:
                logger.warning("gphoto2 movie stream error: %s", exc)
            finally:
                if proc is not None:
                    try:
                        proc.terminate()
                        proc.wait(timeout=1.0)
                    except Exception:
                        try:
                            proc.kill()
                        except Exception:
                            pass
                    if self._movie_proc is proc:
                        self._movie_proc = None

            if self._stop_stream_event.is_set() or self._capture_pending.is_set():
                break

            # If stream exited immediately without a single frame, pause briefly before retry
            if not got_any_frame:
                time.sleep(0.8)
            else:
                time.sleep(0.15)

    def _capture_single_preview_cli(self) -> bytes | None:
        """Fallback single-frame preview via `gphoto2 --capture-preview` (deletes stale files first)."""
        if not self._usb_lock.acquire(blocking=False):
            return self._last_frame
        try:
            thumb_path = self._preview_dir / f"thumb_{self._preview_path.name}"
            for stale in (self._preview_path, thumb_path):
                try:
                    if stale.exists():
                        stale.unlink()
                except OSError:
                    pass

            res = subprocess.run(
                [
                    self._bin,
                    "--capture-preview",
                    "--force-overwrite",
                    f"--filename={self._preview_path}",
                ],
                cwd=str(self._preview_dir),
                capture_output=True,
                timeout=4,
                check=False,
            )
            default_cwd_file = self._preview_dir / "capture_preview.jpg"
            actual = next(
                (p for p in (thumb_path, self._preview_path, default_cwd_file) if p.exists()),
                None,
            )
            if res.returncode == 0 and actual is not None:
                data = actual.read_bytes()
                if data:
                    with self._frame_lock:
                        self._last_frame = data
                        self._last_frame_ts = time.monotonic()
            return self._last_frame
        except Exception as exc:
            logger.debug("gphoto2 single preview warning: %s", exc)
            return self._last_frame
        finally:
            self._usb_lock.release()

    def get_preview_frame(self) -> bytes | None:
        """Return latest Live View JPEG frame from persistent movie stream."""
        if self._capture_pending.is_set():
            with self._frame_lock:
                return self._last_frame

        if self._movie_supported:
            self._start_movie_stream()
            with self._frame_lock:
                return self._last_frame

        return self._capture_single_preview_cli()

    def capture_image(self, output_path: Path, shot_index: int = 1) -> Path:
        """Stop Live View stream, acquire USB bus, trigger shutter & download full-res JPEG."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        self._capture_pending.set()
        try:
            self._stop_movie_stream()
            with self._usb_lock:
                # Brief settle delay so Sony ZV-E10 exits Live View PTP cleanly
                time.sleep(0.12)
                cmd = [
                    self._bin,
                    "--capture-image-and-download",
                    "--force-overwrite",
                    f"--filename={output_path}",
                ]
                res = subprocess.run(
                    cmd,
                    capture_output=True,
                    timeout=20,
                    check=False,
                )
                if res.returncode != 0 or not output_path.exists():
                    stderr = res.stderr.decode("utf-8", errors="ignore").strip()
                    stdout = res.stdout.decode("utf-8", errors="ignore").strip()
                    raise CameraError(
                        f"gphoto2 capture failed (code {res.returncode}): {stderr or stdout}"
                    )
                logger.info("Captured shot #%d -> %s", shot_index, output_path)
                return output_path
        except subprocess.TimeoutExpired as exc:
            raise CameraError("Sony ZV-E10 shutter capture timed out (20s)") from exc
        finally:
            self._capture_pending.clear()

    def set_streaming(self, active: bool) -> None:
        if not active:
            self._stop_movie_stream()

    def close(self) -> None:
        self._stop_movie_stream()
