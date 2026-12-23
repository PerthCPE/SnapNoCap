"""Digital frame template loader and Pillow photo compositor."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageOps

from app.models import FrameTemplate

FRAMES_DIR = Path(__file__).resolve().parent.parent / "web" / "static" / "frames"


def load_frame_templates(frames_dir: Path | None = None) -> dict[str, FrameTemplate]:
    """Load all digital frame templates from frames.json."""
    base = frames_dir or FRAMES_DIR
    manifest = base / "frames.json"
    if not manifest.exists():
        return {}
    raw = json.loads(manifest.read_text(encoding="utf-8"))
    templates: dict[str, FrameTemplate] = {}
    for item in raw:
        tpl = FrameTemplate.model_validate(item)
        templates[tpl.id] = tpl
    return templates


def compose_framed_image(
    template: FrameTemplate,
    photo_paths: list[Path],
    output_path: Path,
    frames_dir: Path | None = None,
    jpeg_quality: int = 92,
) -> Path:
    """Place user-selected photos into template slots and overlay the PNG frame."""
    if len(photo_paths) != len(template.slots):
        raise ValueError(
            f"Frame '{template.id}' requires {len(template.slots)} photos, got {len(photo_paths)}"
        )

    base = frames_dir or FRAMES_DIR
    canvas = Image.new("RGBA", (template.canvas_w, template.canvas_h), (255, 255, 255, 255))

    for slot, photo_path in zip(template.slots, photo_paths):
        with Image.open(photo_path) as raw_img:
            fitted = ImageOps.fit(
                ImageOps.exif_transpose(raw_img).convert("RGBA"),
                (slot.w, slot.h),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.5),
            )
            canvas.paste(fitted, (slot.x, slot.y))

    overlay_path = base / template.overlay_file
    if overlay_path.exists():
        with Image.open(overlay_path) as overlay_img:
            overlay_rgba = overlay_img.convert("RGBA")
            if overlay_rgba.size != (template.canvas_w, template.canvas_h):
                overlay_rgba = overlay_rgba.resize(
                    (template.canvas_w, template.canvas_h),
                    Image.Resampling.LANCZOS,
                )
            canvas = Image.alpha_composite(canvas, overlay_rgba)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(output_path, format="JPEG", quality=jpeg_quality, optimize=True)
    return output_path
