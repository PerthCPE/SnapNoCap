"""Interactive Frame Sticker Catalog & Strictly Clamped Sticker Canvas (V2 Sticker Edition)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from PyQt5.QtCore import QByteArray, QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QImage, QMouseEvent, QPainter, QPen, QPixmap
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import QSizePolicy, QWidget

from app.desktop.styles import SVG_ASSETS
from app.desktop.theme import COLORS, IS_LOW_POWER, RADIUS, SPACE
from app.models import FrameTemplate

# 4 extra cute vector SVG stickers to round out the 12-sticker V2 catalog
EXTRA_STICKER_SVGS: dict[str, str] = {
    "crown": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 110 88">'
        '<path fill="#ffe074" stroke="#43405f" stroke-width="3.2" stroke-linejoin="round" '
        'd="M12 72L6 24l26 22L55 12l23 34 26-22-6 48z"/>'
        '<rect x="12" y="66" width="86" height="14" rx="6" fill="#ffadc4" stroke="#43405f" stroke-width="3"/>'
        '<circle cx="55" cy="12" r="6" fill="#ff8fae" stroke="#43405f" stroke-width="2.5"/>'
        '<circle cx="8" cy="22" r="5" fill="#cfe6fb" stroke="#43405f" stroke-width="2.5"/>'
        '<circle cx="102" cy="22" r="5" fill="#cfe6fb" stroke="#43405f" stroke-width="2.5"/>'
        "</svg>"
    ),
    "flower": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 104 104">'
        '<g fill="#ffd3de" stroke="#43405f" stroke-width="3" stroke-linejoin="round">'
        '<circle cx="52" cy="22" r="18"/><circle cx="80" cy="42" r="18"/>'
        '<circle cx="70" cy="76" r="18"/><circle cx="34" cy="76" r="18"/>'
        '<circle cx="24" cy="42" r="18"/>'
        "</g>"
        '<circle cx="52" cy="52" r="19" fill="#ffeaa0" stroke="#43405f" stroke-width="3"/>'
        '<g fill="#43405f"><circle cx="46" cy="50" r="2.6"/><circle cx="58" cy="50" r="2.6"/></g>'
        '<path d="M48 56q4 4 8 0" fill="none" stroke="#43405f" stroke-width="2.5" stroke-linecap="round"/>'
        "</svg>"
    ),
    "glasses": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 136 60">'
        '<g stroke="#43405f" stroke-width="3.5" stroke-linejoin="round" stroke-linecap="round">'
        '<path fill="#ff8fae" d="M35 50C12 36 8 10 26 10c7 0 12 4 15 9 3-5 8-9 15-9 18 0 14 26-9 40l-6 4-6-4z"/>'
        '<path fill="#ff8fae" d="M101 50C78 36 74 10 92 10c7 0 12 4 15 9 3-5 8-9 15-9 18 0 14 26-9 40l-6 4-6-4z"/>'
        '<path fill="none" d="M62 24q6-6 12 0"/>'
        '<path fill="none" d="M6 22l8 2M130 22l-8 2"/>'
        "</g>"
        '<ellipse cx="26" cy="22" rx="4" ry="2.2" fill="#ffffff" opacity="0.7"/>'
        '<ellipse cx="92" cy="22" rx="4" ry="2.2" fill="#ffffff" opacity="0.7"/>'
        "</svg>"
    ),
    "sparkle_pink": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        '<path fill="#ffe074" stroke="#43405f" stroke-width="3" stroke-linejoin="round" '
        'd="M50 8 Q56 44 92 50 Q56 56 50 92 Q44 56 8 50 Q44 44 50 8 Z"/>'
        '<circle cx="82" cy="20" r="7" fill="#ffadc4" stroke="#43405f" stroke-width="2.5"/>'
        '<circle cx="20" cy="80" r="6" fill="#cfe6fb" stroke="#43405f" stroke-width="2.5"/>'
        "</svg>"
    ),
}

# Ordered 12-sticker palette: (key, Thai label)
STICKER_CATALOG: list[tuple[str, str]] = [
    ("bow_pink", "โบว์ชมพู"),
    ("bow_blue", "โบว์ฟ้า"),
    ("heart", "หัวใจ"),
    ("star", "ดาว"),
    ("cloud", "เมฆ"),
    ("cat", "น้องแมว"),
    ("bunny", "กระต่าย"),
    ("bear", "น้องหมี"),
    ("crown", "มงกุฎ"),
    ("flower", "ดอกไม้"),
    ("glasses", "แว่นหัวใจ"),
    ("camera", "กล้อง"),
]


def get_sticker_svg(key: str) -> str:
    return EXTRA_STICKER_SVGS.get(key) or SVG_ASSETS.get(key, "")


def render_sticker_icon_pixmap(key: str, size: int = 64) -> QPixmap:
    """Render a sticker SVG cleanly onto a square QPixmap for palette buttons."""
    svg_xml = get_sticker_svg(key)
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    if not svg_xml:
        return pm
    renderer = QSvgRenderer(QByteArray(svg_xml.encode("utf-8")))
    vb = renderer.defaultSize()
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    if vb.width() > 0 and vb.height() > 0:
        scale = min((size - 8) / vb.width(), (size - 8) / vb.height())
        dw = vb.width() * scale
        dh = vb.height() * scale
        p.save()
        renderer.render(p, QRectF((size - dw) / 2.0, (size - dh) / 2.0, dw, dh))
        p.restore()
    else:
        renderer.render(p, QRectF(4, 4, size - 8, size - 8))
    p.end()
    return pm


@dataclass
class PlacedSticker:
    """A single sticker placed inside the photo frame (normalized coordinates 0..1)."""

    key: str
    nx: float = 0.5
    ny: float = 0.5
    scale: float = 0.24   # width as fraction of frame canvas_w
    angle_deg: float = 0.0


class FrameStickerCanvas(QWidget):
    """Interactive photo-frame sticker editor with 100% strict frame boundary clamping.

    Users can tap/click stickers to select and drag them ONLY within the photo frame bounds.
    No part of a sticker can ever escape outside the frame rectangle.
    """

    selection_changed = pyqtSignal(bool)  # True when a sticker is selected

    def __init__(self, frames_dir: Path, parent: QWidget | None = None):
        super().__init__(parent)
        self._frames_dir = frames_dir
        self._template: FrameTemplate | None = None
        self._photo_paths: list[Path | None] = []
        self._overlay_cache: dict[str, QPixmap] = {}
        self._photo_cache: dict[str, QPixmap] = {}
        self._svg_cache: dict[str, QSvgRenderer] = {}
        self._sticker_pm_cache: dict[str, QPixmap] = {}
        self._bg_cache_key: tuple | None = None
        self._bg_cache_pm: QPixmap | None = None

        self.stickers: list[PlacedSticker] = []
        self.selected_idx: int | None = None
        self._dragging = False
        self._drag_offset = QPointF(0.0, 0.0)

        self.setMinimumSize(420, 560)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)

    # ------------------------------------------------------------------
    # Data & State
    # ------------------------------------------------------------------
    def set_frame_and_photos(self, template: FrameTemplate | None, photo_paths: list[Path | None]) -> None:
        self._template = template
        self._photo_paths = list(photo_paths)
        self._bg_cache_key = None
        self._bg_cache_pm = None
        for st in self.stickers:
            self._clamp_sticker(st)
        self.update()

    def clear_all(self) -> None:
        self.stickers.clear()
        self.selected_idx = None
        self._photo_cache.clear()
        self._bg_cache_key = None
        self._bg_cache_pm = None
        self.selection_changed.emit(False)
        self.update()

    def add_sticker(self, key: str) -> PlacedSticker:
        # Gently stagger new stickers near center so multiple taps don't stack identically
        offset_step = (len(self.stickers) % 5 - 2) * 0.04
        st = PlacedSticker(
            key=key,
            nx=0.5 + offset_step,
            ny=0.5 + offset_step * 0.7,
            scale=0.26,
            angle_deg=0.0,
        )
        self._clamp_sticker(st)
        self.stickers.append(st)
        self.selected_idx = len(self.stickers) - 1
        self.selection_changed.emit(True)
        self.update()
        return st

    def scale_selected(self, delta: float) -> None:
        if self.selected_idx is None or not (0 <= self.selected_idx < len(self.stickers)):
            return
        st = self.stickers[self.selected_idx]
        st.scale = max(0.10, min(0.52, st.scale + delta))
        self._clamp_sticker(st)
        self.update()

    def rotate_selected(self, delta_deg: float) -> None:
        if self.selected_idx is None or not (0 <= self.selected_idx < len(self.stickers)):
            return
        st = self.stickers[self.selected_idx]
        st.angle_deg = (st.angle_deg + delta_deg) % 360.0
        self._clamp_sticker(st)
        self.update()

    def delete_selected(self) -> None:
        if self.selected_idx is None or not (0 <= self.selected_idx < len(self.stickers)):
            return
        self.stickers.pop(self.selected_idx)
        self.selected_idx = len(self.stickers) - 1 if self.stickers else None
        self.selection_changed.emit(self.selected_idx is not None)
        self.update()

    # ------------------------------------------------------------------
    # Geometry & Strict Frame Boundary Clamping
    # ------------------------------------------------------------------
    def _get_renderer(self, key: str) -> QSvgRenderer | None:
        if key not in self._svg_cache:
            xml = get_sticker_svg(key)
            if not xml:
                return None
            self._svg_cache[key] = QSvgRenderer(QByteArray(xml.encode("utf-8")))
        return self._svg_cache[key]

    def _sticker_aspect(self, key: str) -> float:
        r = self._get_renderer(key)
        if r is not None:
            ds = r.defaultSize()
            if ds.width() > 0 and ds.height() > 0:
                return ds.height() / ds.width()
        return 1.0

    def _frame_display_rect(self) -> QRectF:
        """Return the exact on-screen QRectF of the photo frame inside this widget."""
        if self._template is None:
            return QRectF(0, 0, self.width(), self.height())
        pad = SPACE["md"]
        avail_w = max(10.0, self.width() - pad * 2)
        avail_h = max(10.0, self.height() - pad * 2)
        scale = min(avail_w / self._template.canvas_w, avail_h / self._template.canvas_h)
        dw = self._template.canvas_w * scale
        dh = self._template.canvas_h * scale
        ox = (self.width() - dw) / 2.0
        oy = (self.height() - dh) / 2.0
        return QRectF(ox, oy, dw, dh)

    def _clamp_sticker(self, st: PlacedSticker) -> None:
        """Strictly clamp sticker (nx, ny) so its entire rotated bounding box stays inside [0, 1] x [0, 1]."""
        cw = float(self._template.canvas_w) if self._template else 600.0
        ch = float(self._template.canvas_h) if self._template else 1800.0
        aspect = self._sticker_aspect(st.key)

        sw = st.scale * cw
        sh = sw * aspect
        rad = math.radians(st.angle_deg)
        ca = abs(math.cos(rad))
        sa = abs(math.sin(rad))

        half_w = 0.5 * (sw * ca + sh * sa)
        half_h = 0.5 * (sw * sa + sh * ca)

        margin_x = min(0.5, half_w / cw)
        margin_y = min(0.5, half_h / ch)

        st.nx = max(margin_x, min(1.0 - margin_x, st.nx))
        st.ny = max(margin_y, min(1.0 - margin_y, st.ny))

    def move_sticker_normalized(self, idx: int, target_nx: float, target_ny: float) -> None:
        """Programmatically move a sticker and enforce strict frame boundary clamping."""
        if not (0 <= idx < len(self.stickers)):
            return
        st = self.stickers[idx]
        st.nx = target_nx
        st.ny = target_ny
        self._clamp_sticker(st)
        self.update()

    # ------------------------------------------------------------------
    # Mouse / Touch Interaction
    # ------------------------------------------------------------------
    def _hit_test(self, pos: QPointF) -> int | None:
        frect = self._frame_display_rect()
        if not frect.contains(pos):
            return None
        for idx in range(len(self.stickers) - 1, -1, -1):
            st = self.stickers[idx]
            cx = frect.left() + st.nx * frect.width()
            cy = frect.top() + st.ny * frect.height()
            sw = st.scale * frect.width()
            sh = sw * self._sticker_aspect(st.key)
            hit_r = max(sw, sh) * 0.55
            if abs(pos.x() - cx) <= hit_r and abs(pos.y() - cy) <= hit_r:
                return idx
        return None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.LeftButton:
            return
        pos = QPointF(event.pos())
        hit = self._hit_test(pos)
        if hit is not None:
            # Bring tapped sticker to front
            st = self.stickers.pop(hit)
            self.stickers.append(st)
            self.selected_idx = len(self.stickers) - 1
            frect = self._frame_display_rect()
            cx = frect.left() + st.nx * frect.width()
            cy = frect.top() + st.ny * frect.height()
            self._drag_offset = QPointF(pos.x() - cx, pos.y() - cy)
            self._dragging = True
            self.selection_changed.emit(True)
            self.update()
        else:
            self.selected_idx = None
            self._dragging = False
            self.selection_changed.emit(False)
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not self._dragging or self.selected_idx is None:
            return
        frect = self._frame_display_rect()
        if frect.width() <= 1 or frect.height() <= 1:
            return
        pos = QPointF(event.pos())
        target_cx = pos.x() - self._drag_offset.x()
        target_cy = pos.y() - self._drag_offset.y()
        nx = (target_cx - frect.left()) / frect.width()
        ny = (target_cy - frect.top()) / frect.height()
        self.move_sticker_normalized(self.selected_idx, nx, ny)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._dragging = False

    # ------------------------------------------------------------------
    # Rendering (On-Screen & 300 DPI PNG Export)
    # ------------------------------------------------------------------
    def _get_overlay(self, tpl: FrameTemplate) -> QPixmap:
        if tpl.id not in self._overlay_cache:
            pm = QPixmap(str(self._frames_dir / tpl.overlay_file))
            if IS_LOW_POWER and not pm.isNull() and pm.height() > 820:
                pm = pm.scaledToHeight(820, Qt.SmoothTransformation)
            self._overlay_cache[tpl.id] = pm
        return self._overlay_cache[tpl.id]

    def _get_photo(self, path: Path) -> QPixmap:
        key = str(path)
        if key not in self._photo_cache:
            pm = QPixmap(key)
            if IS_LOW_POWER and not pm.isNull() and max(pm.width(), pm.height()) > 640:
                pm = pm.scaled(640, 640, Qt.KeepAspectRatio, Qt.FastTransformation)
            self._photo_cache[key] = pm
        return self._photo_cache[key]

    def _get_sticker_pixmap(self, key: str) -> QPixmap | None:
        """Pre-rasterize sticker SVG once at crisp 192px width for 60 FPS Pi 3 dragging."""
        if key not in self._sticker_pm_cache:
            r = self._get_renderer(key)
            if r is None:
                return None
            aspect = self._sticker_aspect(key)
            pw = 192
            ph = max(1, int(round(pw * aspect)))
            pm = QPixmap(pw, ph)
            pm.fill(Qt.transparent)
            sp = QPainter(pm)
            sp.setRenderHint(QPainter.Antialiasing, True)
            r.render(sp, QRectF(0, 0, pw, ph))
            sp.end()
            self._sticker_pm_cache[key] = pm
        return self._sticker_pm_cache[key]

    def _paint_stickers(self, p: QPainter, target_rect: QRectF, draw_selection: bool) -> None:
        p.save()
        # Belt-and-suspenders: clip strictly to the photo frame rectangle
        p.setClipRect(target_rect)
        for idx, st in enumerate(self.stickers):
            cx = target_rect.left() + st.nx * target_rect.width()
            cy = target_rect.top() + st.ny * target_rect.height()
            sw = st.scale * target_rect.width()
            sh = sw * self._sticker_aspect(st.key)

            p.save()
            p.translate(cx, cy)
            p.rotate(st.angle_deg)
            box = QRectF(-sw / 2.0, -sh / 2.0, sw, sh)
            if draw_selection:
                # On-screen interactive path: blit pre-rasterized pixmap (zero SVG tessellation during drag!)
                pm = self._get_sticker_pixmap(st.key)
                if pm is not None:
                    p.drawPixmap(box, pm, QRectF(0, 0, pm.width(), pm.height()))
            else:
                # Final 300 DPI PNG export path: full vector precision
                renderer = self._get_renderer(st.key)
                if renderer is not None:
                    renderer.render(p, box)
            if draw_selection and idx == self.selected_idx:
                sel_pen = QPen(QColor(COLORS["pink_accent"]), 2.5, Qt.DashLine)
                p.setPen(sel_pen)
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(box.adjusted(-4, -4, 4, 4), 8, 8)
            p.restore()
        p.restore()

    def render_sticker_layer_png(self, output_path: Path) -> Path | None:
        """Export placed stickers onto a transparent 300 DPI PNG matching template (canvas_w, canvas_h)."""
        if self._template is None or not self.stickers:
            return None
        cw, ch = self._template.canvas_w, self._template.canvas_h
        img = QImage(cw, ch, QImage.Format_RGBA8888)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        self._paint_stickers(p, QRectF(0, 0, cw, ch), draw_selection=False)
        p.end()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(str(output_path), "PNG")
        return output_path

    def _get_cached_frame_bg(self, frect: QRectF) -> QPixmap:
        """Pre-composite photos + 300 DPI frame overlay once at display size for 60 FPS sticker dragging."""
        tpl = self._template
        dw = max(1, int(round(frect.width())))
        dh = max(1, int(round(frect.height())))
        key = (tpl.id if tpl else "", tuple(str(p) for p in self._photo_paths), dw, dh)
        if self._bg_cache_key == key and self._bg_cache_pm is not None:
            return self._bg_cache_pm

        pm = QPixmap(dw, dh)
        pm.fill(QColor(COLORS["white"]))
        if tpl is not None:
            bp = QPainter(pm)
            bp.setRenderHint(QPainter.SmoothPixmapTransform, True)
            scale = dw / tpl.canvas_w
            for idx, slot in enumerate(tpl.slots):
                sx = slot.x * scale
                sy = slot.y * scale
                sw = slot.w * scale
                sh = slot.h * scale
                target = QRectF(sx, sy, sw, sh)
                photo_path = self._photo_paths[idx] if idx < len(self._photo_paths) else None
                if photo_path and photo_path.exists():
                    src = self._get_photo(photo_path)
                    if not src.isNull():
                        scaled = src.scaled(
                            int(max(1, sw)),
                            int(max(1, sh)),
                            Qt.KeepAspectRatioByExpanding,
                            Qt.SmoothTransformation,
                        )
                        cx = max(0, (scaled.width() - int(sw)) // 2)
                        cy = max(0, (scaled.height() - int(sh)) // 2)
                        bp.drawPixmap(target, scaled, QRectF(cx, cy, sw, sh))
                        continue
                bp.setBrush(QColor(COLORS["bg_subtle"]))
                bp.setPen(Qt.NoPen)
                bp.drawRect(target)

            ov = self._get_overlay(tpl)
            if not ov.isNull():
                bp.drawPixmap(QRectF(0, 0, dw, dh), ov, QRectF(0, 0, ov.width(), ov.height()))
            bp.end()

        self._bg_cache_key = key
        self._bg_cache_pm = pm
        return pm

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        # Warm soft preview board background
        p.setBrush(QColor(COLORS["bg_preview"]))
        p.setPen(QPen(QColor(COLORS["yellow_border"]), 1.2))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), RADIUS["lg"], RADIUS["lg"])

        if self._template is None:
            p.end()
            return

        frect = self._frame_display_rect()

        # Soft shadow under frame
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(62, 59, 86, 26))
        p.drawRoundedRect(frect.translated(3, 6), 8, 8)

        # Blit pre-composited frame + photos (instant even on Pi 3!)
        bg_pm = self._get_cached_frame_bg(frect)
        p.drawPixmap(frect.topLeft(), bg_pm)

        # Draw subtle pink dashed boundary around the photo frame so user sees exact allowed zone
        p.setPen(QPen(QColor(COLORS["pink_accent"]), 2.0, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRect(frect.adjusted(-1, -1, 1, 1))

        # Draw stickers strictly clipped inside frect
        self._paint_stickers(p, frect, draw_selection=True)
        p.end()
