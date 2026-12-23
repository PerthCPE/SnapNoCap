"""End-to-end FastAPI integration tests covering the full 10-shot + 1.4x BTS GIF + QR flow."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.camera.mock_camera import MockCamera
from app.config import AppConfig
from app.main import create_app


def test_full_photobooth_e2e_flow(tmp_path: Path):
    cfg = AppConfig()
    cfg.storage.data_dir = str(tmp_path / "sessions")
    cfg.shooting.total_shots = 10
    cfg.shooting.countdown_seconds = 10
    cfg.bts_gif.capture_fps = 5.0
    cfg.bts_gif.speed_multiplier = 1.4
    cfg.cloud.provider = "none"

    app = create_app(config=cfg, camera=MockCamera())

    with TestClient(app) as client:
        # 1. Kiosk UI loads
        r = client.get("/")
        assert r.status_code == 200
        assert "SnapNoCap" in r.text

        # 2. Config exposes 6 filters, 4 frames, 10 shots, 10s countdown, 1.4x speed
        cfg_res = client.get("/api/config").json()
        assert cfg_res["total_shots"] == 10
        assert cfg_res["countdown_seconds"] == 10
        assert cfg_res["bts_speed_multiplier"] == 1.4
        assert len(cfg_res["filters"]) == 6
        assert len(cfg_res["frames"]) >= 4

        # 3. Choose filter before shooting
        r = client.post("/api/session/filter", json={"filter_id": "warm_peach"})
        assert r.status_code == 200
        assert r.json()["filter_id"] == "warm_peach"
        assert r.json()["filter_locked"] is False

        # 4. Start shooting -> locks filter and starts BTS recorder
        r = client.post("/api/session/start")
        assert r.status_code == 200
        st = r.json()
        session_id = st["session_id"]
        assert st["phase"] == "SHOOTING"
        assert st["filter_locked"] is True

        # 5. Attempting to change filter AFTER Start MUST fail with 409 Conflict
        r = client.post("/api/session/filter", json={"filter_id": "bw_mono"})
        assert r.status_code == 409

        # Attempting to select frame during SHOOTING must also fail with 409
        r = client.post("/api/session/frame", json={"frame_id": "01_christmas_2x6"})
        assert r.status_code == 409

        # Let BTS recorder grab a few live-view frames
        time.sleep(0.55)

        # 6. Capture all 10 shots
        for shot_num in range(1, 11):
            r = client.post("/api/session/capture")
            assert r.status_code == 200
            st = r.json()
            assert len(st["photos"]) == shot_num

        assert st["phase"] == "SELECTING"
        assert st["filter_locked"] is True

        # 7. Select digital frame AFTER shooting completes
        r = client.post("/api/session/frame", json={"frame_id": "01_christmas_2x6"})
        assert r.status_code == 200
        assert r.json()["frame_id"] == "01_christmas_2x6"

        # 8. Confirm frame with 4 favorite photos -> enters GIF_PREVIEW first (1.4x BTS GIF)
        r = client.post(
            "/api/session/confirm",
            json={"frame_id": "01_christmas_2x6", "selected_indices": [1, 4, 7, 10]},
        )
        assert r.status_code == 200
        st = r.json()
        assert st["phase"] == "GIF_PREVIEW"
        assert st["frame_locked"] is True
        assert st["bts_gif_url"] == f"/media/{session_id}/bts_1.4x.gif"
        assert st["bts_gif_duration_ms"] > 0
        assert st["framed_url"] == f"/media/{session_id}/framed.jpg"
        assert st["qr_url"] == f"/media/{session_id}/qr.png"
        assert st["delivery_mode"] == "local"

        # 9. Finish GIF showcase -> transitions to DONE (QR Code screen)
        r = client.post("/api/session/finish-gif")
        assert r.status_code == 200
        assert r.json()["phase"] == "DONE"

        # 10. Verify all media deliverables are downloadable
        for url in [
            st["framed_url"],
            st["bts_gif_url"],
            st["qr_url"],
            f"/media/{session_id}/photos/01.jpg",
            f"/media/{session_id}/photos/10.jpg",
        ]:
            m = client.get(url)
            assert m.status_code == 200
            assert len(m.content) > 500

        # 11. Verify Mobile Download Gallery page (/s/<session_id>)
        gal = client.get(f"/s/{session_id}")
        assert gal.status_code == 200
        assert "framed.jpg" in gal.text
        assert "bts_1.4x.gif" in gal.text
        assert "10.jpg" in gal.text
