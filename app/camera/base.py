"""Abstract camera interface with thread-safe Live View & Shutter capture."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class CameraError(Exception):
    """Raised when a camera capture or preview command fails."""


class BaseCamera(ABC):
    """Unified interface for both Sony ZV-E10 (gphoto2) and MockCamera."""

    @property
    @abstractmethod
    def driver_name(self) -> str:
        """Human-readable driver name (e.g. 'gphoto2' or 'mock')."""

    @abstractmethod
    def is_connected(self) -> bool:
        """Return True if the camera hardware (or mock) is ready."""

    @abstractmethod
    def get_preview_frame(self) -> bytes | None:
        """Grab a single Live View JPEG frame. Returns None if busy/unavailable."""

    @abstractmethod
    def capture_image(self, output_path: Path, shot_index: int = 1) -> Path:
        """Trigger the shutter and download the full-res JPEG to output_path."""

    def set_streaming(self, active: bool) -> None:
        """Enable or pause continuous background camera reading (0% CPU outside Setup/Shooting)."""

    def close(self) -> None:
        """Optional cleanup on server shutdown."""
