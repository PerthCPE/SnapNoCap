"""Entry point for SnapNoCap Photo Booth V2 — Frame Sticker Edition (PyQt5 1920x1080).

Includes all features of V1 Classic (run_desktop.py) PLUS:
- Dedicated "ตกแต่งกรอบรูป" (DECORATE) screen after photo/frame selection
- 12 crisp vector stickers strictly clamped inside the photo frame boundary
- Stickers burned directly onto the final 300 DPI framed.jpg for QR download
- Developer Page Jumper in Operator Bar (auto-hidden in Customer Fullscreen Mode)
"""

from __future__ import annotations

import logging
import sys
import threading

from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import QApplication

from app.config import load_config
from app.desktop.main_window import SnapNoCapWindow
from app.desktop.theme import load_app_fonts
from app.main import PhotoBoothRuntime, create_app

logger = logging.getLogger("photobooth.desktop.sticker")


def _start_background_qr_server(fastapi_app, host: str, port: int):
    import uvicorn

    config = uvicorn.Config(fastapi_app, host=host, port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True, name="qr-gallery-server")
    thread.start()
    return server


def main() -> None:
    cfg = load_config()
    uses_cloud_worker = (
        cfg.cloud.provider == "gdrive" and bool((cfg.cloud.gallery_web_url or "").strip())
    )
    qr_server = None
    if uses_cloud_worker:
        runtime = PhotoBoothRuntime(config=cfg)
        logger.info("Cloudflare Worker QR gallery active (%s) — skipping local Uvicorn to save Pi 3 RAM", cfg.cloud.gallery_web_url)
    else:
        fastapi_app = create_app(config=cfg)
        runtime = fastapi_app.state.runtime
        qr_server = _start_background_qr_server(fastapi_app, cfg.server.host, cfg.server.port)
        logger.info("Background QR gallery server running on http://%s:%d", cfg.server.host, cfg.server.port)

    qt_app = QApplication(sys.argv)
    font_family = load_app_fonts()
    qt_app.setFont(QFont(font_family, 11))
    window = SnapNoCapWindow(runtime=runtime, start_liveview=True, enable_stickers=True)
    window.showMaximized()

    exit_code = qt_app.exec_()
    if qr_server is not None:
        qr_server.should_exit = True
    runtime.shutdown()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
