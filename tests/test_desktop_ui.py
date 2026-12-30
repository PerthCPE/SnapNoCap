"""Headless (offscreen) PyQt5 Native Desktop UI verification tests."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from app.camera.mock_camera import MockCamera
from app.config import AppConfig
from app.desktop.main_window import SnapNoCapWindow
from app.main import PhotoBoothRuntime
from app.models import ImageAdjustments


_QAPP: QApplication | None = None


def _ensure_qapp() -> QApplication:
    global _QAPP
    if _QAPP is None:
        _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


def test_desktop_window_six_screens_and_operator_controls(tmp_path: Path):
    _qapp = _ensure_qapp()
    cfg = AppConfig()
    cfg.storage.data_dir = str(tmp_path / "sessions")
    cfg.shooting.total_shots = 10
    cfg.shooting.countdown_seconds = 10
    cfg.shooting.auto_reset_seconds = 60

    runtime = PhotoBoothRuntime(cfg, camera=MockCamera())
    win = SnapNoCapWindow(runtime=runtime, start_liveview=False)
    try:
        # 1. Starts on WELCOME in windowed mode with Operator Bar visible
        assert win.stack.currentWidget() is win._pages["WELCOME"]
        assert not win.operator_bar.isHidden()

        # 2. Switch to SETUP & select filter
        win.show_page("SETUP")
        assert win.stack.currentWidget() is win._pages["SETUP"]
        win._select_filter("warm_peach")
        assert runtime.sessions.current.filter_id == "warm_peach"

        # 3. Lighting adjustments persist cleanly
        new_adj = ImageAdjustments(brightness=1.22, exposure=0.4, contrast=1.1, saturation=1.05, warmth=0.05, mirror_live=False)
        win._on_adjustments_changed(new_adj)
        assert runtime.adjustments.brightness == 1.22
        assert runtime.adjustments.mirror_live is False
        assert runtime.adjustments_path.exists()

        # 4. Fullscreen hides operator bar; exit restores it
        win.enter_customer_fullscreen()
        assert win.operator_bar.isHidden()
        win.exit_customer_fullscreen()
        assert not win.operator_bar.isHidden()

        # 5. Frame pagination across all 10 frames (page 1/2 -> 2/2 -> 1/2)
        win._enter_selecting()
        assert win.lbl_frame_page.text() == "หน้า 1 จาก 2"
        win._change_frame_page(1)
        assert win.lbl_frame_page.text() == "หน้า 2 จาก 2"
        win._change_frame_page(-1)
        assert win.lbl_frame_page.text() == "หน้า 1 จาก 2"

        # 6. All remaining pages accessible cleanly
        for key in ("SHOOTING", "RENDERING", "GIF_PREVIEW", "DONE"):
            win.show_page(key)
            assert win.stack.currentWidget() is win._pages[key]
    finally:
        win.close()
        runtime.shutdown()


def test_desktop_v2_stickers_clamped_inside_frame_and_dev_jump(tmp_path: Path):
    _qapp = _ensure_qapp()
    cfg = AppConfig()
    cfg.storage.data_dir = str(tmp_path / "sessions_v2")
    runtime = PhotoBoothRuntime(cfg, camera=MockCamera())
    win = SnapNoCapWindow(runtime=runtime, start_liveview=False, enable_stickers=True)
    try:
        assert "DECORATE" in win._pages

        # Dev Page Jumper jumps straight to DECORATE & auto-populates mock photos
        win.dev_jump_to_page("DECORATE")
        assert win.stack.currentWidget() is win._pages["DECORATE"]
        assert len(runtime.sessions.current.photos) == 10

        # Add sticker & verify strict clamping prevents dragging outside frame bounds
        st = win.sticker_canvas.add_sticker("crown")
        win.sticker_canvas.move_sticker_normalized(0, -5.0, 99.0)
        assert 0.0 < st.nx < 0.5
        assert 0.5 < st.ny < 1.0

        win.sticker_canvas.move_sticker_normalized(0, 5.0, -9.0)
        assert 0.5 < st.nx < 1.0
        assert 0.0 < st.ny < 0.5

        # Export 300 DPI sticker overlay PNG & verify Dev jump to DONE composites it cleanly
        layer_png = win.sticker_canvas.render_sticker_layer_png(tmp_path / "layer.png")
        assert layer_png is not None and layer_png.exists()

        win.dev_jump_to_page("DONE")
        assert win.stack.currentWidget() is win._pages["DONE"]
        assert runtime.storage.framed_path(runtime.sessions.current.session_id).exists()
        assert runtime.storage.qr_path(runtime.sessions.current.session_id).exists()
    finally:
        win.close()
        runtime.shutdown()
