"""Camera abstraction layer supporting Sony ZV-E10 (gphoto2 / USB Streaming OpenCV) and Mock."""

from __future__ import annotations

import logging
import platform
import shutil

from app.camera.base import BaseCamera, CameraError
from app.camera.gphoto2_camera import GPhoto2Camera
from app.camera.mock_camera import MockCamera
from app.camera.opencv_camera import OpenCVCamera, probe_opencv_cameras
from app.config import CameraConfig

logger = logging.getLogger(__name__)


def create_camera(cfg: CameraConfig) -> BaseCamera:
    """Instantiate the best available REAL camera driver (gphoto2 -> OpenCV UVC -> mock)."""
    if cfg.mode == "mock":
        logger.info("Camera mode explicitly set to MOCK")
        return MockCamera()

    if cfg.mode == "gphoto2":
        logger.info("Camera mode forced to GPHOTO2 (Sony ZV-E10 PC Remote)")
        return GPhoto2Camera(gphoto2_bin=cfg.gphoto2_bin)

    if cfg.mode == "opencv":
        logger.info("Camera mode forced to OPENCV (USB Streaming / Real Camera)")
        return OpenCVCamera(device_index=cfg.device_index)

    # Auto-detect priority:
    # 1) Linux + gphoto2 with Sony ZV-E10 PC Remote attached
    if platform.system() == "Linux" and shutil.which(cfg.gphoto2_bin):
        cam = GPhoto2Camera(gphoto2_bin=cfg.gphoto2_bin)
        if cam.is_connected():
            logger.info("Auto-detected Sony ZV-E10 via gphoto2")
            return cam

    # 2) Real USB/UVC camera via OpenCV (Sony ZV-E10 USB Streaming or USB webcam)
    try:
        cam_cv = OpenCVCamera(device_index=cfg.device_index)
        logger.info("Auto-detected real camera via OpenCV: %s", cam_cv.driver_name)
        return cam_cv
    except CameraError as exc:
        logger.warning("No real OpenCV camera available (%s) — falling back to MockCamera", exc)

    return MockCamera()


__all__ = [
    "BaseCamera",
    "CameraError",
    "GPhoto2Camera",
    "MockCamera",
    "OpenCVCamera",
    "create_camera",
    "probe_opencv_cameras",
]
