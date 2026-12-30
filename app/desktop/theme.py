"""Centralized Design Tokens & Clean Pastel Stylesheet for SnapNoCap PyQt5 UI (1920x1080 Full HD Kiosk)."""

from __future__ import annotations

import os
import platform
from pathlib import Path

from PyQt5.QtGui import QColor, QFont, QFontDatabase
from PyQt5.QtWidgets import QGraphicsDropShadowEffect, QWidget

FONTS_DIR = Path(__file__).resolve().parent.parent / "web" / "static" / "fonts"

# Detect Raspberry Pi / low-power ARM Linux where software QGraphicsDropShadowEffect causes heavy lag
IS_LOW_POWER = (
    os.getenv("SNAPNOCAP_LOW_POWER", "").lower() in ("1", "true", "yes")
    or (platform.system() == "Linux" and platform.machine().lower() in ("armv7l", "armv6l", "aarch64"))
)

# ---------------------------------------------------------------------------
# Color Tokens (Refined Pastel Pink / Sky Blue / Butter Yellow)
# ---------------------------------------------------------------------------
COLORS = {
    "bg_outer": "#e6f2fc",        # Soft pastel sky canvas
    "bg_card": "#fffdf9",         # Clean warm off-white surface
    "bg_subtle": "#f4f8fd",       # Subtle cool-tinted inset surface
    "bg_preview": "#fff6da",      # Soft butter-cream preview card
    "ink": "#3e3b56",             # Primary plum-slate ink
    "ink_muted": "#687a99",       # Secondary muted slate-blue
    "ink_disabled": "#8f7f87",    # Muted text on disabled primary button
    "border": "#d6e4f2",          # Crisp thin structural border
    "border_strong": "#b9cfe6",   # Hover / active neutral border
    "pink": "#f7b5c8",            # Primary pastel pink
    "pink_hover": "#f4a3bb",      # Primary hover
    "pink_pressed": "#ef95b0",    # Primary pressed
    "pink_accent": "#e38da7",     # Selection highlight / progress accent
    "pink_border": "#e38da7",     # Subtle pink hairline
    "pink_soft": "#fff0f5",       # Blush tint
    "pink_disabled": "#e8dce1",   # Soft dusty pink-gray for disabled confirm
    "blue_soft": "#dcecfc",       # Soft sky accent
    "yellow": "#ffeaa8",          # Butter yellow accent
    "yellow_border": "#e2c872",   # Subtle yellow border
    "mint": "#d4f2e3",            # Captured state mint
    "mint_border": "#92cfb2",     # Mint hairline
    "white": "#ffffff",
}

# ---------------------------------------------------------------------------
# Spacing Scale (1920x1080 Full HD Kiosk proportions)
# ---------------------------------------------------------------------------
SPACE = {
    "xs": 12,
    "sm": 20,
    "md": 28,
    "lg": 40,
}

# ---------------------------------------------------------------------------
# Border Radii (14 - 24 px for Full HD touch display)
# ---------------------------------------------------------------------------
RADIUS = {
    "sm": 14,
    "md": 18,
    "lg": 24,
}

# ---------------------------------------------------------------------------
# Typography Scale (1920x1080 Full HD Kiosk)
# ---------------------------------------------------------------------------
FONT_FAMILY = "Mali"
FONT_SIZE = {
    "hero": 72,
    "heading": 36,
    "subhead": 24,
    "body": 20,
    "label": 17,
    "small": 15,
}


def load_app_fonts() -> str:
    """Register bundled offline Mali .ttf fonts with Qt and return the resolved family name."""
    loaded_family = FONT_FAMILY
    for ttf in sorted(FONTS_DIR.glob("Mali-*.ttf")):
        fid = QFontDatabase.addApplicationFont(str(ttf))
        if fid >= 0:
            families = QFontDatabase.applicationFontFamilies(fid)
            if families:
                loaded_family = families[0]
    return loaded_family


def make_font(size_px: int, weight: int = QFont.Medium) -> QFont:
    f = QFont(FONT_FAMILY)
    f.setPixelSize(size_px)
    f.setWeight(weight)
    return f


def apply_soft_shadow(widget: QWidget, blur: int = 22, y_offset: int = 4, alpha: int = 20) -> None:
    """Attach a whisper-soft drop shadow on desktop; skipped on Pi/ARM to prevent CPU blur lag."""
    if IS_LOW_POWER:
        return
    eff = QGraphicsDropShadowEffect(widget)
    eff.setBlurRadius(blur)
    eff.setXOffset(0)
    eff.setYOffset(y_offset)
    eff.setColor(QColor(62, 59, 86, alpha))
    widget.setGraphicsEffect(eff)


