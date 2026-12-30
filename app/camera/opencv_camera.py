"""Real USB / UVC Camera driver using OpenCV (supports Sony ZV-E10 USB Streaming on Windows & Pi 3)."""

from __future__ import annotations

import logging
import platform
import threading
import time
from pathlib import Path
from typing import Any

from app.camera.base import BaseCamera, CameraError

logger = logging.getLogger(__name__)

_SONY_KEYWORDS = ("zv-e10", "sony", "ilce")
_VIRTUAL_KEYWORDS = (
    "obs",
    "virtual",
    "lsvcam",
    "snap camera",
    "manycam",
    "ndi",
    "screen-capture",
    "bcm2835-codec",
    "bcm2835-isp",
    "rpivid",
    "pispbe",
    "unicam",
)


def _is_sony(name: str) -> bool:
    low = name.lower()
    return any(k in low for k in _SONY_KEYWORDS)


def _is_virtual(name: str) -> bool:
    low = name.lower()
    return any(k in low for k in _VIRTUAL_KEYWORDS)


def _list_dshow_devices_windows() -> list[tuple[int, str]]:
    """Return exact (index, name) pairs matching cv2.CAP_DSHOW on Windows."""
    try:
        from pygrabber.dshow_graph import FilterGraph

        graph = FilterGraph()
        devices = graph.get_input_devices()
        return [(i, name) for i, name in enumerate(devices)]
    except Exception as exc:
        logger.debug("pygrabber DirectShow enumeration unavailable: %s", exc)
        return []


def _list_v4l2_devices_linux() -> list[tuple[int, str]]:
    """Return (index, name) pairs from /sys/class/video4linux on Raspberry Pi / Linux."""
    v4l_dir = Path("/sys/class/video4linux")
    if not v4l_dir.exists():
        return []
    devices: list[tuple[int, str]] = []
    for entry in sorted(v4l_dir.glob("video*")):
        suffix = entry.name.replace("video", "")
        if not suffix.isdigit():
            continue
        idx = int(suffix)
        name_file = entry / "name"
        name = name_file.read_text(encoding="utf-8", errors="ignore").strip() if name_file.exists() else f"video{idx}"
        devices.append((idx, name))
    return devices


def probe_opencv_cameras(include_virtual: bool = False) -> list[dict[str, Any]]:
    """List available real USB/UVC cameras with exact names (filtering out OBS/Virtual cameras)."""
    try:
        import cv2
    except ImportError:
        return []

    is_win = platform.system() == "Windows"
    named_devices = _list_dshow_devices_windows() if is_win else _list_v4l2_devices_linux()

    # If exact device enumeration succeeded, return matched real cameras directly
    if named_devices:
        found: list[dict[str, Any]] = []
        for idx, name in named_devices:
            if not include_virtual and _is_virtual(name):
                continue
            found.append(
                {
                    "index": idx,
                    "name": f"{name} (#{idx})",
                    "raw_name": name,
                    "is_sony": _is_sony(name),
                    "is_virtual": _is_virtual(name),
                }
            )
        # Put Sony cameras at the very top of the list
        found.sort(key=lambda c: (not c["is_sony"], c["index"]))
        return found

    # Generic fallback probing if OS enumeration is unavailable
    backend = cv2.CAP_DSHOW if is_win else cv2.CAP_ANY
    fallback: list[dict[str, Any]] = []
    for idx in range(5):
        cap = cv2.VideoCapture(idx, backend)
        if cap.isOpened():
            ok, frame = cap.read()
            cap.release()
            if ok and frame is not None and frame.size > 0:
                fallback.append(
                    {
                        "index": idx,
                        "name": f"Camera #{idx}",
                        "raw_name": f"Camera #{idx}",
                        "is_sony": False,
                        "is_virtual": False,
                    }
                )
        else:
            cap.release()
    return fallback


