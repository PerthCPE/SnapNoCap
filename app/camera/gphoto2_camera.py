"""Sony ZV-E10 camera driver via gphoto2 CLI with USB PTP lock arbitration.

Designed for Raspberry Pi 3 connected to Sony ZV-E10 (USB ID 054c:0d97) over a
single USB-C cable in PC Remote mode:
- Live View writes preview JPEGs to /dev/shm (RAM disk) to avoid SD card wear.
- A threading.Lock + capture_pending Event guarantees Live View yields the USB
  bus immediately before shutter capture so PTP commands never collide.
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


class GPhoto2Camera(BaseCamera):
    """Controls Sony ZV-E10 over USB-C PC Remote using gphoto2."""

    def __init__(self, gphoto2_bin: str = "gphoto2"):
        self._bin = gphoto2_bin
        self._usb_lock = threading.Lock()
        self._capture_pending = threading.Event()
        self._last_frame: bytes | None = None

        # Prefer RAM disk (/dev/shm) on Raspberry Pi 3 for zero SD wear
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
            # First two lines are header ("Model Port" and "----")
            return len(lines) > 2
        except Exception as exc:
            logger.debug("gphoto2 auto-detect failed: %s", exc)
            return False

    def get_preview_frame(self) -> bytes | None:
        """Grab one Live View frame; immediately yields if shutter capture is requested."""
        if self._capture_pending.is_set():
            return self._last_frame

        acquired = self._usb_lock.acquire(blocking=False)
        if not acquired:
            return self._last_frame

        try:
            if self._capture_pending.is_set():
                return self._last_frame

            res = subprocess.run(
                [
                    self._bin,
                    "--capture-preview",
                    "--force-overwrite",
                    f"--filename={self._preview_path}",
                ],
                capture_output=True,
                timeout=4,
                check=False,
            )
            thumb_path = self._preview_dir / f"thumb_{self._preview_path.name}"
            actual = (
                thumb_path
                if thumb_path.exists()
                else (self._preview_path if self._preview_path.exists() else None)
            )
            if res.returncode == 0 and actual is not None:
                data = actual.read_bytes()
                if data:
                    self._last_frame = data
            else:
                stderr = res.stderr.decode("utf-8", errors="ignore").strip()
                if stderr:
                    logger.debug("gphoto2 preview warning: %s", stderr)
            return self._last_frame
        except subprocess.TimeoutExpired:
            logger.warning("gphoto2 preview timed out")
            return self._last_frame
        except Exception as exc:
            logger.warning("gphoto2 preview error: %s", exc)
            return self._last_frame
        finally:
            self._usb_lock.release()

    def capture_image(self, output_path: Path, shot_index: int = 1) -> Path:
        """Pause Live View, acquire USB bus, trigger shutter & download full-res JPEG."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        self._capture_pending.set()
        try:
            with self._usb_lock:
                # Brief settle delay so Sony ZV-E10 exits preview cleanly
                time.sleep(0.08)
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
