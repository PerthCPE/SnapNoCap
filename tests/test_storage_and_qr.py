"""Tests for LocalStorage, CloudUploader fallback, and QR code PNG generation."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from app.config import AppConfig
from app.models import SessionState
from app.storage.cloud import CloudUploader
from app.storage.local import LocalStorage
from app.storage.qr import generate_qr_png


def test_local_storage_saves_filtered_and_optional_raw(tmp_path: Path):
    cfg = AppConfig()
    cfg.storage.data_dir = str(tmp_path / "sessions")
    cfg.storage.web_image_max_px = 800
    cfg.storage.keep_raw_originals = True

    storage = LocalStorage(cfg)
    raw_in = tmp_path / "camera_raw_01.jpg"
    Image.new("RGB", (2400, 1600), (240, 180, 190)).save(raw_in, format="JPEG")

    filtered = storage.save_captured_photo("sess_1", 1, raw_in, "pastel_pop")
    assert filtered.exists()
    with Image.open(filtered) as im:
        assert max(im.size) == 800

    raw_saved = storage.raw_dir("sess_1") / "01.jpg"
    assert raw_saved.exists()

    # Metadata persistence
    st = SessionState(session_id="sess_1")
    storage.save_metadata(st)
    reloaded = storage.load_metadata("sess_1")
    assert reloaded is not None
    assert reloaded.session_id == "sess_1"


def test_local_storage_can_discard_raw_to_save_sd_space(tmp_path: Path):
    cfg = AppConfig()
    cfg.storage.data_dir = str(tmp_path / "sessions")
    cfg.storage.keep_raw_originals = False

    storage = LocalStorage(cfg)
    raw_in = tmp_path / "camera_raw_02.jpg"
    Image.new("RGB", (1200, 800), (180, 220, 240)).save(raw_in, format="JPEG")

    filtered = storage.save_captured_photo("sess_2", 1, raw_in, "original")
    assert filtered.exists()
    assert not raw_in.exists()
    assert not (storage.session_dir("sess_2") / "raw" / "01.jpg").exists()


def test_cloud_uploader_falls_back_to_local_when_disabled_or_unreachable(tmp_path: Path):
    cfg = AppConfig()
    cfg.cloud.provider = "none"
    uploader = CloudUploader(cfg)
    url, mode = uploader.publish_session("s1", tmp_path, "http://192.168.1.50:8000/s/s1")
    assert mode == "local"
    assert url == "http://192.168.1.50:8000/s/s1"

    # Simulate unreachable S3 endpoint with fallback_to_local=True
    cfg.cloud.provider = "s3"
    cfg.cloud.endpoint_url = "http://127.0.0.1:1"
    cfg.cloud.bucket_name = "test-bucket"
    cfg.cloud.access_key_id = "fake"
    cfg.cloud.secret_access_key = "fake"
    cfg.cloud.public_base_url = "https://pub.example.com"
    cfg.cloud.fallback_to_local = True

    uploader2 = CloudUploader(cfg)
    assert uploader2.is_enabled() is True
    url2, mode2 = uploader2.publish_session("s1", tmp_path, "http://192.168.1.50:8000/s/s1")
    assert mode2 == "local"
    assert url2 == "http://192.168.1.50:8000/s/s1"


def test_qr_png_generation(tmp_path: Path):
    out = tmp_path / "qr.png"
    generate_qr_png("http://192.168.1.50:8000/s/pb_test", out)
    assert out.exists()
    with Image.open(out) as im:
        assert im.format == "PNG"
        assert im.width >= 200
