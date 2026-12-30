"""Custom lightweight PyQt5 widgets for SnapNoCap Desktop UI (1920x1080 Full HD Kiosk)."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PyQt5.QtCore import QByteArray, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTransform,
)
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from app.desktop.styles import SVG_ASSETS
from app.desktop.theme import COLORS, IS_LOW_POWER, RADIUS, SPACE, apply_soft_shadow, make_font
from app.models import FrameTemplate, ImageAdjustments


def _draw_sparkle(p: QPainter, cx: float, cy: float, radius: float, color: QColor) -> None:
    """Draw a crisp 4-point pastel sparkle star at (cx, cy)."""
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    path = QPainterPath()
    inner = radius * 0.24
    path.moveTo(cx, cy - radius)
    path.quadTo(cx + inner, cy - inner, cx + radius, cy)
    path.quadTo(cx + inner, cy + inner, cx, cy + radius)
    path.quadTo(cx - inner, cy + inner, cx - radius, cy)
    path.quadTo(cx - inner, cy - inner, cx, cy - radius)
    path.closeSubpath()
    p.drawPath(path)
    p.restore()


def _draw_washi_tape(
    p: QPainter,
    cx: float,
    cy: float,
    w: float,
    h: float,
    angle_deg: float = -3.0,
    base_hex: str = "#ffd6e3",
    stripe_hex: str = "#ffbdd1",
) -> None:
    """Draw a soft diagonal-striped pastel washi tape strip centered at (cx, cy)."""
    p.save()
    p.translate(cx, cy)
    p.rotate(angle_deg)
    rect = QRectF(-w / 2.0, -h / 2.0, w, h)
    clip = QPainterPath()
    clip.addRoundedRect(rect, 3.5, 3.5)
    p.setClipPath(clip)

    base_col = QColor(base_hex)
    base_col.setAlpha(215)
    p.setPen(Qt.NoPen)
    p.setBrush(base_col)
    p.drawRect(rect)

    stripe_col = QColor(stripe_hex)
    stripe_col.setAlpha(185)
    p.setPen(QPen(stripe_col, 6.0))
    step = 16
    x = -w
    while x < w * 1.5:
        p.drawLine(QPointF(x, -h), QPointF(x + h * 1.4, h))
        x += step

    p.setClipping(False)
    border_col = QColor(COLORS["white"])
    border_col.setAlpha(140)
    p.setPen(QPen(border_col, 1.0))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(rect, 3.5, 3.5)
    p.restore()


class SparkleBadge(QWidget):
    """Lightweight 4-point pastel sparkle decoration (0% idle CPU)."""

    def __init__(self, size: int = 34, color_hex: str = "#ffc94d", parent: QWidget | None = None):
        super().__init__(parent)
        self._color = QColor(color_hex)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setStyleSheet("background: transparent;")

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        _draw_sparkle(p, self.width() / 2.0, self.height() / 2.0, min(self.width(), self.height()) * 0.45, self._color)
        p.end()


class WashiTapeWidget(QWidget):
    """Floating pastel washi tape strip pinned to the top edge of a card or live view."""

    def __init__(
        self,
        width: int = 136,
        height: int = 28,
        angle_deg: float = -3.0,
        base_hex: str = "#ffd6e3",
        stripe_hex: str = "#ffbdd1",
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self._tw = width
        self._th = height
        self._angle = angle_deg
        self._base_hex = base_hex
        self._stripe_hex = stripe_hex
        self.setFixedSize(width + 18, height + 18)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setStyleSheet("background: transparent;")

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        _draw_washi_tape(
            p,
            self.width() / 2.0,
            self.height() / 2.0,
            self._tw,
            self._th,
            self._angle,
            self._base_hex,
            self._stripe_hex,
        )
        p.end()


class ViewfinderOverlay(QWidget):
    """Pastel pink camera viewfinder 4-corner brackets + top washi tape overlaid on Live View."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setStyleSheet("background: transparent;")

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        if w < 100 or h < 100:
            p.end()
            return

        # Subtle pastel pink viewfinder corner brackets
        margin = 28
        arm = 44
        r = 14
        pen = QPen(QColor(COLORS["pink"]), 5.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        # Top-Left
        tl = QPainterPath()
        tl.moveTo(margin, margin + arm)
        tl.lineTo(margin, margin + r)
        tl.quadTo(margin, margin, margin + r, margin)
        tl.lineTo(margin + arm, margin)
        p.drawPath(tl)

        # Top-Right
        tr = QPainterPath()
        tr.moveTo(w - margin - arm, margin)
        tr.lineTo(w - margin - r, margin)
        tr.quadTo(w - margin, margin, w - margin, margin + r)
        tr.lineTo(w - margin, margin + arm)
        p.drawPath(tr)

        # Bottom-Left
        bl = QPainterPath()
        bl.moveTo(margin, h - margin - arm)
        bl.lineTo(margin, h - margin - r)
        bl.quadTo(margin, h - margin, margin + r, h - margin)
        bl.lineTo(margin + arm, h - margin)
        p.drawPath(bl)

        # Bottom-Right
        br = QPainterPath()
        br.moveTo(w - margin - arm, h - margin)
        br.lineTo(w - margin - r, h - margin)
        br.quadTo(w - margin, h - margin, w - margin, h - margin - r)
        br.lineTo(w - margin, h - margin - arm)
        p.drawPath(br)

        # Cute washi tape pinning the top-center of the viewfinder
        _draw_washi_tape(p, w / 2.0, 13.0, 140.0, 22.0, -2.2, "#ffd6e3", "#ffbdd1")
        p.end()


class LiveViewCanvas(QWidget):
    """Ultra-lightweight Live View widget:
    1) Unclipped fast drawImage from 32-bit RGB32 QImage (zero pixel-format conversion on Wayland)
    2) Compact corner + tape pixmap slices + 4 thin border rects (~95% less alpha-blending than full-screen overlay!)
    Zero QPainterPath math or antialiasing per frame!
    """

    def __init__(
        self,
        placeholder: str = "Live View",
        show_viewfinder: bool = False,
        show_tape: bool = True,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self._placeholder = placeholder
        self._show_viewfinder = show_viewfinder
        self._show_tape = show_tape
        self._image: QImage | None = None
        self._overlay_slices: list[tuple[int, int, QPixmap]] = []
        self._overlay_corner_sz: int = 0
        self._overlay_size: tuple[int, int] = (0, 0)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

    def set_frame(self, qimg: QImage) -> None:
        self._image = qimg
        self.update()

    def clear_frame(self) -> None:
        self._image = None
        self.update()

    def _ensure_overlay_slices(self, w: int, h: int) -> None:
        if self._overlay_size == (w, h) and self._overlay_slices:
            return
        pm = QPixmap(w, h)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(2.0, 2.0, w - 4.0, h - 4.0)

        if self._show_viewfinder and w >= 120 and h >= 120:
            margin, arm, r = 28, 44, 14
            p.setPen(QPen(QColor(COLORS["pink"]), 5.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            for path in self._corner_paths(w, h, margin, arm, r):
                p.drawPath(path)

        if self._show_tape:
            _draw_washi_tape(p, w / 2.0, 12.0, 140.0, 22.0, -2.2, "#ffd6e3", "#ffbdd1")

        outer_mask = QPainterPath()
        outer_mask.addRect(QRectF(0, 0, w, h))
        inner_round = QPainterPath()
        inner_round.addRoundedRect(rect, RADIUS["md"], RADIUS["md"])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(COLORS["bg_card"]))
        p.drawPath(outer_mask.subtracted(inner_round))

        p.setPen(QPen(QColor(COLORS["border"]), 2.0))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, RADIUS["md"], RADIUS["md"])
        p.end()

        # Slice into small corner + tape pixmaps to avoid alpha-blending ~95% empty center pixels
        c = min(w // 2, h // 2, 92 if self._show_viewfinder else max(28, int(RADIUS["md"]) + 8))
        slices: list[tuple[int, int, QPixmap]] = [
            (0, 0, pm.copy(0, 0, c, c)),
            (w - c, 0, pm.copy(w - c, 0, c, c)),
            (0, h - c, pm.copy(0, h - c, c, c)),
            (w - c, h - c, pm.copy(w - c, h - c, c, c)),
        ]
        if self._show_tape and w > c * 2 + 20:
            tw = min(172, w - c * 2)
            th = min(34, h)
            tx = (w - tw) // 2
            slices.append((tx, 0, pm.copy(tx, 0, tw, th)))

        self._overlay_slices = slices
        self._overlay_corner_sz = c
        self._overlay_size = (w, h)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        w, h = self.width(), self.height()
        if w <= 4 or h <= 4:
            p.end()
            return

        rect = QRectF(2.0, 2.0, w - 4.0, h - 4.0)
        if self._image is not None and not self._image.isNull():
            iw, ih = self._image.width(), self._image.height()
            scale = max(w / max(1, iw), h / max(1, ih))
            src_w = w / scale
            src_h = h / scale
            src_x = max(0.0, (iw - src_w) / 2.0)
            src_y = max(0.0, (ih - src_h) / 2.0)
            if not IS_LOW_POWER:
                p.setRenderHint(QPainter.SmoothPixmapTransform, True)
            p.drawImage(rect, self._image, QRectF(src_x, src_y, src_w, src_h))
        else:
            p.fillRect(rect, QColor(COLORS["bg_subtle"]))
            p.setPen(QColor(COLORS["ink_muted"]))
            p.setFont(make_font(22, QFont.Medium))
            p.drawText(rect, Qt.AlignCenter, self._placeholder)

        self._ensure_overlay_slices(w, h)
        c = self._overlay_corner_sz
        bg_col = QColor(COLORS["bg_card"])
        bd_col = QColor(COLORS["border"])
        # Straight 2px outer bg + 2px border along edges between the 4 corner slices (opaque fillRect = instant!)
        if w > c * 2:
            p.fillRect(c, 0, w - c * 2, 2, bg_col)
            p.fillRect(c, 1, w - c * 2, 2, bd_col)
            p.fillRect(c, h - 2, w - c * 2, 2, bg_col)
            p.fillRect(c, h - 3, w - c * 2, 2, bd_col)
        if h > c * 2:
            p.fillRect(0, c, 2, h - c * 2, bg_col)
            p.fillRect(1, c, 2, h - c * 2, bd_col)
            p.fillRect(w - 2, c, 2, h - c * 2, bg_col)
            p.fillRect(w - 3, c, 2, h - c * 2, bd_col)

        for sx, sy, spm in self._overlay_slices:
            p.drawPixmap(sx, sy, spm)
        p.end()

    @staticmethod
    def _corner_paths(w: int, h: int, m: int, arm: int, r: int) -> list[QPainterPath]:
        tl = QPainterPath()
        tl.moveTo(m, m + arm); tl.lineTo(m, m + r); tl.quadTo(m, m, m + r, m); tl.lineTo(m + arm, m)
        tr = QPainterPath()
        tr.moveTo(w - m - arm, m); tr.lineTo(w - m - r, m); tr.quadTo(w - m, m, w - m, m + r); tr.lineTo(w - m, m + arm)
        bl = QPainterPath()
        bl.moveTo(m, h - m - arm); bl.lineTo(m, h - m - r); bl.quadTo(m, h - m, m + r, h - m); bl.lineTo(m + arm, h - m)
        br = QPainterPath()
        br.moveTo(w - m - arm, h - m); br.lineTo(w - m - r, h - m); br.quadTo(w - m, h - m, w - m, h - m - r); br.lineTo(w - m, h - m - arm)
        return [tl, tr, bl, br]


class ShutterFlashOverlay(QWidget):
    """Lightweight full-window white camera shutter flash (snappy 1-step on Pi 3, smooth fade on desktop)."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._alpha = 0
        self.hide()
        self._timer = QTimer(self)
        self._timer.setInterval(75 if IS_LOW_POWER else 25)
        self._timer.timeout.connect(self._tick)

    def flash(self) -> None:
        if self.parentWidget() is not None:
            self.setGeometry(self.parentWidget().rect())
        self._alpha = 185 if IS_LOW_POWER else 210
        self.show()
        self.raise_()
        self.update()
        self._timer.start()

    def _tick(self) -> None:
        step = 190 if IS_LOW_POWER else 38
        self._alpha = max(0, self._alpha - step)
        if self._alpha <= 0:
            self._timer.stop()
            self.hide()
        else:
            self.update()

    def paintEvent(self, event) -> None:
        if self._alpha <= 0:
            return
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(255, 255, 255, self._alpha))
        p.end()


class TiltedSvgLabel(QLabel):
    """Renders an SVG accent once onto a rotated transparent QPixmap (zero per-frame CPU)."""

    def __init__(self, asset_key: str, width: int, height: int, tilt_deg: float = 0.0, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setStyleSheet("background: transparent;")
        svg_xml = SVG_ASSETS.get(asset_key, "")
        if not svg_xml:
            return
        renderer = QSvgRenderer(QByteArray(svg_xml.encode("utf-8")))
        base = QPixmap(width, height)
        base.fill(Qt.transparent)
        painter = QPainter(base)
        painter.setRenderHint(QPainter.Antialiasing, True)
        renderer.render(painter, QRectF(0, 0, width, height))
        painter.end()

        if abs(tilt_deg) > 0.1:
            rotated = base.transformed(QTransform().rotate(tilt_deg), Qt.SmoothTransformation)
            self.setPixmap(rotated)
            self.setFixedSize(rotated.size())
        else:
            self.setPixmap(base)
            self.setFixedSize(width, height)


class GinghamWelcomeArt(QWidget):
    """Calm soft-pastel gradient hero card with two sample photo strips pinned by washi tape & sparkles."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumSize(360, 460)
        self._render_cache: QPixmap | None = None
        self._render_cache_size: tuple[int, int] = (0, 0)

    def _build_cache(self, w: int, h: int) -> QPixmap:
        pm = QPixmap(max(1, w), max(1, h))
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)

        grad = QLinearGradient(0, 0, w, h)
        grad.setColorAt(0.0, QColor("#fff1f6"))
        grad.setColorAt(0.55, QColor("#fdf7fb"))
        grad.setColorAt(1.0, QColor("#eaf4fd"))

        card_rect = QRectF(0.5, 0.5, w - 1, h - 1)
        p.setBrush(grad)
        p.setPen(QPen(QColor(COLORS["border"]), 1.5))
        p.drawRoundedRect(card_rect, RADIUS["lg"], RADIUS["lg"])

        # Proportional soft pastel ambient circles
        c1 = min(w, h) * 0.22
        c2 = min(w, h) * 0.19
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(247, 181, 200, 36))
        p.drawEllipse(QRectF(w * 0.06, h * 0.06, c1, c1))
        p.setBrush(QColor(255, 234, 168, 52))
        p.drawEllipse(QRectF(w * 0.72, h * 0.76, c2, c2))

        # Subtle pastel sparkles in empty corners
        _draw_sparkle(p, w * 0.84, h * 0.13, 18, QColor("#ffd059"))
        _draw_sparkle(p, w * 0.89, h * 0.18, 9, QColor("#ff9ebc"))
        _draw_sparkle(p, w * 0.12, h * 0.84, 14, QColor("#9ecbf5"))

        tile_colors = [
            QColor("#fde2ea"),
            QColor("#dcecfc"),
            QColor("#fff0be"),
            QColor("#e2f5ec"),
        ]
        sw = min(230, int(w * 0.30))
        sh = min(640, int(h * 0.76))
        tile_gap = max(8, int(sh * 0.022))
        pad_x = max(10, int(sw * 0.075))
        pad_top = max(12, int(sh * 0.032))
        footer_pad = max(16, int(sh * 0.05))
        tile_h = (sh - pad_top * 2 - tile_gap * 3 - footer_pad) // 4

        for cx_ratio, cy_ratio, angle, bg_hex, tape_base, tape_stripe, tape_ang in (
            (0.35, 0.50, -5.0, COLORS["white"], "#ffd6e3", "#ffbdd1", -8.0),
            (0.65, 0.54, 5.0, COLORS["pink_soft"], "#d4e8fc", "#b8daf9", 9.0),
        ):
            p.save()
            p.translate(w * cx_ratio, h * cy_ratio)
            p.rotate(angle)

            p.setPen(Qt.NoPen)
            p.setBrush(QColor(62, 59, 86, 22))
            p.drawRoundedRect(QRectF(-sw / 2 + 4, -sh / 2 + 8, sw, sh), 14, 14)

            p.setBrush(QColor(bg_hex))
            p.setPen(QPen(QColor(COLORS["border_strong"]), 1.2))
            p.drawRoundedRect(QRectF(-sw / 2, -sh / 2, sw, sh), 14, 14)

            p.setPen(Qt.NoPen)
            for i, col in enumerate(tile_colors):
                p.setBrush(col)
                ty = -sh / 2 + pad_top + i * (tile_h + tile_gap)
                p.drawRoundedRect(QRectF(-sw / 2 + pad_x, ty, sw - pad_x * 2, tile_h), 8, 8)

            # Cute pastel washi tape pinning the top of each sample strip
            _draw_washi_tape(p, 0.0, -sh / 2 + 2.0, sw * 0.48, 22.0, tape_ang, tape_base, tape_stripe)
            p.restore()

        p.end()
        return pm

    def paintEvent(self, event) -> None:
        w, h = self.width(), self.height()
        if self._render_cache is None or self._render_cache_size != (w, h):
            self._render_cache = self._build_cache(w, h)
            self._render_cache_size = (w, h)
        p = QPainter(self)
        p.drawPixmap(0, 0, self._render_cache)
        p.end()


class CountdownRingWidget(QWidget):
    """Butter-yellow countdown circle with draining pink ring + gentle 3-second pulse (244x244)."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(244, 244)
        self._seconds_left = 10
        self._progress = 1.0  # 1.0 = full ring, 0.0 = empty
        self._pulse_phase = 0.0  # 0.0..1.0 pulse highlight on final 3 seconds
        self._last_paint_key: tuple[int, int, int] = (-1, -1, -1)

    def set_state(self, seconds_left: int, progress: float) -> None:
        prev_sec = self._seconds_left
        self._seconds_left = max(0, seconds_left)
        self._progress = max(0.0, min(1.0, progress))
        if 1 <= self._seconds_left <= 3:
            if self._seconds_left != prev_sec:
                self._pulse_phase = 1.0
            else:
                self._pulse_phase = max(0.0, self._pulse_phase - 0.16)
        else:
            self._pulse_phase = 0.0
        paint_key = (self._seconds_left, int(round(self._progress * 60)), int(round(self._pulse_phase * 10)))
        if paint_key != self._last_paint_key:
            self._last_paint_key = paint_key
            self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()

        # Soft warm pink halo during final 3 seconds
        if 1 <= self._seconds_left <= 3:
            halo_alpha = int(45 + 65 * self._pulse_phase)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(247, 181, 200, halo_alpha))
            p.drawEllipse(QRectF(2, 2, w - 4, h - 4))

        ring_rect = QRectF(12, 12, w - 24, h - 24)
        p.setPen(QPen(QColor(COLORS["blue_soft"]), 8.0, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(ring_rect, 0, 360 * 16)

        p.setPen(QPen(QColor(COLORS["pink_accent"]), 8.0, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(ring_rect, 90 * 16, int(-360 * 16 * self._progress))

        # Slight gentle expansion (+4px) when pulsing on 3, 2, 1
        grow = 4.0 * self._pulse_phase
        inner = QRectF(26 - grow, 26 - grow, w - 52 + grow * 2, h - 52 + grow * 2)
        p.setBrush(QColor(COLORS["yellow"]))
        p.setPen(QPen(QColor(COLORS["ink"]), 3.5))
        p.drawEllipse(inner)

        font_px = int(68 + 6 * self._pulse_phase)
        p.setFont(make_font(font_px, QFont.Bold))
        p.setPen(QColor(COLORS["ink"]))
        p.drawText(inner, Qt.AlignCenter, str(self._seconds_left))
        p.end()


class PhotoPickTile(QPushButton):
    """Selectable photo tile: pre-caches cropped pixmap at display size for instant Pi 3 taps."""

    def __init__(self, index_num: int, parent: QWidget | None = None):
        super().__init__(parent)
        self._index_num = index_num
        self._pixmap: QPixmap | None = None
        self._scaled_cache: QPixmap | None = None
        self._scaled_cache_size: tuple[int, int] = (0, 0)
        self._selected = False
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(110, 90)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setFlat(True)
        self.setStyleSheet("background: transparent; border: none;")

    def set_tile_state(self, pixmap: QPixmap | None, selected: bool) -> None:
        new_pm = pixmap if (pixmap is not None and not pixmap.isNull()) else None
        if new_pm is not self._pixmap:
            self._pixmap = new_pm
            self._scaled_cache = None
            self._scaled_cache_size = (0, 0)
        self._selected = selected
        self.update()

    def _get_cropped_pixmap(self, tw: int, th: int) -> QPixmap | None:
        if self._pixmap is None:
            return None
        if self._scaled_cache is not None and self._scaled_cache_size == (tw, th):
            return self._scaled_cache
        scaled = self._pixmap.scaled(tw, th, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        cx = max(0, (scaled.width() - tw) // 2)
        cy = max(0, (scaled.height() - th) // 2)
        self._scaled_cache = scaled.copy(cx, cy, tw, th)
        self._scaled_cache_size = (tw, th)
        return self._scaled_cache

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        w, h = self.width(), self.height()
        r = RADIUS["sm"]
        inset = 2.0
        rect = QRectF(inset, inset, w - inset * 2, h - inset * 2)

        clip_path = QPainterPath()
        clip_path.addRoundedRect(rect, r, r)

        p.save()
        p.setClipPath(clip_path)
        cropped = self._get_cropped_pixmap(max(1, int(rect.width())), max(1, int(rect.height())))
        if cropped is not None:
            p.drawPixmap(rect.topLeft(), cropped)
        else:
            p.fillRect(rect, QColor(COLORS["bg_subtle"]))
            p.setPen(QColor(COLORS["ink_muted"]))
            p.setFont(make_font(22, QFont.Bold))
            p.drawText(rect, Qt.AlignCenter, str(self._index_num))
        p.restore()

        if self._selected:
            p.setPen(QPen(QColor(COLORS["pink_accent"]), 2.5))
        else:
            p.setPen(QPen(QColor(COLORS["border"]), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, r, r)

        if self._selected:
            badge_d = max(24.0, min(34.0, min(w, h) * 0.19))
            bx = rect.right() - badge_d - 8.0
            by = rect.top() + 8.0
            badge_rect = QRectF(bx, by, badge_d, badge_d)

            p.setPen(QPen(QColor(COLORS["white"]), 2.0))
            p.setBrush(QColor(COLORS["pink_accent"]))
            p.drawEllipse(badge_rect)

            check_pen = QPen(QColor(COLORS["white"]), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            p.setPen(check_pen)
            p1 = QPointF(bx + badge_d * 0.27, by + badge_d * 0.52)
            p2 = QPointF(bx + badge_d * 0.44, by + badge_d * 0.68)
            p3 = QPointF(bx + badge_d * 0.73, by + badge_d * 0.34)
            p.drawLine(p1, p2)
            p.drawLine(p2, p3)

        p.end()


class FramePreviewWidget(QWidget):
    """Live composited preview of selected photos placed inside the chosen frame (pre-cached for Pi 3)."""

    def __init__(self, frames_dir: Path, parent: QWidget | None = None):
        super().__init__(parent)
        self._frames_dir = frames_dir
        self._template: FrameTemplate | None = None
        self._photo_paths: list[Path | None] = []
        self._overlay_cache: dict[str, QPixmap] = {}
        self._photo_cache: dict[str, QPixmap] = {}
        self._render_cache: QPixmap | None = None
        self._render_cache_key: tuple | None = None
        self.setMinimumSize(300, 420)
        self._bow = TiltedSvgLabel("bow_pink", 74, 54, 10, self)

    def clear_photo_cache(self) -> None:
        self._photo_cache.clear()
        self._render_cache = None
        self._render_cache_key = None

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._bow.move(max(8, self.width() - self._bow.width() - 18), 18)

    def set_preview(self, template: FrameTemplate | None, photo_paths: list[Path | None]) -> None:
        self._template = template
        self._photo_paths = list(photo_paths)
        self._render_cache = None
        self._render_cache_key = None
        self.update()

    def _get_overlay(self, tpl: FrameTemplate) -> QPixmap:
        if tpl.id not in self._overlay_cache:
            pm = QPixmap(str(self._frames_dir / tpl.overlay_file))
            # Downscale preview overlay on Pi 3 to save ~80 MB RAM (final 300 DPI render reads disk directly)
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

    def _build_cache(self, w: int, h: int) -> QPixmap:
        pm = QPixmap(max(1, w), max(1, h))
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.setRenderHint(QPainter.Antialiasing, True)

        p.setBrush(QColor(COLORS["bg_preview"]))
        p.setPen(QPen(QColor(COLORS["yellow_border"]), 1.2))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), RADIUS["md"], RADIUS["md"])

        _draw_sparkle(p, 38.0, h - 40.0, 14.0, QColor("#ff9ebc"))
        _draw_sparkle(p, 62.0, h - 62.0, 8.0, QColor("#9ecbf5"))

        if self._template is not None:
            tpl = self._template
            pad = SPACE["md"]
            avail_w = max(10, w - pad * 2)
            avail_h = max(10, h - pad * 2)
            scale = min(avail_w / tpl.canvas_w, avail_h / tpl.canvas_h)
            dw = tpl.canvas_w * scale
            dh = tpl.canvas_h * scale
            ox = (w - dw) / 2.0
            oy = (h - dh) / 2.0

            p.setPen(Qt.NoPen)
            p.setBrush(QColor(62, 59, 86, 24))
            p.drawRoundedRect(QRectF(ox + 3, oy + 6, dw, dh), 8, 8)
            p.setBrush(QColor(COLORS["white"]))
            p.drawRect(QRectF(ox, oy, dw, dh))

            for idx, slot in enumerate(tpl.slots):
                sx = ox + slot.x * scale
                sy = oy + slot.y * scale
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
                            Qt.FastTransformation if IS_LOW_POWER else Qt.SmoothTransformation,
                        )
                        cx = max(0, (scaled.width() - int(sw)) // 2)
                        cy = max(0, (scaled.height() - int(sh)) // 2)
                        p.drawPixmap(target, scaled, QRectF(cx, cy, sw, sh))
                        continue
                p.setBrush(QColor(COLORS["bg_subtle"]))
                p.setPen(Qt.NoPen)
                p.drawRect(target)
                num_px = max(24, min(42, int(min(sw, sh) * 0.38)))
                p.setPen(QColor(COLORS["ink"]))
                p.setFont(make_font(num_px, QFont.Bold))
                p.drawText(target, Qt.AlignCenter, str(idx + 1))

            ov = self._get_overlay(tpl)
            if not ov.isNull():
                p.drawPixmap(QRectF(ox, oy, dw, dh), ov, QRectF(0, 0, ov.width(), ov.height()))

            _draw_washi_tape(p, w / 2.0, oy + 2.0, min(124.0, dw * 0.55), 22.0, -2.5, "#ffd6e3", "#ffbdd1")
        p.end()
        return pm

    def paintEvent(self, event) -> None:
        w, h = self.width(), self.height()
        key = (w, h, self._template.id if self._template else "", tuple(str(x) for x in self._photo_paths))
        if self._render_cache is None or self._render_cache_key != key:
            self._render_cache = self._build_cache(w, h)
            self._render_cache_key = key
        p = QPainter(self)
        p.drawPixmap(0, 0, self._render_cache)
        p.end()


class FilmPreviewWidget(QWidget):
    """Centered framed film preview (~92% scale, -3 deg tilt, cached offscreen for 0% idle CPU)."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self._render_cache: QPixmap | None = None
        self._render_cache_size: tuple[int, int] = (0, 0)
        self.setMinimumSize(280, 380)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_pixmap(self, pixmap: QPixmap | None) -> None:
        self._pixmap = pixmap if (pixmap is not None and not pixmap.isNull()) else None
        self._render_cache = None
        self._render_cache_size = (0, 0)
        self.update()

    def _build_cache(self, w: int, h: int) -> QPixmap:
        pm = QPixmap(max(1, w), max(1, h))
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        _draw_sparkle(p, 48.0, 56.0, 16.0, QColor("#ffd059"))
        _draw_sparkle(p, 74.0, 82.0, 9.0, QColor("#ff9ebc"))
        _draw_sparkle(p, w - 52.0, h - 62.0, 15.0, QColor("#ff9ebc"))
        _draw_sparkle(p, w - 78.0, h - 90.0, 8.0, QColor("#9ecbf5"))

        if self._pixmap is not None:
            pad = 24
            avail_w = max(10, int((w - pad * 2) * 0.92))
            avail_h = max(10, int((h - pad * 2) * 0.92))
            scaled = self._pixmap.scaled(avail_w, avail_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            dw = float(scaled.width())
            dh = float(scaled.height())

            p.save()
            p.translate(w / 2.0, h / 2.0)
            p.rotate(-3.0)

            p.setPen(Qt.NoPen)
            p.setBrush(QColor(62, 59, 86, 16))
            p.drawRoundedRect(QRectF(-dw / 2.0 - 3, -dh / 2.0 + 9, dw + 6, dh + 6), 12, 12)
            p.setBrush(QColor(62, 59, 86, 26))
            p.drawRoundedRect(QRectF(-dw / 2.0 + 1, -dh / 2.0 + 6, dw, dh), 10, 10)

            p.drawPixmap(QRectF(-dw / 2.0, -dh / 2.0, dw, dh), scaled, QRectF(0, 0, dw, dh))
            _draw_washi_tape(p, 0.0, -dh / 2.0 + 2.0, min(132.0, dw * 0.52), 24.0, 4.0, "#ffd6e3", "#ffbdd1")
            p.restore()
        p.end()
        return pm

    def paintEvent(self, event) -> None:
        w, h = self.width(), self.height()
        if self._render_cache is None or self._render_cache_size != (w, h):
            self._render_cache = self._build_cache(w, h)
            self._render_cache_size = (w, h)
        p = QPainter(self)
        p.drawPixmap(0, 0, self._render_cache)
        p.end()


class QrCodeCard(QWidget):
    """Horizontally centered, responsive square QR card (pre-cached offscreen for 0% idle CPU)."""

    def __init__(self, max_size: int = 440, parent: QWidget | None = None):
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self._render_cache: QPixmap | None = None
        self._render_cache_size: tuple[int, int] = (0, 0)
        self._max_size = max_size
        self.setMinimumSize(220, 220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        # Cute tilted bear mascot tucked neatly in the top-right whitespace beside the QR card
        self._bear = TiltedSvgLabel("bear", 94, 88, 9, self)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        side = max(180, min(self._max_size, self.width() - 24, self.height() - 16))
        qr_right = (self.width() + side) / 2.0
        free_right = self.width() - qr_right
        if free_right >= self._bear.width() + 24:
            self._bear.show()
            bx = int(qr_right + (free_right - self._bear.width()) / 2.0)
            by = int(max(12, (self.height() - side) / 2.0 + 10))
            self._bear.move(bx, by)
        else:
            self._bear.hide()

    def setPixmap(self, pixmap: QPixmap | None) -> None:
        self._pixmap = pixmap if (pixmap is not None and not pixmap.isNull()) else None
        self._render_cache = None
        self._render_cache_size = (0, 0)
        self.update()

    def _build_cache(self, w: int, h: int) -> QPixmap:
        pm = QPixmap(max(1, w), max(1, h))
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        side = max(180, min(self._max_size, w - 24, h - 16))
        ox = (w - side) / 2.0
        oy = (h - side) / 2.0
        card_rect = QRectF(ox, oy, side, side)

        if ox > 70:
            _draw_sparkle(p, ox * 0.52, oy + side * 0.28, 15.0, QColor("#ffd059"))
            _draw_sparkle(p, ox * 0.36, oy + side * 0.38, 8.0, QColor("#ff9ebc"))

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(62, 59, 86, 18))
        p.drawRoundedRect(QRectF(ox - 2, oy + 6, side + 4, side + 4), RADIUS["md"] + 2, RADIUS["md"] + 2)

        p.setBrush(QColor(COLORS["white"]))
        p.setPen(QPen(QColor(COLORS["border"]), 1.5))
        p.drawRoundedRect(card_rect, RADIUS["md"], RADIUS["md"])

        if self._pixmap is not None:
            inner_pad = max(14, int(side * 0.055))
            qr_side = max(10, int(side - inner_pad * 2))
            scaled = self._pixmap.scaled(qr_side, qr_side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            qx = ox + (side - scaled.width()) / 2.0
            qy = oy + (side - scaled.height()) / 2.0
            p.drawPixmap(
                QRectF(qx, qy, scaled.width(), scaled.height()),
                scaled,
                QRectF(0, 0, scaled.width(), scaled.height()),
            )
        p.end()
        return pm

    def paintEvent(self, event) -> None:
        w, h = self.width(), self.height()
        if self._render_cache is None or self._render_cache_size != (w, h):
            self._render_cache = self._build_cache(w, h)
            self._render_cache_size = (w, h)
        p = QPainter(self)
        p.drawPixmap(0, 0, self._render_cache)
        p.end()


class OperatorLightingDialog(QDialog):
    """Floating operator dialog for live Brightness, Exposure, Contrast, Saturation, Warmth & Mirror."""

    adjustments_changed = pyqtSignal(object)  # emits ImageAdjustments

    def __init__(self, initial: ImageAdjustments, on_enter_fullscreen: Callable[[], None], parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("ตั้งค่าแสงกล้อง (Operator)")
        self.setFixedWidth(440)
        self.setStyleSheet(f"QDialog {{ background-color: {COLORS['bg_card']}; }}")
        self._blocking = False
        self._sliders: dict[str, tuple[QSlider, QLabel, float]] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(SPACE["sm"], SPACE["sm"], SPACE["sm"], SPACE["sm"])
        root.setSpacing(SPACE["xs"])

        sub = QLabel("ปรับก่อนใส่ฟิลเตอร์ • กด ESC ออกจากเต็มจอเพื่อกลับมาปรับได้ตลอด")
        sub.setWordWrap(True)
        sub.setStyleSheet(f"font-size: 14px; color: {COLORS['ink_muted']};")
        root.addWidget(sub)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(8)
        presets = [
            ("ห้องมืด (+แสง)", ImageAdjustments(brightness=1.18, exposure=0.45, contrast=1.04, saturation=1.05, warmth=0.04, mirror_live=True)),
            ("คมชัดเข้ม", ImageAdjustments(brightness=1.05, exposure=0.10, contrast=1.22, saturation=1.15, warmth=0.0, mirror_live=True)),
            ("ค่าเริ่มต้น", ImageAdjustments()),
        ]
        for label, adj in presets:
            b = QPushButton(label)
            b.setProperty("class", "SecondaryBtn")
            b.clicked.connect(lambda _chk, a=adj: self._apply_preset(a))
            preset_row.addWidget(b)
        root.addLayout(preset_row)

        specs = [
            ("brightness", "ความสว่าง (Brightness)", 40, 180, 100.0),
            ("exposure", "เปิดเงามืด (Exposure)", -100, 100, 100.0),
            ("contrast", "ความเข้ม (Contrast)", 50, 180, 100.0),
            ("saturation", "ความสดสี (Saturation)", 0, 200, 100.0),
            ("warmth", "โทนอุ่น / เย็น (Warmth)", -50, 50, 100.0),
        ]
        for key, title, mn, mx, div in specs:
            head = QHBoxLayout()
            lbl_title = QLabel(title)
            lbl_title.setStyleSheet("font-size: 15px; font-weight: 600;")
            lbl_val = QLabel("0.00")
            lbl_val.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {COLORS['pink_accent']};")
            head.addWidget(lbl_title)
            head.addStretch()
            head.addWidget(lbl_val)
            root.addLayout(head)

            sl = QSlider(Qt.Horizontal)
            sl.setRange(mn, mx)
            sl.valueChanged.connect(self._on_changed)
            root.addWidget(sl)
            self._sliders[key] = (sl, lbl_val, div)

        self._chk_mirror = QCheckBox("กลับด้านภาพ Live View แบบกระจกเงา (Mirror)")
        self._chk_mirror.setStyleSheet(
            f"font-size: 15px; font-weight: 600; padding: 10px 12px; "
            f"background: {COLORS['bg_subtle']}; border: 1px solid {COLORS['border']}; "
            f"border-radius: {RADIUS['sm']}px;"
        )
        self._chk_mirror.stateChanged.connect(self._on_changed)
        root.addWidget(self._chk_mirror)

        fs_btn = QPushButton("เข้าโหมดเต็มจอ (ซ่อนแถบตั้งค่าให้ลูกค้าใช้)")
        fs_btn.setProperty("class", "PinkBtn")
        fs_btn.setFixedHeight(56)
        fs_btn.setStyleSheet(
            f"background:{COLORS['pink']}; color:{COLORS['ink']}; border:none; "
            f"border-radius:{RADIUS['sm']}px; font-size:16px; font-weight:700;"
        )
        apply_soft_shadow(fs_btn, blur=20, y_offset=4, alpha=18)
        fs_btn.clicked.connect(lambda: (self.hide(), on_enter_fullscreen()))
        root.addWidget(fs_btn)

        self.set_values(initial)

    def set_values(self, adj: ImageAdjustments) -> None:
        self._blocking = True
        for key, (sl, lbl, div) in self._sliders.items():
            val = float(getattr(adj, key))
            sl.setValue(int(round(val * div)))
            lbl.setText(f"+{val:.2f}" if key in ("exposure", "warmth") and val > 0 else f"{val:.2f}")
        self._chk_mirror.setChecked(bool(adj.mirror_live))
        self._blocking = False

    def _apply_preset(self, adj: ImageAdjustments) -> None:
        self.set_values(adj)
        self.adjustments_changed.emit(adj)

    def _on_changed(self) -> None:
        if self._blocking:
            return
        vals: dict[str, float | bool] = {}
        for key, (sl, lbl, div) in self._sliders.items():
            v = sl.value() / div
            vals[key] = round(v, 2)
            lbl.setText(f"+{v:.2f}" if key in ("exposure", "warmth") and v > 0 else f"{v:.2f}")
        vals["mirror_live"] = bool(self._chk_mirror.isChecked())
        self.adjustments_changed.emit(ImageAdjustments(**vals))  # type: ignore[arg-type]
