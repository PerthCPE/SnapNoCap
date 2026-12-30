"""Color filters implemented with Pillow (lightweight & fast on Raspberry Pi 3)."""

from __future__ import annotations

from PIL import Image, ImageEnhance, ImageOps

from app.models import FilterInfo

FILTERS: dict[str, FilterInfo] = {
    "original": FilterInfo(
        id="original",
        name="Original",
        name_th="ต้นฉบับ",
        css_filter="none",
        badge_color="#eef6fd",
    ),
    "pastel_pop": FilterInfo(
        id="pastel_pop",
        name="Soft Glow",
        name_th="นวลใส",
        css_filter="brightness(1.08) contrast(0.95) saturate(1.14) hue-rotate(-3deg)",
        badge_color="#ffd3de",
    ),
    "warm_peach": FilterInfo(
        id="warm_peach",
        name="Warm",
        name_th="อุ่น",
        css_filter="brightness(1.06) saturate(1.12) sepia(0.16) hue-rotate(-8deg)",
        badge_color="#fff0c2",
    ),
    "cool_soda": FilterInfo(
        id="cool_soda",
        name="Cool",
        name_th="เย็น",
        css_filter="brightness(1.05) contrast(1.04) saturate(1.08) hue-rotate(12deg)",
        badge_color="#cfe6fb",
    ),
    "film_vintage": FilterInfo(
        id="film_vintage",
        name="Film",
        name_th="ฟิล์ม",
        css_filter="sepia(0.28) contrast(1.06) brightness(1.02) saturate(0.92)",
        badge_color="#f4d7bc",
    ),
    "bw_mono": FilterInfo(
        id="bw_mono",
        name="B&W",
        name_th="ขาวดำ",
        css_filter="grayscale(1) contrast(1.15) brightness(1.03)",
        badge_color="#43405f",
    ),
}


def list_filters() -> list[FilterInfo]:
    return list(FILTERS.values())


def _tint_rgb(img: Image.Image, color: tuple[int, int, int], alpha: float) -> Image.Image:
    overlay = Image.new("RGB", img.size, color)
    return Image.blend(img, overlay, alpha)


def apply_filter(img: Image.Image, filter_id: str) -> Image.Image:
    """Apply the specified color filter to a PIL Image and return an RGB image."""
    rgb = img if img.mode == "RGB" else img.convert("RGB")
    if filter_id == "original" or filter_id not in FILTERS:
        return rgb

    if filter_id == "pastel_pop":
        out = ImageEnhance.Brightness(rgb).enhance(1.08)
        out = ImageEnhance.Contrast(out).enhance(0.94)
        out = ImageEnhance.Color(out).enhance(1.15)
        out = _tint_rgb(out, (255, 224, 238), 0.10)
        return out

    if filter_id == "film_vintage":
        out = ImageEnhance.Color(rgb).enhance(0.82)
        out = ImageEnhance.Contrast(out).enhance(1.06)
        out = _tint_rgb(out, (255, 226, 180), 0.14)
        # Gentle lifted shadows for film look
        lut = [min(255, int(14 + i * (241 / 255))) for i in range(256)]
        out = out.point(lut * 3)
        return out

    if filter_id == "bw_mono":
        gray = ImageOps.grayscale(rgb)
        gray = ImageEnhance.Contrast(gray).enhance(1.18)
        gray = ImageEnhance.Brightness(gray).enhance(1.03)
        return gray.convert("RGB")

    if filter_id == "warm_peach":
        out = ImageEnhance.Brightness(rgb).enhance(1.06)
        out = ImageEnhance.Color(out).enhance(1.10)
        out = _tint_rgb(out, (255, 200, 175), 0.14)
        return out

    if filter_id == "cool_soda":
        out = ImageEnhance.Brightness(rgb).enhance(1.05)
        out = ImageEnhance.Contrast(out).enhance(1.05)
        out = _tint_rgb(out, (175, 240, 245), 0.12)
        return out

    return rgb
