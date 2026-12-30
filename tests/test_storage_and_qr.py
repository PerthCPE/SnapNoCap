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


def test_gdrive_uploader_creates_folder_uploads_files_and_shares(tmp_path: Path):
    from app.config import CloudConfig
    from app.storage.gdrive import upload_session_to_gdrive

    sess_dir = tmp_path / "pb_gd_01"
    photos_dir = sess_dir / "photos"
    photos_dir.mkdir(parents=True)
    Image.new("RGB", (200, 300), (240, 180, 200)).save(sess_dir / "framed.jpg", format="JPEG")
    (sess_dir / "bts_1.4x.gif").write_bytes(b"GIF89a")
    for i in range(1, 4):
        Image.new("RGB", (100, 100), (180, 210, 240)).save(photos_dir / f"{i:02d}.jpg", format="JPEG")

    created_items: list[dict] = []
    permissions_created: list[dict] = []

    class _FakeExec:
        def __init__(self, payload: dict):
            self._payload = payload

        def execute(self):
            return self._payload

    class _FakeFiles:
        def create(self, body=None, media_body=None, fields="", supportsAllDrives=False):
            idx = len(created_items) + 1
            fid = f"gd_id_{idx}"
            created_items.append({"id": fid, "body": body, "has_media": media_body is not None})
            return _FakeExec({"id": fid, "webViewLink": f"https://drive.google.com/drive/folders/{fid}"})

    class _FakePerms:
        def create(self, fileId="", body=None, supportsAllDrives=False):
            permissions_created.append({"fileId": fileId, "body": body})
            return _FakeExec({"id": "perm_1"})

    class _FakeDriveService:
        def files(self):
            return _FakeFiles()

        def permissions(self):
            return _FakePerms()

    cloud_cfg = CloudConfig(
        provider="gdrive",
        gdrive_parent_folder_id="parent_123",
        gdrive_upload_individual_photos=True,
        gdrive_share_anyone=True,
    )
    url = upload_session_to_gdrive(
        cloud_cfg=cloud_cfg,
        session_id="pb_gd_01",
        session_dir=sess_dir,
        service=_FakeDriveService(),
    )
    assert url == "https://drive.google.com/drive/folders/gd_id_1"
    names = [item["body"]["name"] for item in created_items]
    assert "SnapNoCap_pb_gd_01" in names
    assert "framed.jpg" in names
    assert "bts_1.4x.gif" in names
    assert "photos" in names
    assert "01.jpg" in names and "03.jpg" in names
    assert permissions_created == [{"fileId": "gd_id_1", "body": {"type": "anyone", "role": "reader"}}]


def test_gdrive_cloud_uploader_falls_back_to_local_when_token_missing(tmp_path: Path):
    cfg = AppConfig()
    cfg.cloud.provider = "gdrive"
    cfg.cloud.gdrive_auth_mode = "oauth"
    cfg.cloud.gdrive_token_file = str(tmp_path / "missing_token.json")
    cfg.cloud.fallback_to_local = True

    uploader = CloudUploader(cfg)
    assert uploader.is_enabled() is False
    url, mode = uploader.publish_session("s_gd", tmp_path, "http://192.168.1.50:8000/s/s_gd")
    assert mode == "local"
    assert url == "http://192.168.1.50:8000/s/s_gd"


def test_gdrive_private_gallery_mode_signs_hmac_and_skips_public_share(tmp_path: Path):
    from app.config import CloudConfig
    from app.storage.gdrive import sign_folder_id, upload_session_to_gdrive

    sess_dir = tmp_path / "pb_priv"
    sess_dir.mkdir(parents=True)
    Image.new("RGB", (200, 300), (240, 180, 200)).save(sess_dir / "framed.jpg", format="JPEG")

    permissions_called = []

    class _FakeExec:
        def __init__(self, payload: dict):
            self._payload = payload

        def execute(self):
            return self._payload

    class _FakeFiles:
        def create(self, body=None, media_body=None, fields="", supportsAllDrives=False):
            return _FakeExec({"id": "folder_priv_99", "webViewLink": "https://drive.google.com/drive/folders/folder_priv_99"})

    class _FakePerms:
        def create(self, **kwargs):
            permissions_called.append(kwargs)
            return _FakeExec({"id": "perm_x"})

    class _FakeDrive:
        def files(self):
            return _FakeFiles()

        def permissions(self):
            return _FakePerms()

    secret = "super_secret_hmac_key_12345"
    cloud_cfg = CloudConfig(
        provider="gdrive",
        gdrive_upload_individual_photos=False,
        gdrive_share_anyone=True,
        gallery_web_url="https://snapnocap-gallery.example.workers.dev/",
        gallery_hmac_secret=secret,
    )
    url = upload_session_to_gdrive(
        cloud_cfg=cloud_cfg,
        session_id="pb_priv",
        session_dir=sess_dir,
        service=_FakeDrive(),
    )
    expected_sig = sign_folder_id("folder_priv_99", secret)
    assert len(expected_sig) == 24
    assert url == f"https://snapnocap-gallery.example.workers.dev/s/folder_priv_99/{expected_sig}"
    # Must NOT publicly share the Drive folder when private gallery mode is active!
    assert permissions_called == []
