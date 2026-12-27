"""SnapNoCap Native PyQt5 6-Screen Main Window (Optimized for Raspberry Pi 3)."""

from __future__ import annotations

import io
import logging
import os
import time
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps
from PyQt5.QtCore import QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QIcon, QImage, QKeyEvent, QMovie, QPixmap, QTransform
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.camera import OpenCVCamera, probe_opencv_cameras
from app.camera.base import CameraError
from app.desktop.theme import (
    COLORS,
    FONT_SIZE,
    RADIUS,
    SPACE,
    apply_soft_shadow,
    build_qss,
    load_app_fonts,
)
from app.desktop.widgets import (
    CountdownRingWidget,
    FilmPreviewWidget,
    FramePreviewWidget,
    GinghamWelcomeArt,
    OperatorLightingDialog,
    PhotoPickTile,
    QrCodeCard,
    ShutterFlashOverlay,
    SparkleBadge,
    TiltedSvgLabel,
    ViewfinderOverlay,
    WashiTapeWidget,
)
from app.imaging.adjustments import apply_adjustments, save_adjustments
from app.imaging.filters import FILTERS, apply_filter, list_filters
from app.imaging.frames import FRAMES_DIR, compose_framed_image
from app.main import PhotoBoothRuntime
from app.models import CapturedPhoto, ImageAdjustments, SessionPhase
from app.storage.qr import build_local_gallery_url, generate_qr_png

logger = logging.getLogger("photobooth.desktop")

FRAMES_PER_PAGE = 5


def _pil_to_qimage(img: Image.Image) -> QImage:
    rgb = img.convert("RGB")
    data = rgb.tobytes("raw", "RGB")
    qimg = QImage(data, rgb.width, rgb.height, rgb.width * 3, QImage.Format_RGB888)
    return qimg.copy()