class OpenCVCamera(BaseCamera):
    """Controls Sony ZV-E10 (in USB Streaming UVC mode) or any real USB camera via OpenCV."""

    def __init__(self, device_index: int = -1, width: int = 1280, height: int = 720):
        try:
            import cv2  # noqa: F401
        except ImportError as exc:
            raise CameraError("opencv-python-headless is not installed") from exc

        self._cv2 = __import__("cv2")
        self._width = width
        self._height = height
        self._lock = threading.Lock()
        self._cap: Any = None
        self._last_frame_bgr: Any = None
        self._last_frame_seq: int = 0
        self._last_jpeg: bytes | None = None
        self._last_jpeg_seq: int = -1
        self._stop_event = threading.Event()
        self._stream_active = threading.Event()
        self._stream_active.set()
        self._need_flush = False
        self._reader_thread: threading.Thread | None = None

        self._device_index, self._label = self._resolve_device(device_index)
        self._open_stream()

    def _resolve_device(self, requested_index: int) -> tuple[int, str]:
        cameras = probe_opencv_cameras(include_virtual=False)

        if requested_index >= 0:
            for c in cameras:
                if c["index"] == requested_index:
                    return int(c["index"]), str(c["name"])
            return requested_index, f"USB Camera #{requested_index}"

        if not cameras:
            raise CameraError("ไม่พบกล้องจริง (Sony ZV-E10 / USB Camera) ที่เชื่อมต่ออยู่")

        # Always prioritize Sony ZV-E10 first; never pick virtual cameras
        sony_cams = [c for c in cameras if c["is_sony"]]
        chosen = sony_cams[0] if sony_cams else cameras[0]
        return int(chosen["index"]), str(chosen["name"])

    def _open_stream(self) -> None:
        is_win = platform.system() == "Windows"
        backend = self._cv2.CAP_DSHOW if is_win else self._cv2.CAP_V4L2
        cap = self._cv2.VideoCapture(self._device_index, backend)
        if not cap.isOpened():
            cap = self._cv2.VideoCapture(self._device_index)
        if not cap.isOpened():
            raise CameraError(f"ไม่สามารถเปิดกล้อง {self._label} (index={self._device_index}) ได้")

        # On Linux/Pi 3 USB 2.0, force MJPG + buffer size 1 so Sony ZV-E10 streams smoothly without freezing
        if not is_win:
            try:
                cap.set(self._cv2.CAP_PROP_FOURCC, self._cv2.VideoWriter_fourcc(*"MJPG"))
                cap.set(self._cv2.CAP_PROP_BUFFERSIZE, 1)
            except Exception:
                pass
        cap.set(self._cv2.CAP_PROP_FRAME_WIDTH, self._width)
        cap.set(self._cv2.CAP_PROP_FRAME_HEIGHT, self._height)
        cap.set(self._cv2.CAP_PROP_BUFFERSIZE, 1)

        # Warm up a few frames so auto-exposure settles
        for _ in range(3):
            ok, frame = cap.read()
            if ok and frame is not None:
                self._last_frame_bgr = frame

        self._cap = cap
        self._stop_event.clear()
        self._reader_thread = threading.Thread(
            target=self._reader_loop,
            daemon=True,
            name=f"opencv-cam-{self._device_index}",
        )
        self._reader_thread.start()
        logger.info("Opened real OpenCV camera: %s (index=%d)", self._label, self._device_index)

    def set_streaming(self, active: bool) -> None:
        """Pause background USB reading completely (0% CPU) when outside Setup/Shooting screens."""
        if active:
            if not self._stream_active.is_set():
                self._need_flush = True
            self._stream_active.set()
        else:
            self._stream_active.clear()

    def _reader_loop(self) -> None:
        """Read USB camera frames ONLY when streaming is active (0% CPU on Welcome/Selecting/Decorate/Done)."""
        is_arm = platform.system() == "Linux" and platform.machine().lower() in ("armv7l", "armv6l", "aarch64")
        min_interval = 0.068 if is_arm else 0.03  # ~14-15 FPS on Pi 3, ~30 FPS on desktop
        while not self._stop_event.is_set():
            if not self._stream_active.is_set():
                self._stream_active.wait(timeout=0.25)
                continue
            cap = self._cap
            if cap is None or not cap.isOpened():
                time.sleep(0.1)
                continue
            t0 = time.monotonic()
            # Flush 2 buffered stale frames right after resuming from pause
            if self._need_flush:
                self._need_flush = False
                for _ in range(2):
                    cap.grab()
            ok, frame = cap.read()
            if ok and frame is not None:
                with self._lock:
                    self._last_frame_bgr = frame
                    self._last_frame_seq += 1
            else:
                time.sleep(0.05)
                continue
            elapsed = time.monotonic() - t0
            if elapsed < min_interval:
                time.sleep(min_interval - elapsed)

    @property
    def driver_name(self) -> str:
        return f"Real Camera: {self._label}"

    @property
    def device_index(self) -> int:
        return self._device_index

    def is_connected(self) -> bool:
        return self._cap is not None and bool(self._cap.isOpened())

    def get_preview_bgr(self, max_width: int = 480) -> Any:
        """Zero-JPEG-encode fast path: return latest BGR frame resized via C++ OpenCV."""
        with self._lock:
            frame = self._last_frame_bgr
        if frame is None:
            return None
        h, w = frame.shape[:2]
        if max_width > 0 and w > max_width:
            nh = max(1, int(round(h * (max_width / w))))
            is_arm = platform.system() == "Linux" and platform.machine().lower() in ("armv7l", "armv6l", "aarch64")
            interp = self._cv2.INTER_NEAREST if is_arm else self._cv2.INTER_LINEAR
            return self._cv2.resize(frame, (max_width, nh), interpolation=interp)
        return frame.copy()

    def grab_latest_bgr(self) -> Any:
        """Return a fresh full-resolution BGR NumPy copy directly from RAM (Zero-Disk-Bounce capture)."""
        with self._lock:
            if self._last_frame_bgr is None:
                return None
            return self._last_frame_bgr.copy()

    def get_preview_frame(self) -> bytes | None:
        """Encode JPEG lazily only when requested (for Web MJPEG / BTS GIF)."""
        with self._lock:
            if self._last_frame_bgr is None:
                return None
            if self._last_jpeg is not None and self._last_jpeg_seq == self._last_frame_seq:
                return self._last_jpeg
            frame = self._last_frame_bgr
            seq = self._last_frame_seq
        ok_enc, buf = self._cv2.imencode(
            ".jpg", frame, [int(self._cv2.IMWRITE_JPEG_QUALITY), 82]
        )
        if not ok_enc:
            return self._last_jpeg
        data = buf.tobytes()
        with self._lock:
            self._last_jpeg = data
            self._last_jpeg_seq = seq
        return data

    def capture_image(self, output_path: Path, shot_index: int = 1) -> Path:
        """Save the freshest full-resolution frame from the real camera to output_path."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            frame = None if self._last_frame_bgr is None else self._last_frame_bgr.copy()

        if frame is None:
            raise CameraError("ไม่สามารถดึงภาพจากกล้องได้ (ไม่มีเฟรมภาพ)")

        ok = self._cv2.imwrite(
            str(output_path),
            frame,
            [int(self._cv2.IMWRITE_JPEG_QUALITY), 95],
        )
        if not ok or not output_path.exists():
            raise CameraError(f"บันทึกภาพไม่สำเร็จ: {output_path}")
        logger.info(
            "Captured real shot #%d -> %s (%dx%d)",
            shot_index,
            output_path,
            frame.shape[1],
            frame.shape[0],
        )
        return output_path

    def close(self) -> None:
        self._stop_event.set()
        if self._reader_thread and self._reader_thread.is_alive():
            self._reader_thread.join(timeout=1.5)
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
