"""Unit tests for the OpenCV C++ Turbo pipeline (fast_cv, save_captured_bgr, compose_framed_image)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from app.config import AppConfig
from app.imaging.fast_cv import (
    apply_fast_bgr,
    apply_fast_liveview_bgr,
    apply_fast_liveview_bgra,
)
from app.imaging.filters import FILTERS
from app.imaging.frames import FRAMES_DIR, compose_framed_image, load_frame_templates
from app.models import ImageAdjustments
from app.storage.local import LocalStorage


@pytest.mark.parametrize("filter_id", list(FILTERS.keys()))
def test_fast_cv_all_filters_and_adjustments(filter_id: str) -> None:
    bgr = np.zeros((120, 160, 3), dtype=np.uint8)
    bgr[:, :80] = (60, 120, 180)
    bgr[:, 80:] = (200, 140, 80)

    adj = ImageAdjustments(brightness=1.1, exposure=0.2, contrast=1.08, saturation=1.12, warmth=0.1)
    out = apply_fast_liveview_bgr(bgr, adj, filter_id, mirror=False)
    out_bgra = apply_fast_liveview_bgra(bgr, adj, filter_id, mirror=False)
    out_bgr = apply_fast_bgr(bgr, adj, filter_id, mirror=False)

    assert out.shape == (120, 160, 3)
    assert out_bgra.shape == (120, 160, 4)
    assert out_bgr.shape == (120, 160, 3)
    assert out.dtype == np.uint8 and out_bgra.dtype == np.uint8
    assert out.flags["C_CONTIGUOUS"] and out_bgra.flags["C_CONTIGUOUS"]
    if filter_id == "bw_mono":
        assert np.array_equal(out[:, :, 0], out[:, :, 1])
        assert np.array_equal(out[:, :, 1], out[:, :, 2])


def test_fast_cv_mirror_and_identity() -> None:
    bgr = np.zeros((40, 60, 3), dtype=np.uint8)
    bgr[:, :10] = (10, 20, 240)  # BGR -> RGB (240, 20, 10) on left

    out = apply_fast_liveview_bgr(bgr, ImageAdjustments(), "original", mirror=True)
    assert tuple(out[0, -1]) == (240, 20, 10)
    assert tuple(out[0, 0]) == (0, 0, 0)

    out_bgra = apply_fast_liveview_bgra(bgr, ImageAdjustments(), "original", mirror=True)
    assert tuple(out_bgra[0, -1, :3]) == (10, 20, 240)


def test_save_captured_bgr_zero_disk_bounce(tmp_path: Path) -> None:
    cfg = AppConfig()
    cfg.storage.data_dir = str(tmp_path)
    cfg.storage.keep_raw_originals = False
    storage = LocalStorage(cfg)

    bgr = np.full((480, 640, 3), (120, 160, 200), dtype=np.uint8)
    saved = storage.save_captured_bgr("s_turbo", 1, bgr, "pastel_pop", ImageAdjustments(brightness=1.1))
    assert saved.exists()
    assert saved.stat().st_size > 1000


def test_cv2_compose_framed_image_with_sticker(tmp_path: Path) -> None:
    import cv2

    frames = load_frame_templates(FRAMES_DIR)
    tpl = next(iter(frames.values()))
    photos: list[Path] = []
    for i in range(tpl.slot_count):
        p = tmp_path / f"p{i}.jpg"
        cv2.imwrite(str(p), np.full((360, 480, 3), (180, 190, 240), dtype=np.uint8))
        photos.append(p)

    sticker_png = tmp_path / "sticker.png"
    st_layer = np.zeros((tpl.canvas_h, tpl.canvas_w, 4), dtype=np.uint8)
    st_layer[100:200, 100:200] = (200, 100, 255, 220)
    cv2.imwrite(str(sticker_png), st_layer)

    out = compose_framed_image(
        template=tpl,
        photo_paths=photos,
        output_path=tmp_path / "framed.jpg",
        frames_dir=FRAMES_DIR,
        sticker_overlay_path=sticker_png,
    )
    assert out.exists()
    im = cv2.imread(str(out))
    assert im is not None
    assert im.shape[:2] == (tpl.canvas_h, tpl.canvas_w)