def _crop_fit_pixmap(pm: QPixmap, target_w: int, target_h: int) -> QPixmap:
    """Scale and center-crop a QPixmap to exact (target_w, target_h) without distorting aspect ratio."""
    tw = max(1, target_w)
    th = max(1, target_h)
    scaled = pm.scaled(tw, th, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    cx = max(0, (scaled.width() - tw) // 2)
    cy = max(0, (scaled.height() - th) // 2)
    return scaled.copy(cx, cy, tw, th)


class LiveViewWorker(QThread):
    """Lightweight 640px WYSIWYG Live View thread (Adjustments + Filter + Mirror -> QImage)."""

    frame_ready = pyqtSignal(QImage)

    def __init__(self, runtime: PhotoBoothRuntime):
        super().__init__()
        self._runtime = runtime
        self._running = True
        self._active = False

    def set_active(self, active: bool) -> None:
        self._active = active

    def stop(self) -> None:
        self._running = False
        self.wait(1500)

    def run(self) -> None:
        fps = max(4, min(15, self._runtime.config.camera.live_view_fps))
        interval = 1.0 / fps
        while self._running:
            if not self._active:
                self.msleep(60)
                continue
            t0 = time.monotonic()
            try:
                raw_jpeg = self._runtime.camera.get_preview_frame()
                if raw_jpeg:
                    with Image.open(io.BytesIO(raw_jpeg)) as im:
                        rgb = ImageOps.exif_transpose(im).convert("RGB")
                        # Downscale to 640px wide for silky smooth Pi 3 performance
                        if rgb.width > 640:
                            nh = max(1, int(round(rgb.height * (640 / rgb.width))))
                            rgb = rgb.resize((640, nh), Image.Resampling.BILINEAR)
                        adj = self._runtime.adjustments
                        rgb = apply_adjustments(rgb, adj)
                        fid = self._runtime.sessions.current.filter_id
                        rgb = apply_filter(rgb, fid)
                        if adj.mirror_live:
                            rgb = ImageOps.mirror(rgb)
                        self.frame_ready.emit(_pil_to_qimage(rgb))
            except Exception as exc:
                logger.debug("LiveView frame skipped: %s", exc)

            elapsed = time.monotonic() - t0
            sleep_ms = max(15, int((interval - elapsed) * 1000))
            self.msleep(sleep_ms)


class CaptureShotWorker(QThread):
    """Captures 1 full-resolution shot off the UI thread so Qt never freezes."""

    captured = pyqtSignal(object)  # SessionState
    failed = pyqtSignal(str)

    def __init__(self, runtime: PhotoBoothRuntime):
        super().__init__()
        self._runtime = runtime

    def run(self) -> None:
        try:
            st = self._runtime.sessions.current
            shot_index = len(st.photos) + 1
            session_id = st.session_id
            filter_id = st.filter_id

            with self._runtime._capture_lock:
                temp_path = self._runtime.storage.session_dir(session_id) / f"_tmp_{shot_index:02d}.jpg"
                self._runtime.camera.capture_image(temp_path, shot_index=shot_index)
                filtered_path = self._runtime.storage.save_captured_photo(
                    session_id=session_id,
                    shot_index=shot_index,
                    captured_temp_path=temp_path,
                    filter_id=filter_id,
                    adjustments=self._runtime.adjustments,
                )
                photo = CapturedPhoto(
                    index=shot_index,
                    filename=filtered_path.name,
                    url=f"/media/{session_id}/photos/{filtered_path.name}",
                    captured_at=datetime.now().isoformat(),
                )

            updated = self._runtime.sessions.add_captured_photo(photo)
            if updated.phase == SessionPhase.SELECTING:
                entries = self._runtime.bts_recorder.stop()
                updated.bts_frame_count = len(entries)
                self._runtime.start_background_gif_build(session_id, filter_id, entries)
                self._runtime.storage.save_metadata(updated)

            self.captured.emit(updated)
        except Exception as exc:
            self.failed.emit(str(exc))


class RenderDeliverablesWorker(QThread):
    """Composites final 300 DPI framed photo, awaits 1.4x BTS GIF, publishes & builds QR."""

    finished_ok = pyqtSignal(object)  # SessionState
    failed = pyqtSignal(str)

    def __init__(self, runtime: PhotoBoothRuntime, frame_id: str, selected_indices: list[int]):
        super().__init__()
        self._runtime = runtime
        self._frame_id = frame_id
        self._selected = selected_indices

    def run(self) -> None:
        try:
            rt = self._runtime
            tpl = rt.frames[self._frame_id]
            st = rt.sessions.begin_render(self._frame_id, self._selected, tpl.slot_count)
            session_id = st.session_id

            chosen_paths = [rt.storage.photos_dir(session_id) / f"{idx:02d}.jpg" for idx in self._selected]
            framed_out = rt.storage.framed_path(session_id)
            compose_framed_image(
                template=tpl,
                photo_paths=chosen_paths,
                output_path=framed_out,
                frames_dir=FRAMES_DIR,
                jpeg_quality=rt.config.storage.jpeg_quality,
            )

            gif_url, gif_dur_ms = rt.await_bts_gif(session_id, st.filter_id)
            local_url = build_local_gallery_url(
                session_id=session_id,
                port=rt.config.server.port,
                public_base_url=rt.config.server.public_base_url,
            )
            download_url, delivery_mode = rt.cloud.publish_session(
                session_id=session_id,
                session_dir=rt.storage.session_dir(session_id),
                local_gallery_url=local_url,
            )
            generate_qr_png(download_url, rt.storage.qr_path(session_id))

            final_state = rt.sessions.complete_render(
                framed_url=f"/media/{session_id}/framed.jpg",
                qr_url=f"/media/{session_id}/qr.png",
                download_url=download_url,
                delivery_mode=delivery_mode,
                bts_gif_url=gif_url,
                bts_gif_duration_ms=gif_dur_ms,
            )
            rt.storage.save_metadata(final_state)
            self.finished_ok.emit(final_state)
        except Exception as exc:
            self.failed.emit(str(exc))


class SnapNoCapWindow(QMainWindow):
    """Main Native PyQt5 Photo Booth Application Window (6 Screens + Operator Fullscreen/ESC)."""

    def __init__(self, runtime: PhotoBoothRuntime, start_liveview: bool = True):
        super().__init__()
        self.runtime = runtime
        self.setWindowTitle("SnapNoCap Photo Booth")
        self.setMinimumSize(1024, 660)
        self.resize(1920, 1080)

        font_family = load_app_fonts()
        self.setStyleSheet(build_qss(font_family))

        self._selected_frame_id: str | None = next(iter(runtime.frames.keys()), None)
        self._frame_page = 0
        self._selected_indices: list[int] = []
        self._shooting_active = False
        self._countdown_remaining_ms = 0
        self._countdown_total_ms = 10000

        self._capture_worker: CaptureShotWorker | None = None
        self._render_worker: RenderDeliverablesWorker | None = None
        self._gif_movie: QMovie | None = None

        self._lighting_dialog = OperatorLightingDialog(
            initial=runtime.adjustments,
            on_enter_fullscreen=self.enter_customer_fullscreen,
            parent=self,
        )
        self._lighting_dialog.adjustments_changed.connect(self._on_adjustments_changed)

        # Timers
        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(100)
        self._countdown_timer.timeout.connect(self._on_countdown_tick)

        self._gif_timer = QTimer(self)
        self._gif_timer.setSingleShot(True)
        self._gif_timer.timeout.connect(self._finish_gif_and_show_qr)

        self._gif_prog_timer = QTimer(self)
        self._gif_prog_timer.setInterval(80)
        self._gif_prog_timer.timeout.connect(self._on_gif_progress_tick)
        self._gif_play_ms = 4000
        self._gif_elapsed_ms = 0

        self._qr_reset_timer = QTimer(self)
        self._qr_reset_timer.setInterval(1000)
        self._qr_reset_timer.timeout.connect(self._on_qr_countdown_tick)
        self._qr_remain_sec = 60
        self._qr_total_sec = 60

        self._build_ui()
        self._flash_overlay = ShutterFlashOverlay(self)
        if not self.runtime.camera.driver_name.startswith("mock"):
            self._refresh_camera_list()
        else:
            self.combo_camera.addItem(self.runtime.camera.driver_name, -1)

        # Live View worker thread
        self._lv_worker = LiveViewWorker(runtime)
        self._lv_worker.frame_ready.connect(self._on_liveview_frame)
        if start_liveview:
            self._lv_worker.start()

        self.show_page("WELCOME")

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root_widget = QWidget()
        root_widget.setObjectName("RootWindow")
        self.setCentralWidget(root_widget)
        outer = QVBoxLayout(root_widget)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Clean Operator Top Bar (hidden automatically in Fullscreen Customer Mode)
        self.operator_bar = QFrame()
        self.operator_bar.setObjectName("OperatorBar")
        self.operator_bar.setFixedHeight(64)
        op_lay = QHBoxLayout(self.operator_bar)
        op_lay.setContentsMargins(SPACE["md"], SPACE["xs"], SPACE["md"], SPACE["xs"])
        op_lay.setSpacing(SPACE["xs"])

        lbl_brand = QLabel("SnapNoCap")
        lbl_brand.setStyleSheet(f"font-size: 22px; font-weight: 700; color: {COLORS['ink']};")
        op_lay.addWidget(lbl_brand)
        op_lay.addStretch()

        self.combo_camera = QComboBox()
        self.combo_camera.setObjectName("CameraSelect")
        self.combo_camera.setFixedHeight(42)
        self.combo_camera.activated.connect(self._on_camera_combo_selected)
        op_lay.addWidget(self.combo_camera)

        btn_ref = QPushButton("กล้อง")
        btn_ref.setProperty("class", "OpBtn")
        btn_ref.setFixedHeight(42)
        btn_ref.clicked.connect(lambda: self._refresh_camera_list(auto_switch=True))
        op_lay.addWidget(btn_ref)

        btn_light = QPushButton("ตั้งค่าแสง")
        btn_light.setProperty("class", "OpBtn")
        btn_light.setFixedHeight(42)
        btn_light.clicked.connect(self._toggle_lighting_dialog)
        op_lay.addWidget(btn_light)

        btn_fs = QPushButton("เต็มหน้าจอ")
        btn_fs.setProperty("class", "OpPinkBtn")
        btn_fs.setFixedHeight(42)
        btn_fs.clicked.connect(self.enter_customer_fullscreen)
        op_lay.addWidget(btn_fs)

        btn_rst = QPushButton("รีเซ็ต")
        btn_rst.setProperty("class", "OpBtn")
        btn_rst.setFixedHeight(42)
        btn_rst.clicked.connect(self.reset_to_welcome)
        op_lay.addWidget(btn_rst)

        outer.addWidget(self.operator_bar)

        # Soft Stage Card Wrapper
        stage_wrap = QWidget()
        wrap_lay = QVBoxLayout(stage_wrap)
        wrap_lay.setContentsMargins(SPACE["sm"], SPACE["sm"], SPACE["sm"], SPACE["sm"])

        self.stage_card = QFrame()
        self.stage_card.setObjectName("StageCard")
        apply_soft_shadow(self.stage_card, blur=24, y_offset=6, alpha=18)
        card_lay = QVBoxLayout(self.stage_card)
        card_lay.setContentsMargins(36, 26, 36, 26)

        self.stack = QStackedWidget()
        card_lay.addWidget(self.stack)
        wrap_lay.addWidget(self.stage_card)
        outer.addWidget(stage_wrap, 1)

        self._pages: dict[str, QWidget] = {
            "WELCOME": self._build_welcome_page(),
            "SETUP": self._build_setup_page(),
            "SHOOTING": self._build_shooting_page(),
            "SELECTING": self._build_selecting_page(),
            "RENDERING": self._build_rendering_page(),
            "GIF_PREVIEW": self._build_gif_page(),
            "DONE": self._build_done_page(),
        }
        for page in self._pages.values():
            self.stack.addWidget(page)

    def _make_header(
        self,
        title: str,
        right_widget: QWidget | None = None,
        show_brand: bool = True,
    ) -> tuple[QHBoxLayout, QLabel]:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        lbl = QLabel(title)
        lbl.setObjectName("ScreenHeading")
        row.addWidget(lbl)
        row.addStretch()
        if right_widget is not None:
            row.addWidget(right_widget)
        elif show_brand:
            b = QLabel("SnapNoCap")
            b.setObjectName("ScreenBrand")
            row.addWidget(b)
        return row, lbl

    # --- SCREEN 1: WELCOME ---
    def _build_welcome_page(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, SPACE["xs"], 0, SPACE["xs"])
        lay.setSpacing(SPACE["lg"])

        art = GinghamWelcomeArt()
        lay.addWidget(art, 44)

        right = QVBoxLayout()
        right.setSpacing(SPACE["sm"])
        right.addStretch(2)

        # Cute pastel speech tag above title
        tag_row = QHBoxLayout()
        tag_row.setSpacing(SPACE["xs"])
        speech_tag = QLabel("ยิ้มหน่อย!")
        speech_tag.setStyleSheet(
            f"background:{COLORS['yellow']}; color:{COLORS['ink']}; "
            f"border:1.5px solid {COLORS['yellow_border']}; border-radius:16px; "
            f"padding:6px 20px; font-size:20px; font-weight:700;"
        )
        tag_row.addWidget(speech_tag)
        tag_row.addWidget(SparkleBadge(28, "#ff9ebc"))
        tag_row.addStretch()
        right.addLayout(tag_row)

        hero_row = QHBoxLayout()
        hero_row.setSpacing(SPACE["sm"])
        title_col = QVBoxLayout()
        title_col.setSpacing(4)
        t_lbl = QLabel("SnapNoCap")
        t_lbl.setStyleSheet(f"font-size: {FONT_SIZE['hero']}px; font-weight: 700; color: {COLORS['ink']};")
        sub_lbl = QLabel("ถ่ายจริง ยิ้มจริง เก็บไว้ได้ทุกช็อต")
        sub_lbl.setStyleSheet(f"font-size: 26px; font-weight: 500; color: {COLORS['ink_muted']};")
        title_col.addWidget(t_lbl)
        title_col.addWidget(sub_lbl)
        hero_row.addLayout(title_col, 1)
        hero_row.addWidget(TiltedSvgLabel("camera", 132, 96, 10), 0, Qt.AlignVCenter)
        right.addLayout(hero_row)
        right.addSpacing(SPACE["sm"])

        self.btn_welcome_start = QPushButton("แตะเพื่อเริ่มถ่าย")
        self.btn_welcome_start.setProperty("class", "PinkBtn")
        self.btn_welcome_start.setFixedHeight(84)
        apply_soft_shadow(self.btn_welcome_start, blur=22, y_offset=4, alpha=22)
        self.btn_welcome_start.clicked.connect(lambda: self.show_page("SETUP"))
        right.addWidget(self.btn_welcome_start)
        right.addSpacing(SPACE["xs"])

        steps_row = QHBoxLayout()
        steps_row.setSpacing(SPACE["sm"])
        for text, bg, bd in (
            ("1. เลือกฟิลเตอร์", COLORS["blue_soft"], COLORS["border_strong"]),
            ("2. โพสท่า", COLORS["yellow"], COLORS["yellow_border"]),
            ("3. สแกนรับรูป", COLORS["pink_soft"], COLORS["pink_border"]),
        ):
            pill = QLabel(text)
            pill.setAlignment(Qt.AlignCenter)
            pill.setFixedHeight(66)
            pill.setStyleSheet(
                f"background:{bg}; color:{COLORS['ink']}; "
                f"border:1.5px solid {bd}; border-radius:{RADIUS['sm']}px; "
                f"font-size:20px; font-weight:600;"
            )
            steps_row.addWidget(pill, 1)
        right.addLayout(steps_row)
        right.addStretch(2)

        lay.addLayout(right, 56)
        return page

    # --- SCREEN 2: SETUP (FILTER SELECTION) ---
    def _build_setup_page(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(SPACE["sm"])

        hdr, _ = self._make_header("เลือกฟิลเตอร์")
        root.addLayout(hdr)

        body = QHBoxLayout()
        body.setSpacing(SPACE["md"])

        left = QVBoxLayout()
        left.setSpacing(SPACE["xs"])
        self.lbl_setup_lv = QLabel("กำลังโหลดภาพสดจากกล้อง...")
        self.lbl_setup_lv.setObjectName("LiveViewFrame")
        self.lbl_setup_lv.setAlignment(Qt.AlignCenter)
        self.lbl_setup_lv.setMinimumSize(540, 360)
        self.lbl_setup_lv.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self._setup_tape = WashiTapeWidget(148, 24, -2.5, "#ffd6e3", "#ffbdd1", self.lbl_setup_lv)
        self.lbl_setup_lv.installEventFilter(self)
        left.addWidget(self.lbl_setup_lv, 1)

        cfg = self.runtime.config.shooting
        cap_row = QHBoxLayout()
        cap_row.setSpacing(SPACE["xs"])
        cap_row.addStretch(1)
        cap_row.addWidget(TiltedSvgLabel("cloud", 66, 54, -7), 0, Qt.AlignVCenter)
        cap_lbl = QLabel(f"จะถ่าย {cfg.total_shots} รูป รูปละ {cfg.countdown_seconds} วินาที")
        cap_lbl.setAlignment(Qt.AlignCenter)
        cap_lbl.setStyleSheet(f"font-size: 22px; font-weight: 600; color: {COLORS['ink_muted']};")
        cap_row.addWidget(cap_lbl, 0, Qt.AlignVCenter)
        cap_row.addWidget(SparkleBadge(28, "#ffd059"), 0, Qt.AlignVCenter)
        cap_row.addStretch(1)
        left.addLayout(cap_row)
        body.addLayout(left, 62)

        right = QVBoxLayout()
        right.setSpacing(SPACE["sm"])
        fgrid = QGridLayout()
        fgrid.setSpacing(16)
        self._filter_buttons: dict[str, QPushButton] = {}
        for idx, finfo in enumerate(list_filters()):
            btn = QPushButton(finfo.name_th)
            btn.setMinimumHeight(130)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            btn.clicked.connect(lambda _c, fid=finfo.id: self._select_filter(fid))
            fgrid.addWidget(btn, idx // 2, idx % 2)
            self._filter_buttons[finfo.id] = btn
        right.addLayout(fgrid, 1)

        self.btn_start_shoot = QPushButton("เริ่มถ่าย")
        self.btn_start_shoot.setProperty("class", "PinkBtn")
        self.btn_start_shoot.setFixedHeight(80)
        apply_soft_shadow(self.btn_start_shoot, blur=22, y_offset=4, alpha=20)
        self.btn_start_shoot.clicked.connect(self._start_shooting)
        right.addWidget(self.btn_start_shoot)
        body.addLayout(right, 38)

        root.addLayout(body, 1)
        self._refresh_filter_buttons()
        return page

    # --- SCREEN 3: SHOOTING ---
    def _build_shooting_page(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(SPACE["sm"])

        # Clean header: shot progress only (locked filter badge removed; SnapNoCap centered above Timer)
        hdr, self.lbl_shoot_heading = self._make_header("รูปที่ 1 จาก 10", show_brand=False)
        root.addLayout(hdr)

        mid = QHBoxLayout()
        mid.setSpacing(SPACE["md"])
        self.lbl_shoot_lv = QLabel("Live View")
        self.lbl_shoot_lv.setObjectName("LiveViewFrame")
        self.lbl_shoot_lv.setAlignment(Qt.AlignCenter)
        self.lbl_shoot_lv.setMinimumSize(640, 360)
        self.lbl_shoot_lv.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self._shoot_vf = ViewfinderOverlay(self.lbl_shoot_lv)
        self.lbl_shoot_lv.installEventFilter(self)
        mid.addWidget(self.lbl_shoot_lv, 1)

        # Right side rail: SnapNoCap centered directly above CountdownRingWidget + "วินาที"
        side_panel = QWidget()
        side_panel.setFixedWidth(290)
        side = QVBoxLayout(side_panel)
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(SPACE["xs"])
        side.setAlignment(Qt.AlignTop | Qt.AlignHCenter)

        brand_above_timer = QLabel("SnapNoCap")
        brand_above_timer.setObjectName("ScreenBrand")
        brand_above_timer.setAlignment(Qt.AlignCenter)
        side.addWidget(brand_above_timer, 0, Qt.AlignHCenter)

        self.countdown_ring = CountdownRingWidget()
        side.addWidget(self.countdown_ring, 0, Qt.AlignHCenter)

        unit = QLabel("วินาที")
        unit.setAlignment(Qt.AlignCenter)
        unit.setStyleSheet(f"font-size: 24px; font-weight: 600; color: {COLORS['ink_muted']};")
        side.addWidget(unit, 0, Qt.AlignHCenter)
        side.addStretch(1)
        side.addWidget(TiltedSvgLabel("cat", 112, 112, 6), 0, Qt.AlignHCenter)
        mid.addWidget(side_panel)
        root.addLayout(mid, 1)

        # Bottom 10-shot thumbnail strip: uniform QGridLayout (10 equal-stretch columns, fixed height 96px)
        strip_grid = QGridLayout()
        strip_grid.setContentsMargins(0, 0, 0, 0)
        strip_grid.setSpacing(SPACE["xs"])
        self._shot_pills: list[QLabel] = []
        total_shots = self.runtime.config.shooting.total_shots
        for col in range(total_shots):
            strip_grid.setColumnStretch(col, 1)
            pill = QLabel(str(col + 1))
            pill.setAlignment(Qt.AlignCenter)
            pill.setFixedHeight(96)
            # Ignored horizontal policy guarantees pixmap never inflates one slot wider than its siblings
            pill.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            pill.setStyleSheet(
                f"background:{COLORS['white']}; border:1.5px solid {COLORS['border']}; "
                f"border-radius:{RADIUS['sm']}px; font-size:22px; font-weight:700; color:{COLORS['ink_muted']};"
            )
            strip_grid.addWidget(pill, 0, col)
            self._shot_pills.append(pill)
        root.addLayout(strip_grid)
        return page

    # --- SCREEN 4: SELECTING ---
    def _build_selecting_page(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(SPACE["xs"])

        self.lbl_select_count = QLabel("เลือกรูปแล้ว 0 จาก 4")
        self.lbl_select_count.setObjectName("ScreenBrand")
        hdr, _ = self._make_header("เลือกกรอบและรูป", self.lbl_select_count)
        root.addLayout(hdr)

        body = QHBoxLayout()
        body.setSpacing(SPACE["sm"])

        left = QVBoxLayout()
        left.setSpacing(SPACE["xs"])

        # 5x2 uniform grid of 10 captured photos (center-cropped full-bleed tiles)
        self._photo_pick_grid = QGridLayout()
        self._photo_pick_grid.setSpacing(SPACE["xs"])
        self._pick_buttons: list[PhotoPickTile] = []
        for i in range(10):
            tile = PhotoPickTile(i + 1)
            tile.clicked.connect(lambda _c, idx=i + 1: self._toggle_photo_pick(idx))
            self._photo_pick_grid.addWidget(tile, i // 5, i % 5)
            self._pick_buttons.append(tile)
        left.addLayout(self._photo_pick_grid, 1)

        # Frame picker card grouped cleanly and positioned close to the right preview
        frame_section = QFrame()
        frame_section.setStyleSheet(
            f"background:{COLORS['white']}; border:1px solid {COLORS['border']}; border-radius:{RADIUS['md']}px;"
        )
        apply_soft_shadow(frame_section, blur=20, y_offset=4, alpha=16)
        fs_lay = QVBoxLayout(frame_section)
        fs_lay.setContentsMargins(SPACE["sm"], 10, SPACE["sm"], 10)
        fs_lay.setSpacing(SPACE["xs"])

        frame_hdr = QHBoxLayout()
        flbl = QLabel("กรอบรูป")
        flbl.setStyleSheet(f"font-size: 22px; font-weight: 700; color: {COLORS['ink']}; border:none; background:transparent;")
        self.lbl_frame_page = QLabel("หน้า 1 จาก 2")
        self.lbl_frame_page.setStyleSheet(f"font-size: 18px; font-weight: 600; color: {COLORS['ink_muted']}; border:none; background:transparent;")
        frame_hdr.addWidget(flbl)
        frame_hdr.addStretch()
        frame_hdr.addWidget(self.lbl_frame_page)
        fs_lay.addLayout(frame_hdr)

        # Paginated 10-frame carousel (5 per page) with < and > aligned to thumbnail row
        car_row = QHBoxLayout()
        car_row.setSpacing(SPACE["xs"])
        self.btn_frame_prev = QPushButton("<")
        self.btn_frame_prev.setProperty("class", "YellowBtn")
        self.btn_frame_prev.setFixedSize(52, 64)
        self.btn_frame_prev.clicked.connect(lambda: self._change_frame_page(-1))
        car_row.addWidget(self.btn_frame_prev, 0, Qt.AlignVCenter)

        self._carousel_box = QHBoxLayout()
        self._carousel_box.setSpacing(SPACE["xs"])
        car_row.addLayout(self._carousel_box, 1)

        self.btn_frame_next = QPushButton(">")
        self.btn_frame_next.setProperty("class", "YellowBtn")
        self.btn_frame_next.setFixedSize(52, 64)
        self.btn_frame_next.clicked.connect(lambda: self._change_frame_page(1))
        car_row.addWidget(self.btn_frame_next, 0, Qt.AlignVCenter)
        fs_lay.addLayout(car_row)

        left.addWidget(frame_section)
        body.addLayout(left, 60)

        # Right live preview + Confirm button
        right = QVBoxLayout()
        right.setSpacing(SPACE["sm"])
        self.frame_preview = FramePreviewWidget(FRAMES_DIR)
        apply_soft_shadow(self.frame_preview, blur=22, y_offset=4, alpha=18)
        right.addWidget(self.frame_preview, 1)

        self.btn_confirm_frame = QPushButton("เลือกให้ครบ 4 รูปก่อน")
        self.btn_confirm_frame.setProperty("class", "PinkBtn")
        self.btn_confirm_frame.setFixedHeight(80)
        self.btn_confirm_frame.setEnabled(False)
        apply_soft_shadow(self.btn_confirm_frame, blur=22, y_offset=4, alpha=20)
        self.btn_confirm_frame.clicked.connect(self._confirm_frame)
        right.addWidget(self.btn_confirm_frame)
        body.addLayout(right, 40)

        root.addLayout(body, 1)
        return page

    # --- SCREEN 4.5: RENDERING ---
    def _build_rendering_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setAlignment(Qt.AlignCenter)
        lay.setSpacing(SPACE["sm"])
        lay.addWidget(TiltedSvgLabel("cat", 124, 124, -6), 0, Qt.AlignHCenter)
        lbl = QLabel("กำลังสร้างกรอบรูปและ BTS GIF 1.4x...")
        lbl.setStyleSheet(f"font-size: {FONT_SIZE['heading']}px; font-weight: 700; color: {COLORS['ink']};")
        sub = QLabel("รอสักครู่นะ กำลังเตรียมความน่ารักให้!")
        sub.setStyleSheet(f"font-size: {FONT_SIZE['body']}px; color: {COLORS['ink_muted']};")
        lay.addWidget(lbl, 0, Qt.AlignHCenter)
        lay.addWidget(sub, 0, Qt.AlignHCenter)
        return page

    # --- SCREEN 5: GIF PREVIEW (1.4x BTS GIF via QMovie) ---
    def _build_gif_page(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(SPACE["sm"])

        hdr, _ = self._make_header("ย้อนดูตอนถ่าย")
        root.addLayout(hdr)

        center_wrap = QHBoxLayout()
        center_wrap.setSpacing(SPACE["md"])

        left_deco = QVBoxLayout()
        left_deco.addStretch(1)
        left_deco.addWidget(TiltedSvgLabel("bunny", 122, 132, -8), 0, Qt.AlignHCenter)
        left_deco.addWidget(SparkleBadge(28, "#ff9ebc"), 0, Qt.AlignHCenter)
        left_deco.addStretch(1)
        center_wrap.addLayout(left_deco, 1)

        center_col = QVBoxLayout()
        center_col.setSpacing(SPACE["xs"])
        self.lbl_gif = QLabel("BTS GIF 1.4x")
        self.lbl_gif.setObjectName("LiveViewFrame")
        self.lbl_gif.setAlignment(Qt.AlignCenter)
        self.lbl_gif.setMinimumSize(760, 480)
        self._gif_tape = WashiTapeWidget(152, 24, -2.5, "#ffd6e3", "#ffbdd1", self.lbl_gif)
        self.lbl_gif.installEventFilter(self)
        center_col.addWidget(self.lbl_gif, 1)

        self.gif_progress = QProgressBar()
        self.gif_progress.setRange(0, 100)
        self.gif_progress.setTextVisible(False)
        self.gif_progress.setFixedHeight(12)
        self.gif_progress.setStyleSheet(
            f"QProgressBar {{ background:{COLORS['blue_soft']}; border:none; border-radius:6px; }}"
            f"QProgressBar::chunk {{ background:{COLORS['pink_border']}; border-radius:6px; }}"
        )
        center_col.addWidget(self.gif_progress)
        center_wrap.addLayout(center_col, 4)

        right_deco = QVBoxLayout()
        right_deco.addStretch(1)
        right_deco.addWidget(SparkleBadge(30, "#ffd059"), 0, Qt.AlignHCenter)
        right_deco.addWidget(TiltedSvgLabel("star", 116, 110, 9), 0, Qt.AlignHCenter)
        right_deco.addStretch(1)
        center_wrap.addLayout(right_deco, 1)

        root.addLayout(center_wrap, 1)

        self.btn_skip_gif = QPushButton("ไปรับรูป")
        self.btn_skip_gif.setProperty("class", "PinkBtn")
        self.btn_skip_gif.setFixedSize(360, 78)
        apply_soft_shadow(self.btn_skip_gif, blur=22, y_offset=4, alpha=20)
        self.btn_skip_gif.clicked.connect(self._finish_gif_and_show_qr)
        root.addWidget(self.btn_skip_gif, 0, Qt.AlignHCenter)
        return page

    # --- SCREEN 6: DONE (CENTERED LARGE QR + TILTED FILM PREVIEW + BOTTOM BUTTON & BAR) ---
    def _build_done_page(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(SPACE["sm"])

        hdr, _ = self._make_header("สแกนรับรูปดิจิทัล")
        root.addLayout(hdr)

        body = QHBoxLayout()
        body.setSpacing(SPACE["md"])

        # Left film preview card (~92% scale, -3 deg tilt, centered, soft shadow)
        photo_card = QFrame()
        photo_card.setStyleSheet(
            f"background:{COLORS['bg_subtle']}; border:1px solid {COLORS['border']}; border-radius:{RADIUS['lg']}px;"
        )
        apply_soft_shadow(photo_card, blur=20, y_offset=4, alpha=18)
        pc_lay = QVBoxLayout(photo_card)
        pc_lay.setContentsMargins(SPACE["xs"], SPACE["xs"], SPACE["xs"], SPACE["xs"])
        self.lbl_done_framed = FilmPreviewWidget()
        pc_lay.addWidget(self.lbl_done_framed, 1)
        body.addWidget(photo_card, 40)

        # Right column: large centered QR -> centered text/button/URL -> bottom full-width CTA + 6px bar
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(SPACE["xs"])

        self.lbl_done_qr = QrCodeCard(max_size=440)
        right.addWidget(self.lbl_done_qr, 1)

        title_lbl = QLabel("ใช้กล้องมือถือสแกน")
        title_lbl.setAlignment(Qt.AlignCenter)
        title_lbl.setStyleSheet(f"font-size: 28px; font-weight: 700; color: {COLORS['ink']};")
        right.addWidget(title_lbl, 0, Qt.AlignHCenter)

        sub_lbl = QLabel("เพื่อดาวน์โหลดรูปและ GIF ของคุณ")
        sub_lbl.setAlignment(Qt.AlignCenter)
        sub_lbl.setStyleSheet(f"font-size: 18px; font-weight: 500; color: {COLORS['ink_muted']};")
        right.addWidget(sub_lbl, 0, Qt.AlignHCenter)

        self.btn_memory_note = QPushButton("เก็บความทรงจำไว้นะ")
        self.btn_memory_note.setProperty("class", "SecondaryBtn")
        self.btn_memory_note.setFixedHeight(44)
        self.btn_memory_note.setCursor(Qt.PointingHandCursor)
        self.btn_memory_note.clicked.connect(self._on_memory_note_clicked)
        right.addWidget(self.btn_memory_note, 0, Qt.AlignHCenter)

        # Centered inset URL box with compact Copy button
        url_box = QFrame()
        url_box.setObjectName("UrlBox")
        url_box.setMinimumWidth(480)
        url_box.setMaximumWidth(580)
        url_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        url_lay = QHBoxLayout(url_box)
        url_lay.setContentsMargins(16, 8, 10, 8)
        url_lay.setSpacing(SPACE["xs"])

        self.lbl_done_url = QLabel("")
        self.lbl_done_url.setAlignment(Qt.AlignCenter)
        self.lbl_done_url.setStyleSheet(f"font-size: 15px; color: {COLORS['ink_muted']}; border:none; background:transparent;")
        self.lbl_done_url.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_done_url.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        url_lay.addWidget(self.lbl_done_url, 1)

        self.btn_copy_url = QPushButton("คัดลอก")
        self.btn_copy_url.setProperty("class", "SecondaryBtn")
        self.btn_copy_url.setFixedHeight(36)
        self.btn_copy_url.setCursor(Qt.PointingHandCursor)
        self.btn_copy_url.clicked.connect(self._copy_download_url)
        url_lay.addWidget(self.btn_copy_url)
        right.addWidget(url_box, 0, Qt.AlignHCenter)

        right.addSpacing(8)

        self.btn_done_finish = QPushButton("เสร็จสิ้น")
        self.btn_done_finish.setProperty("class", "PinkBtn")
        self.btn_done_finish.setFixedHeight(78)
        apply_soft_shadow(self.btn_done_finish, blur=22, y_offset=4, alpha=20)
        self.btn_done_finish.clicked.connect(self.reset_to_welcome)
        right.addWidget(self.btn_done_finish)

        self.qr_countdown_bar = QProgressBar()
        self.qr_countdown_bar.setRange(0, 60)
        self.qr_countdown_bar.setValue(60)
        self.qr_countdown_bar.setTextVisible(False)
        self.qr_countdown_bar.setFixedHeight(6)
        self.qr_countdown_bar.setStyleSheet(
            f"QProgressBar {{ background:{COLORS['blue_soft']}; border:none; border-radius:3px; }}"
            f"QProgressBar::chunk {{ background:{COLORS['pink_accent']}; border-radius:3px; }}"
        )
        right.addWidget(self.qr_countdown_bar)

        body.addLayout(right, 60)
        root.addLayout(body, 1)
        return page

    # ------------------------------------------------------------------
    # Navigation, Fullscreen / ESC & Operator Controls
    # ------------------------------------------------------------------
    def show_page(self, key: str) -> None:
        self.stack.setCurrentWidget(self._pages[key])
        if hasattr(self, "_lv_worker"):
            self._lv_worker.set_active(key in ("SETUP", "SHOOTING"))

    def enter_customer_fullscreen(self) -> None:
        self._lighting_dialog.hide()
        self.operator_bar.hide()
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            self.showFullScreen()

    def exit_customer_fullscreen(self) -> None:
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            self.showNormal()
        self.operator_bar.show()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key_Escape and self.isFullScreen():
            self.exit_customer_fullscreen()
            event.accept()
            return
        if event.key() == Qt.Key_F11:
            if self.isFullScreen():
                self.exit_customer_fullscreen()
            else:
                self.enter_customer_fullscreen()
            event.accept()
            return
        super().keyPressEvent(event)

    def _toggle_lighting_dialog(self) -> None:
        if self._lighting_dialog.isVisible():
            self._lighting_dialog.hide()
        else:
            self._lighting_dialog.set_values(self.runtime.adjustments)
            self._lighting_dialog.show()
            self._lighting_dialog.raise_()

    def _on_adjustments_changed(self, adj: ImageAdjustments) -> None:
        self.runtime.adjustments = adj
        save_adjustments(self.runtime.adjustments_path, adj)

    def _refresh_camera_list(self, auto_switch: bool = False) -> None:
        cams = probe_opencv_cameras(include_virtual=False)
        self.combo_camera.clear()
        if not cams:
            self.combo_camera.addItem(self.runtime.camera.driver_name, -1)
            return
        for c in cams:
            label = f"[Sony] {c['name']}" if c["is_sony"] else c["name"]
            self.combo_camera.addItem(label, c["index"])
        if auto_switch:
            target = next((c for c in cams if c["is_sony"]), cams[0])
            self._switch_opencv_camera(int(target["index"]))

    def _on_camera_combo_selected(self, combo_idx: int) -> None:
        dev_idx = self.combo_camera.itemData(combo_idx)
        if dev_idx is not None and int(dev_idx) >= 0:
            self._switch_opencv_camera(int(dev_idx))

    def _switch_opencv_camera(self, device_index: int) -> None:
        try:
            with self.runtime._capture_lock:
                self.runtime.camera.close()
                new_cam = OpenCVCamera(device_index=device_index)
                self.runtime.camera = new_cam
                self.runtime.bts_recorder._camera = new_cam
                for i in range(self.combo_camera.count()):
                    if self.combo_camera.itemData(i) == device_index:
                        self.combo_camera.setCurrentIndex(i)
                        break
        except CameraError as exc:
            QMessageBox.warning(self, "สลับกล้องไม่สำเร็จ", str(exc))

    # ------------------------------------------------------------------
    # Live View, Filters, Shooting, Selecting, GIF & QR Logic
    # ------------------------------------------------------------------
    def _on_liveview_frame(self, qimg: QImage) -> None:
        pm = QPixmap.fromImage(qimg)
        cur = self.stack.currentWidget()
        if cur is self._pages["SETUP"]:
            sz = self.lbl_setup_lv.size()
            if sz.width() > 8 and sz.height() > 8:
                self.lbl_setup_lv.setPixmap(_crop_fit_pixmap(pm, sz.width() - 4, sz.height() - 4))
        elif cur is self._pages["SHOOTING"]:
            sz = self.lbl_shoot_lv.size()
            if sz.width() > 8 and sz.height() > 8:
                self.lbl_shoot_lv.setPixmap(_crop_fit_pixmap(pm, sz.width() - 4, sz.height() - 4))

    def _refresh_filter_buttons(self) -> None:
        cur_id = self.runtime.sessions.current.filter_id
        for fid, btn in self._filter_buttons.items():
            finfo = FILTERS[fid]
            selected = fid == cur_id
            text_col = COLORS["white"] if fid == "bw_mono" else COLORS["ink"]
            border_w = "3.5px" if selected else "1.5px"
            border_col = COLORS["pink_accent"] if selected else COLORS["border"]
            btn.setText(finfo.name_th)
            btn.setStyleSheet(
                f"background:{finfo.badge_color}; color:{text_col}; "
                f"border:{border_w} solid {border_col}; border-radius:{RADIUS['md']}px; "
                f"font-size:22px; font-weight:700;"
            )

    def _select_filter(self, filter_id: str) -> None:
        try:
            self.runtime.sessions.set_filter(filter_id)
            self._refresh_filter_buttons()
        except Exception as exc:
            logger.warning("Cannot change filter: %s", exc)

    def _start_shooting(self) -> None:
        if self._shooting_active:
            return
        st = self.runtime.sessions.lock_and_start()
        self.runtime.storage.session_dir(st.session_id)
        self.runtime.bts_recorder.start(st.session_id)

        self._shooting_active = True
        self.show_page("SHOOTING")
        self._begin_next_shot()

    def _begin_next_shot(self) -> None:
        st = self.runtime.sessions.current
        next_idx = len(st.photos) + 1
        total = st.total_shots
        if next_idx > total or not self._shooting_active:
            self._shooting_active = False
            self._enter_selecting()
            return

        self.lbl_shoot_heading.setText(f"รูปที่ {next_idx} จาก {total}")
        self._update_shot_pills(next_idx)
        self._countdown_total_ms = max(1, st.countdown_seconds) * 1000
        self._countdown_remaining_ms = self._countdown_total_ms
        self.countdown_ring.set_state(st.countdown_seconds, 1.0)
        self._countdown_timer.start()

    def _on_countdown_tick(self) -> None:
        self._countdown_remaining_ms -= 100
        if self._countdown_remaining_ms <= 0:
            self._countdown_timer.stop()
            self.countdown_ring.set_state(0, 0.0)
            self._trigger_capture()
            return
        sec_ceil = (self._countdown_remaining_ms + 999) // 1000
        prog = self._countdown_remaining_ms / max(1, self._countdown_total_ms)
        self.countdown_ring.set_state(sec_ceil, prog)

    def _trigger_capture(self) -> None:
        if hasattr(self, "_flash_overlay"):
            self._flash_overlay.flash()
        self._capture_worker = CaptureShotWorker(self.runtime)
        self._capture_worker.captured.connect(self._on_shot_captured)
        self._capture_worker.failed.connect(self._on_capture_failed)
        self._capture_worker.start()

    def _on_shot_captured(self, updated_state) -> None:
        self._update_shot_pills(len(updated_state.photos) + 1)
        if updated_state.phase == SessionPhase.SELECTING:
            self._shooting_active = False
            self._enter_selecting()
        else:
            QTimer.singleShot(350, self._begin_next_shot)

    def _on_capture_failed(self, err: str) -> None:
        self._shooting_active = False
        QMessageBox.warning(self, "ถ่ายรูปไม่สำเร็จ", err)
        self.reset_to_welcome()

    def _update_shot_pills(self, active_idx: int) -> None:
        st = self.runtime.sessions.current
        captured_map = {p.index: p for p in st.photos}
        sdir = self.runtime.storage.photos_dir(st.session_id)
        for i, pill in enumerate(self._shot_pills, start=1):
            if i in captured_map:
                pm = QPixmap(str(sdir / captured_map[i].filename))
                w = max(48, pill.width() - 4)
                h = max(36, pill.height() - 4)
                pill.setPixmap(_crop_fit_pixmap(pm, w, h))
                pill.setStyleSheet(
                    f"background:{COLORS['mint']}; border:1.5px solid {COLORS['mint_border']}; "
                    f"border-radius:{RADIUS['sm']}px;"
                )
            elif i == active_idx:
                pill.setPixmap(QPixmap())
                pill.setText(str(i))
                pill.setStyleSheet(
                    f"background:{COLORS['yellow']}; border:2.5px solid {COLORS['ink']}; "
                    f"border-radius:{RADIUS['sm']}px; font-size:24px; font-weight:700; color:{COLORS['ink']};"
                )
            else:
                pill.setPixmap(QPixmap())
                pill.setText(str(i))
                pill.setStyleSheet(
                    f"background:{COLORS['white']}; border:1.5px solid {COLORS['border']}; "
                    f"border-radius:{RADIUS['sm']}px; font-size:22px; font-weight:700; color:{COLORS['ink_muted']};"
                )

    # --- SELECTING ---
    def _enter_selecting(self) -> None:
        self._selected_indices = []
        self._frame_page = 0
        if not self._selected_frame_id and self.runtime.frames:
            self._selected_frame_id = next(iter(self.runtime.frames.keys()))
        self.show_page("SELECTING")
        self._render_frame_carousel()
        self._render_pick_grid()
        self._update_frame_preview()

    def _change_frame_page(self, delta: int) -> None:
        frames = list(self.runtime.frames.values())
        total_pages = max(1, (len(frames) + FRAMES_PER_PAGE - 1) // FRAMES_PER_PAGE)
        self._frame_page = max(0, min(self._frame_page + delta, total_pages - 1))
        self._render_frame_carousel()

    def _render_frame_carousel(self) -> None:
        while self._carousel_box.count():
            item = self._carousel_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        frames = list(self.runtime.frames.values())
        total_pages = max(1, (len(frames) + FRAMES_PER_PAGE - 1) // FRAMES_PER_PAGE)
        start = self._frame_page * FRAMES_PER_PAGE
        for tpl in frames[start : start + FRAMES_PER_PAGE]:
            is_sel = tpl.id == self._selected_frame_id
            btn = QPushButton()
            btn.setFixedSize(126, 210)
            btn.setCursor(Qt.PointingHandCursor)
            pm = QPixmap(str(FRAMES_DIR / tpl.overlay_file))
            if not pm.isNull():
                btn.setIcon(QIcon(pm))
                btn.setIconSize(QSize(108, 186))
            btn.setToolTip(f"{tpl.name_th}")
            border_w = "2.5px" if is_sel else "1.5px"
            border = COLORS["pink_accent"] if is_sel else COLORS["border"]
            bg = COLORS["pink_soft"] if is_sel else COLORS["white"]
            btn.setStyleSheet(f"background:{bg}; border:{border_w} solid {border}; border-radius:{RADIUS['sm']}px;")
            btn.clicked.connect(lambda _c, fid=tpl.id: self._choose_frame(fid))
            self._carousel_box.addWidget(btn)

        self.lbl_frame_page.setText(f"หน้า {self._frame_page + 1} จาก {total_pages}")
        self.btn_frame_prev.setEnabled(self._frame_page > 0)
        self.btn_frame_next.setEnabled(self._frame_page < total_pages - 1)

    def _choose_frame(self, frame_id: str) -> None:
        self._selected_frame_id = frame_id
        tpl = self.runtime.frames.get(frame_id)
        if tpl and len(self._selected_indices) > tpl.slot_count:
            self._selected_indices = self._selected_indices[: tpl.slot_count]
        try:
            self.runtime.sessions.set_frame(frame_id)
        except Exception:
            pass
        self._render_frame_carousel()
        self._render_pick_grid()
        self._update_frame_preview()

    def _toggle_photo_pick(self, photo_idx: int) -> None:
        tpl = self.runtime.frames.get(self._selected_frame_id or "")
        max_slots = tpl.slot_count if tpl else 4
        if photo_idx in self._selected_indices:
            self._selected_indices.remove(photo_idx)
        elif len(self._selected_indices) < max_slots:
            self._selected_indices.append(photo_idx)
        self._render_pick_grid()
        self._update_frame_preview()

    def _render_pick_grid(self) -> None:
        st = self.runtime.sessions.current
        sdir = self.runtime.storage.photos_dir(st.session_id)
        photo_map = {p.index: p for p in st.photos}
        for i, tile in enumerate(self._pick_buttons, start=1):
            p = photo_map.get(i)
            is_sel = i in self._selected_indices
            pm = QPixmap(str(sdir / p.filename)) if p else None
            tile.set_tile_state(pm, is_sel)

    def _update_frame_preview(self) -> None:
        tpl = self.runtime.frames.get(self._selected_frame_id or "")
        if not tpl:
            return
        st = self.runtime.sessions.current
        sdir = self.runtime.storage.photos_dir(st.session_id)
        chosen: list[Path | None] = [
            (sdir / f"{idx:02d}.jpg") if i < len(self._selected_indices) else None
            for i, idx in enumerate(self._selected_indices + [0] * max(0, tpl.slot_count - len(self._selected_indices)))
        ][: tpl.slot_count]
        self.frame_preview.set_preview(tpl, chosen)
        self.lbl_select_count.setText(f"เลือกรูปแล้ว {len(self._selected_indices)} จาก {tpl.slot_count}")
        is_ready = len(self._selected_indices) == tpl.slot_count
        self.btn_confirm_frame.setEnabled(is_ready)
        self.btn_confirm_frame.setText("ยืนยัน" if is_ready else f"เลือกให้ครบ {tpl.slot_count} รูปก่อน")

    def _confirm_frame(self) -> None:
        if not self._selected_frame_id:
            return
        self.show_page("RENDERING")
        self._render_worker = RenderDeliverablesWorker(self.runtime, self._selected_frame_id, list(self._selected_indices))
        self._render_worker.finished_ok.connect(self._on_render_complete)
        self._render_worker.failed.connect(lambda err: (QMessageBox.warning(self, "สร้างรูปไม่สำเร็จ", err), self.show_page("SELECTING")))
        self._render_worker.start()

    def _on_render_complete(self, final_state) -> None:
        if final_state.phase == SessionPhase.GIF_PREVIEW and final_state.bts_gif_url:
            self._enter_gif_preview(final_state)
        else:
            self._enter_done(final_state)

    # --- GIF PREVIEW ---
    def _enter_gif_preview(self, st) -> None:
        self.show_page("GIF_PREVIEW")
        gif_file = self.runtime.storage.bts_gif_path(st.session_id)
        if self._gif_movie:
            self._gif_movie.stop()
        if gif_file.exists():
            self._gif_movie = QMovie(str(gif_file))
            self._gif_movie.setScaledSize(QSize(860, 540))
            self.lbl_gif.setMovie(self._gif_movie)
            self._gif_movie.start()

        raw_dur = st.bts_gif_duration_ms or 4500
        self._gif_play_ms = max(3500, min(raw_dur + 400, 18000))
        self._gif_elapsed_ms = 0
        self.gif_progress.setValue(0)
        self._gif_prog_timer.start()
        self._gif_timer.start(self._gif_play_ms)

    def _on_gif_progress_tick(self) -> None:
        self._gif_elapsed_ms += 80
        pct = min(100, int((self._gif_elapsed_ms / max(1, self._gif_play_ms)) * 100))
        self.gif_progress.setValue(pct)

    def _finish_gif_and_show_qr(self) -> None:
        self._gif_timer.stop()
        self._gif_prog_timer.stop()
        if self._gif_movie:
            self._gif_movie.stop()
        try:
            st = self.runtime.sessions.finish_gif_preview()
            self.runtime.storage.save_metadata(st)
        except Exception:
            st = self.runtime.sessions.current
        self._enter_done(st)

    # --- DONE (QR + 60s COUNTDOWN PROGRESS BAR) ---
    def _enter_done(self, st) -> None:
        self.show_page("DONE")
        framed_file = self.runtime.storage.framed_path(st.session_id)
        if framed_file.exists():
            self.lbl_done_framed.set_pixmap(QPixmap(str(framed_file)))
        else:
            self.lbl_done_framed.set_pixmap(None)

        qr_file = self.runtime.storage.qr_path(st.session_id)
        if qr_file.exists():
            self.lbl_done_qr.setPixmap(QPixmap(str(qr_file)))
        else:
            self.lbl_done_qr.setPixmap(None)

        self.lbl_done_url.setText(st.download_url or "")
        self.btn_copy_url.setText("คัดลอก")
        self.btn_memory_note.setText("เก็บความทรงจำไว้นะ")

        self._qr_total_sec = self.runtime.config.shooting.auto_reset_seconds or 60
        self._qr_remain_sec = self._qr_total_sec
        self.qr_countdown_bar.setRange(0, self._qr_total_sec)
        self.qr_countdown_bar.setValue(self._qr_remain_sec)
        self.qr_countdown_bar.setToolTip(f"กลับหน้าแรกอัตโนมัติใน {self._qr_remain_sec} วินาที")
        self._qr_reset_timer.start()

    def _copy_download_url(self) -> None:
        url = self.lbl_done_url.text().strip()
        if url:
            cb = QApplication.clipboard()
            if cb is not None:
                cb.setText(url)
            self.btn_copy_url.setText("คัดลอกแล้ว")
            QTimer.singleShot(2000, lambda: self.btn_copy_url.setText("คัดลอก"))

    def _on_memory_note_clicked(self) -> None:
        url = self.lbl_done_url.text().strip()
        if url:
            cb = QApplication.clipboard()
            if cb is not None:
                cb.setText(url)
        self.btn_memory_note.setText("บันทึกในเครื่องแล้ว")
        QTimer.singleShot(2000, lambda: self.btn_memory_note.setText("เก็บความทรงจำไว้นะ"))

    def _on_qr_countdown_tick(self) -> None:
        self._qr_remain_sec -= 1
        if self._qr_remain_sec <= 0:
            self._qr_reset_timer.stop()
            self.qr_countdown_bar.setValue(0)
            self.reset_to_welcome()
        else:
            self.qr_countdown_bar.setValue(self._qr_remain_sec)
            self.qr_countdown_bar.setToolTip(f"กลับหน้าแรกอัตโนมัติใน {self._qr_remain_sec} วินาที")

    def reset_to_welcome(self) -> None:
        self._shooting_active = False
        self._countdown_timer.stop()
        self._gif_timer.stop()
        self._gif_prog_timer.stop()
        self._qr_reset_timer.stop()
        if self._gif_movie:
            self._gif_movie.stop()
        self.runtime.bts_recorder.stop()
        self.runtime.sessions.reset()
        self._selected_indices = []
        self._refresh_filter_buttons()
        self.show_page("WELCOME")

    def eventFilter(self, obj, event) -> bool:
        if event.type() == event.Resize:
            if obj is getattr(self, "lbl_setup_lv", None) and hasattr(self, "_setup_tape"):
                self._setup_tape.move((obj.width() - self._setup_tape.width()) // 2, -6)
            elif obj is getattr(self, "lbl_shoot_lv", None) and hasattr(self, "_shoot_vf"):
                self._shoot_vf.setGeometry(obj.rect())
            elif obj is getattr(self, "lbl_gif", None) and hasattr(self, "_gif_tape"):
                self._gif_tape.move((obj.width() - self._gif_tape.width()) // 2, -6)
        return super().eventFilter(obj, event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "_flash_overlay"):
            self._flash_overlay.setGeometry(self.rect())

    def closeEvent(self, event) -> None:
        self._countdown_timer.stop()
        self._gif_timer.stop()
        self._gif_prog_timer.stop()
        self._qr_reset_timer.stop()
        if hasattr(self, "_lv_worker"):
            self._lv_worker.stop()
        self._lighting_dialog.close()
        super().closeEvent(event)
