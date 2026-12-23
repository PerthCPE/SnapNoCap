"""Pre-filter camera lighting & tone adjustments (Brightness, Exposure, Contrast, Saturation, Warmth)."""

from __future__ import annotations

import io
import json
from pathlib import Path

from PIL import Image, ImageEnhance

from app.models import ImageAdjustments


def is_neutral(adj: ImageAdjustments | None) -> bool:
    if adj is None:
        return True
    return (
        abs(adj.brightness - 1.0) < 1e-3
        and abs(adj.exposure) < 1e-3
        and abs(adj.contrast - 1.0) < 1e-3
        and abs(adj.saturation - 1.0) < 1e-3
        and abs(adj.warmth) < 1e-3
    )


def apply_adjustments(img: Image.Image, adj: ImageAdjustments | None) -> Image.Image:
    """Apply operator lighting calibration BEFORE user color filters."""
    if is_neutral(adj) or adj is None:
        return img.convert("RGB")

    out = img.convert("RGB")

    # 1. Exposure / Shadow Lift via fast 256-entry Gamma LUT
    if abs(adj.exposure) >= 1e-3:
        gamma = 2.0 ** (-adj.exposure * 0.85)
        lut = [min(255, max(0, int(round(((i / 255.0) ** gamma) * 255.0)))) for i in range(256)]
        out = out.point(lut * 3)

    # 2. Brightness
    if abs(adj.brightness - 1.0) >= 1e-3:
        out = ImageEnhance.Brightness(out).enhance(adj.brightness)

    # 3. Contrast
    if abs(adj.contrast - 1.0) >= 1e-3:
        out = ImageEnhance.Contrast(out).enhance(adj.contrast)

    # 4. Saturation
    if abs(adj.saturation - 1.0) >= 1e-3:
        out = ImageEnhance.Color(out).enhance(adj.saturation)

    # 5. Warmth (subtle white-balance R/B LUT shift)
    if abs(adj.warmth) >= 1e-3:
        r_scale = 1.0 + adj.warmth * 0.22
        b_scale = 1.0 - adj.warmth * 0.22
        r_lut = [min(255, max(0, int(round(i * r_scale)))) for i in range(256)]
        g_lut = list(range(256))
        b_lut = [min(255, max(0, int(round(i * b_scale)))) for i in range(256)]
        out = out.point(r_lut + g_lut + b_lut)

    return out


def apply_adjustments_to_jpeg(jpeg_bytes: bytes, adj: ImageAdjustments | None) -> bytes:
    """Fast WYSIWYG adjustment on Live View JPEG frames when non-neutral."""
    if is_neutral(adj):
        return jpeg_bytes
    with Image.open(io.BytesIO(jpeg_bytes)) as im:
        adjusted = apply_adjustments(im, adj)
        buf = io.BytesIO()
        adjusted.save(buf, format="JPEG", quality=82)
        return buf.getvalue()


def load_saved_adjustments(path: Path) -> ImageAdjustments:
    if path.exists():
        try:
            return ImageAdjustments.model_validate_json(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return ImageAdjustments()


def save_adjustments(path: Path, adj: ImageAdjustments) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(adj.model_dump(), indent=2), encoding="utf-8")
