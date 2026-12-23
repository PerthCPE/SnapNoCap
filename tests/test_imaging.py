"""Tests for Pillow filters, digital frame compositing, and 1.4x BTS GIF generation."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from app.imaging.filters import FILTERS, apply_filter
from app.imaging.frames import FRAMES_DIR, compose_framed_image, load_frame_templates
from app.imaging.gif_maker import create_bts_gif


def test_all_filters_produce_valid_rgb_images():
    src = Image.new("RGB", (320, 240), (200, 120, 80))
    for fid in FILTERS:
        out = apply_filter(src, fid)
        assert out.mode == "RGB"
        assert out.size == src.size
        if fid == "bw_mono":
            r, g, b = out.getpixel((10, 10))
            assert r == g == b


def test_default_frames_and_compositor(tmp_path: Path):
    templates = load_frame_templates(FRAMES_DIR)
    assert len(templates) == 10

    # Create 6 sample photos (enough for 6-slot grid)
    sample_photos: list[Path] = []
    colors = [
        (255, 180, 200),
        (180, 240, 220),
        (255, 230, 170),
        (200, 190, 255),
        (190, 225, 245),
        (240, 205, 185),
    ]
    for i, col in enumerate(colors, start=1):
        p = tmp_path / f"photo_{i}.jpg"
        Image.new("RGB", (900, 600), col).save(p, format="JPEG")
        sample_photos.append(p)

    for tpl in templates.values():
        chosen = sample_photos[: tpl.slot_count]
        out_path = tmp_path / f"framed_{tpl.id}.jpg"
        compose_framed_image(tpl, chosen, out_path, frames_dir=FRAMES_DIR)
        assert out_path.exists()
        with Image.open(out_path) as result:
            assert result.size == (tpl.canvas_w, tpl.canvas_h)


def test_bts_gif_1_4x_speed_multiplier(tmp_path: Path):
    # Create 5 BTS frames spaced 0.50s apart -> real span = 2.0s (4 intervals of 500ms + last 500ms = 2500ms)
    # At 1.4x speed, each 500ms interval should become round(500 / 1.4) = 357ms -> total ~1785ms
    entries: list[tuple[Path, float]] = []
    for i in range(5):
        fp = tmp_path / f"bts_{i}.jpg"
        Image.new("RGB", (640, 426), (255 - i * 25, 190 + i * 10, 220)).save(fp, format="JPEG")
        entries.append((fp, i * 0.50))

    gif_out = tmp_path / "bts_1.4x.gif"
    path, total_ms = create_bts_gif(
        frame_entries=entries,
        output_path=gif_out,
        filter_id="pastel_pop",
        width_px=480,
        speed_multiplier=1.4,
    )
    assert path.exists()
    # 5 frames * 357ms = 1785ms
    assert 1650 <= total_ms <= 1900

    with Image.open(path) as gif_img:
        assert gif_img.format == "GIF"
        assert gif_img.is_animated
        assert gif_img.n_frames == 5
        assert gif_img.width == 480
