"""Google Drive uploader for SnapNoCap Photo Booth (OAuth 2.0 + Service Account)."""

from __future__ import annotations

import hashlib
import hmac
import logging
import mimetypes
from pathlib import Path
from typing import Any

from app.config import BASE_DIR, CloudConfig

logger = logging.getLogger(__name__)

# Minimal scope: only files/folders created by this app (no access to user's private Drive files)
GDRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def sign_folder_id(folder_id: str, secret: str) -> str:
    """Compute a 24-hex-char HMAC-SHA256 signature matching Cloudflare Worker's computeHmacSig()."""
    return hmac.new(secret.encode("utf-8"), folder_id.encode("utf-8"), hashlib.sha256).hexdigest()[:24]


def resolve_secret_path(path_str: str, base_dir: Path | None = None) -> Path:
    p = Path(path_str)
    if p.is_absolute():
        return p
    return (base_dir or BASE_DIR) / p


def is_gdrive_configured(cloud_cfg: CloudConfig, base_dir: Path | None = None) -> bool:
    """Return True if Google Drive provider is selected and required credential/token file exists."""
    if cloud_cfg.provider != "gdrive":
        return False
    if cloud_cfg.gdrive_auth_mode == "service_account":
        return resolve_secret_path(cloud_cfg.gdrive_credentials_file, base_dir).exists()
    # OAuth 2.0 mode: needs either an existing token.json or client_secret.json (token required for unattended kiosk)
    return resolve_secret_path(cloud_cfg.gdrive_token_file, base_dir).exists()


def build_drive_service(cloud_cfg: CloudConfig, base_dir: Path | None = None) -> Any:
    """Build an authenticated Google Drive API v3 service client."""
    from googleapiclient.discovery import build

    if cloud_cfg.gdrive_auth_mode == "service_account":
        from google.oauth2 import service_account

        cred_path = resolve_secret_path(cloud_cfg.gdrive_credentials_file, base_dir)
        if not cred_path.exists():
            raise FileNotFoundError(f"Service account file not found: {cred_path}")
        creds = service_account.Credentials.from_service_account_file(
            str(cred_path), scopes=GDRIVE_SCOPES
        )
        return build("drive", "v3", credentials=creds, cache_discovery=False)

    # OAuth 2.0 mode
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    token_path = resolve_secret_path(cloud_cfg.gdrive_token_file, base_dir)
    if not token_path.exists():
        raise FileNotFoundError(
            f"Google Drive OAuth token not found at {token_path}. "
            "Run `python scripts/auth_gdrive.py` once to sign in."
        )
    creds = Credentials.from_authorized_user_file(str(token_path), GDRIVE_SCOPES)
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            token_path.parent.mkdir(parents=True, exist_ok=True)
            token_path.write_text(creds.to_json(), encoding="utf-8")
        else:
            raise RuntimeError(
                "Google Drive OAuth token is invalid/expired without refresh token. "
                "Re-run `python scripts/auth_gdrive.py`."
            )
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _create_folder(service: Any, name: str, parent_id: str = "") -> tuple[str, str]:
    body: dict[str, Any] = {
        "name": name,
        "mimeType": "application/vnd.google-apps.folder",
    }
    if parent_id:
        body["parents"] = [parent_id]
    created = (
        service.files()
        .create(
            body=body,
            fields="id, webViewLink",
            supportsAllDrives=True,
        )
        .execute()
    )
    folder_id = str(created["id"])
    web_link = str(created.get("webViewLink") or f"https://drive.google.com/drive/folders/{folder_id}")
    return folder_id, web_link


def _upload_file(service: Any, local_path: Path, parent_folder_id: str) -> str:
    from googleapiclient.http import MediaFileUpload

    ctype, _ = mimetypes.guess_type(local_path.name)
    media = MediaFileUpload(str(local_path), mimetype=ctype or "application/octet-stream", resumable=True)
    body = {"name": local_path.name, "parents": [parent_folder_id]}
    created = (
        service.files()
        .create(
            body=body,
            media_body=media,
            fields="id",
            supportsAllDrives=True,
        )
        .execute()
    )
    return str(created["id"])


def upload_session_to_gdrive(
    cloud_cfg: CloudConfig,
    session_id: str,
    session_dir: Path,
    base_dir: Path | None = None,
    service: Any | None = None,
) -> str:
    """Create a session folder in Google Drive, upload deliverables, share publicly, and return folder URL."""
    drv = service if service is not None else build_drive_service(cloud_cfg, base_dir=base_dir)

    folder_name = f"SnapNoCap_{session_id}"
    folder_id, folder_url = _create_folder(drv, folder_name, parent_id=cloud_cfg.gdrive_parent_folder_id.strip())

    # 1. Framed 300 DPI photo
    framed = session_dir / "framed.jpg"
    if framed.exists():
        _upload_file(drv, framed, folder_id)

    # 2. 1.4x BTS GIF
    gif = session_dir / "bts_1.4x.gif"
    if gif.exists():
        _upload_file(drv, gif, folder_id)

    # 3. Optional individual 10 shots inside photos/ subfolder
    if cloud_cfg.gdrive_upload_individual_photos:
        photos_dir = session_dir / "photos"
        if photos_dir.exists():
            jpgs = sorted(photos_dir.glob("*.jpg"))
            if jpgs:
                photos_folder_id, _ = _create_folder(drv, "photos", parent_id=folder_id)
                for jpg in jpgs:
                    _upload_file(drv, jpg, photos_folder_id)

    # 4. Private Cloudflare Worker Gallery mode (zero public Drive sharing + HMAC-signed session link)
    gallery_url = cloud_cfg.gallery_web_url.strip().rstrip("/")
    hmac_secret = cloud_cfg.gallery_hmac_secret.strip()
    if gallery_url and hmac_secret:
        sig = sign_folder_id(folder_id, hmac_secret)
        private_gallery_url = f"{gallery_url}/s/{folder_id}/{sig}"
        logger.info("Uploaded private session %s to Google Drive -> Gallery %s", session_id, private_gallery_url)
        return private_gallery_url

    # 5. Direct Google Drive folder link fallback (shares session folder publicly if enabled)
    if cloud_cfg.gdrive_share_anyone:
        drv.permissions().create(
            fileId=folder_id,
            body={"type": "anyone", "role": "reader"},
            supportsAllDrives=True,
        ).execute()

    logger.info("Uploaded session %s to Google Drive -> %s", session_id, folder_url)
    return folder_url
