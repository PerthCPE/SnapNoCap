"""Tests for operator camera lighting adjustments (brightness, exposure, contrast, saturation, warmth)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from app.camera.mock_camera import MockCamera
from app.config import AppConfig
from app.imaging.adjustments import apply_adjustments, is_neutral
from app.main import create_app
from app.models import ImageAdjustments


def test_adjustments_brighten_dark_image_and_preserve_neutral():
    dark = Image.new("RGB", (64, 64), (50, 50, 50))
    neutral = ImageAdjustments()
    assert is_neutral(neutral) is True
    assert np.array(apply_adjustments(dark, neutral)).mean() == 50.0

    bright_adj = ImageAdjustments(brightness=1.3, exposure=0.5, contrast=1.1, warmth=0.2)
    assert is_neutral(bright_adj) is False
    out = apply_adjustments(dark, bright_adj)
    arr = np.array(out, dtype=np.float32)
    assert arr.mean() > 95.0
    # Warmth shifts red channel above blue channel
    assert arr[:, :, 0].mean() > arr[:, :, 2].mean()


def test_adjustments_api_persists_across_requests(tmp_path: Path):
    cfg = AppConfig()
    cfg.storage.data_dir = str(tmp_path / "sessions")
    app = create_app(config=cfg, camera=MockCamera())

    with TestClient(app) as client:
        r = client.get("/api/settings/adjustments")
        assert r.status_code == 200
        assert r.json()["brightness"] == 1.0

        payload = {
            "brightness": 1.24,
            "exposure": 0.45,
            "contrast": 1.12,
            "saturation": 1.05,
            "warmth": 0.08,
            "mirror_live": False,
        }
        r2 = client.post("/api/settings/adjustments", json=payload)
        assert r2.status_code == 200
        assert r2.json() == payload

        # Reflected in /api/config and saved to disk
        cfg_out = client.get("/api/config").json()
        assert cfg_out["adjustments"]["brightness"] == 1.24
        assert (tmp_path / "camera_adjustments.json").exists()