def build_qss(font_family: str = FONT_FAMILY) -> str:
    c = COLORS
    r = RADIUS
    return f"""
QWidget {{
    font-family: "{font_family}", "Prompt", "Sarabun", "Tahoma", "Noto Sans Thai", "Segoe UI", sans-serif;
    color: {c['ink']};
}}

QMainWindow, QWidget#RootWindow {{
    background-color: {c['bg_outer']};
}}

QFrame#OperatorBar {{
    background-color: {c['bg_card']};
    border-bottom: 1px solid {c['border']};
}}

QFrame#StageCard {{
    background-color: {c['bg_card']};
    border: 1px solid {c['border']};
    border-radius: {r['lg']}px;
}}

QLabel#ScreenHeading {{
    font-size: {FONT_SIZE['heading']}px;
    font-weight: 700;
    color: {c['ink']};
}}

QLabel#ScreenBrand {{
    font-size: {FONT_SIZE['subhead']}px;
    font-weight: 600;
    color: {c['ink_muted']};
}}

QLabel#LiveViewFrame {{
    background-color: {c['bg_subtle']};
    border: 2px solid {c['border']};
    border-radius: {r['md']}px;
    font-size: 22px;
    color: {c['ink_muted']};
}}

/* Primary Action Button: single pastel pink, no 3D bevel, no dark border */
QPushButton.PinkBtn {{
    background-color: {c['pink']};
    color: {c['ink']};
    border: none;
    border-radius: {r['md']}px;
    font-size: 24px;
    font-weight: 700;
    padding: 14px 32px;
}}
QPushButton.PinkBtn:hover {{
    background-color: {c['pink_hover']};
}}
QPushButton.PinkBtn:pressed {{
    background-color: {c['pink_pressed']};
}}
QPushButton.PinkBtn:disabled {{
    background-color: {c['pink_disabled']};
    border: none;
    color: {c['ink_disabled']};
}}

/* Secondary Action Button: clean white fill, thin subtle border */
QPushButton.SecondaryBtn {{
    background-color: {c['white']};
    color: {c['ink']};
    border: 1.5px solid {c['border_strong']};
    border-radius: {r['sm']}px;
    font-size: 17px;
    font-weight: 600;
    padding: 8px 20px;
}}
QPushButton.SecondaryBtn:hover {{
    background-color: {c['bg_subtle']};
    border-color: {c['pink_accent']};
}}
QPushButton.SecondaryBtn:pressed {{
    background-color: {c['blue_soft']};
}}
QPushButton.SecondaryBtn:disabled {{
    background-color: {c['bg_subtle']};
    border-color: {c['border']};
    color: {c['ink_muted']};
}}

/* Carousel Nav Button (< and >) */
QPushButton.YellowBtn {{
    background-color: {c['white']};
    color: {c['ink']};
    border: 1.5px solid {c['border_strong']};
    border-radius: {r['sm']}px;
    font-size: 26px;
    font-weight: 700;
}}
QPushButton.YellowBtn:hover {{
    background-color: {c['bg_subtle']};
    border-color: {c['pink_accent']};
}}
QPushButton.YellowBtn:disabled {{
    background-color: {c['bg_subtle']};
    border: 1.5px solid {c['border']};
    color: {c['border_strong']};
}}

/* Clean Operator Bar Controls (uniform 42px height for 1920x1080) */
QPushButton.OpBtn {{
    background-color: {c['white']};
    color: {c['ink']};
    border: 1px solid {c['border']};
    border-radius: 12px;
    font-size: 15px;
    font-weight: 600;
    padding: 8px 18px;
    min-height: 24px;
}}
QPushButton.OpBtn:hover {{
    background-color: {c['bg_subtle']};
    border-color: {c['border_strong']};
}}

QPushButton.OpPinkBtn {{
    background-color: {c['pink']};
    color: {c['ink']};
    border: none;
    border-radius: 12px;
    font-size: 15px;
    font-weight: 700;
    padding: 8px 18px;
    min-height: 24px;
}}
QPushButton.OpPinkBtn:hover {{
    background-color: {c['pink_hover']};
}}

QComboBox#CameraSelect {{
    background-color: {c['white']};
    border: 1px solid {c['border']};
    border-radius: 12px;
    padding: 6px 14px;
    font-size: 15px;
    font-weight: 600;
    min-width: 260px;
    min-height: 24px;
}}
QComboBox#CameraSelect:hover {{
    border-color: {c['border_strong']};
}}

QFrame#UrlBox {{
    background-color: {c['bg_subtle']};
    border: 1.5px solid {c['border']};
    border-radius: {r['sm']}px;
}}
"""
