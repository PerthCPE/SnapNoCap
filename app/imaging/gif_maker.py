"""Behind-the-scenes (BTS) GIF generator with 1.4x speed-up."""

from __future__ import annotations

import logging
from pathlib import Path

from PIL import Image, ImageOps

from app.imaging.adjustments import apply_adjustments
from app.imaging.filters import apply_filter
from app.models import ImageAdjustments

logger = logging.getLogger(__name__)


def create_bts_gif(
    frame_entries: list[tuple[Path, float]],
    output_path: Path,
    filter_id: str = "original",
    width_px: int = 480,
    speed_multiplier: float = 1.4,
    max_frames: int = 160,
    fallback_photos: list[Path] | None = None,
    adjustments: ImageAdjustments | None = None,
) -> tuple[Path, int]:
    """Build an animated BTS GIF from captured Live View frames sped up by speed_multiplier.

    Returns (output_path, total_duration_ms) so the Kiosk UI can play 1 full
    loop of the BTS GIF right after frame confirmation before showing the QR Code.
    """
    entries = [(p, ts) for p, ts in frame_entries if p.exists()]

    # Fallback to captured still photos if no BTS frames were recorded
    if len(entries) < 2 and fallback_photos:
        existing = [p for p in fallback_photos if p.exists()]
        entries = [(p, idx * 0.65) for idx, p in enumerate(existing)]

    if not entries:
        raise ValueError("No frames available to build BTS GIF")

    # Evenly subsample if above max_frames while keeping original timestamps
    if len(entries) > max_frames:
        step = (len(entries) - 1) / (max_frames - 1)
        indices = [round(i * step) for i in range(max_frames)]
        entries = [entries[i] for i in indices]

    pil_frames: list[Image.Image] = []
    durations_ms: list[int] = []

    for i, (frame_path, ts) in enumerate(entries):
        with Image.open(frame_path) as raw:
            img = ImageOps.exif_transpose(raw).convert("RGB")
            if img.width > width_px:
                new_h = max(1, int(round(img.height * (width_px / img.width))))
                img = img.resize((width_px, new_h), Image.Resampling.LANCZOS)
            calibrated = apply_adjustments(img, adjustments)
            filtered = apply_filter(calibrated, filter_id)
            # Quantize to 128-color adaptive palette for fast Pi 3 encoding & compact size
            quantized = filtered.quantize(colors=128, method=Image.Quantize.MEDIANCUT)
            pil_frames.append(quantized)

        if i + 1 < len(entries):
            delta_s = max(0.05, entries[i + 1][1] - ts)
        elif i > 0:
            delta_s = max(0.05, ts - entries[i - 1][1])
        else:
            delta_s = 0.4

        # Apply 1.4x speed-up: duration_ms = real_delta_ms / speed_multiplier
        dur = int(round((delta_s * 1000.0) / max(0.2, speed_multiplier)))
        dur = max(40, min(dur, 1200))
        durations_ms.append(dur)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    pil_frames[0].save(
        output_path,
        format="GIF",
        save_all=True,
        append_images=pil_frames[1:],
        duration=durations_ms,
        loop=0,
        optimize=True,
        disposal=2,
    )
    total_duration_ms = sum(durations_ms)
    logger.info(
        "Created BTS GIF (%d frames, %.2fx speed, %d ms) -> %s (%.1f KB)",
        len(pil_frames),
        speed_multiplier,
        total_duration_ms,
        output_path,
        output_path.stat().st_size / 1024,
    )
    return output_path, total_duration_ms
