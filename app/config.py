"""Application configuration loader (config.yaml + .env overrides)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent


class ServerConfig(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8000
    public_base_url: str = ""


class ShootingConfig(BaseModel):
    total_shots: int = Field(default=10, ge=1, le=30)
    countdown_seconds: int = Field(default=10, ge=0, le=60)
    auto_reset_seconds: int = Field(default=120, ge=0)


class CameraConfig(BaseModel):
    mode: Literal["auto", "gphoto2", "opencv", "mock"] = "auto"
    # OpenCV camera index (-1 = auto-detect, preferring Sony ZV-E10 over built-in webcam)
    device_index: int = -1
    # Live View MJPEG streaming FPS target (keep 8-12 on Raspberry Pi 3 for smooth performance)
    live_view_fps: int = Field(default=10, ge=1, le=30)
    live_view_enabled: bool = True
    gphoto2_bin: str = "gphoto2"


class BtsGifConfig(BaseModel):
    enabled: bool = True
    capture_fps: float = Field(default=2.5, gt=0.1, le=15.0)
    speed_multiplier: float = Field(default=1.4, gt=0.2, le=5.0)
    width_px: int = Field(default=480, ge=160, le=1280)
    max_frames: int = Field(default=160, ge=10, le=500)


class StorageConfig(BaseModel):
    data_dir: str = "data/sessions"
    keep_raw_originals: bool = True
    web_image_max_px: int = Field(default=2048, ge=640, le=6000)
    jpeg_quality: int = Field(default=90, ge=60, le=100)


class CloudConfig(BaseModel):
    provider: Literal["none", "s3", "gdrive"] = "none"
    fallback_to_local: bool = True
    # S3 / Cloudflare R2 / Supabase S3 settings
    endpoint_url: str = ""
    bucket_name: str = ""
    access_key_id: str = ""
    secret_access_key: str = ""
    region: str = "auto"
    public_base_url: str = ""
    # Google Drive settings (supports both OAuth 2.0 and Service Account)
    gdrive_auth_mode: Literal["oauth", "service_account"] = "oauth"
    gdrive_credentials_file: str = "secrets/client_secret.json"
    gdrive_token_file: str = "secrets/gdrive_token.json"
    gdrive_parent_folder_id: str = ""
    gdrive_upload_individual_photos: bool = True
    gdrive_share_anyone: bool = True
    # Private Cloudflare Worker Gallery (keeps Google Drive 100% private + HMAC-signed per-session links)
    gallery_web_url: str = ""
    gallery_hmac_secret: str = ""


class AppConfig(BaseModel):
    server: ServerConfig = Field(default_factory=ServerConfig)
    shooting: ShootingConfig = Field(default_factory=ShootingConfig)
    camera: CameraConfig = Field(default_factory=CameraConfig)
    bts_gif: BtsGifConfig = Field(default_factory=BtsGifConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    cloud: CloudConfig = Field(default_factory=CloudConfig)

    @property
    def data_path(self) -> Path:
        p = Path(self.storage.data_dir)
        return p if p.is_absolute() else (BASE_DIR / p)


def load_config(config_path: Path | str | None = None) -> AppConfig:
    """Load configuration from YAML and apply environment variable overrides."""
    load_dotenv(BASE_DIR / ".env")
    path = Path(config_path) if config_path else (BASE_DIR / "config.yaml")

    raw: dict = {}
    if path.exists():
        with path.open("r", encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}

    cfg = AppConfig.model_validate(raw)

    # Environment overrides for Cloud & Camera
    if env_cam := os.getenv("PHOTOBOOTH_CAMERA_MODE"):
        if env_cam in ("auto", "gphoto2", "opencv", "mock"):
            cfg.camera.mode = env_cam  # type: ignore[assignment]
    if env_countdown := os.getenv("PHOTOBOOTH_COUNTDOWN_SECONDS"):
        cfg.shooting.countdown_seconds = int(env_countdown)
    if env_shots := os.getenv("PHOTOBOOTH_TOTAL_SHOTS"):
        cfg.shooting.total_shots = int(env_shots)

    if env_provider := os.getenv("CLOUD_PROVIDER"):
        if env_provider in ("none", "s3", "gdrive"):
            cfg.cloud.provider = env_provider  # type: ignore[assignment]
    cfg.cloud.endpoint_url = os.getenv("S3_ENDPOINT_URL", cfg.cloud.endpoint_url)
    cfg.cloud.bucket_name = os.getenv("S3_BUCKET_NAME", cfg.cloud.bucket_name)
    cfg.cloud.access_key_id = os.getenv("S3_ACCESS_KEY_ID", cfg.cloud.access_key_id)
    cfg.cloud.secret_access_key = os.getenv(
        "S3_SECRET_ACCESS_KEY", cfg.cloud.secret_access_key
    )
    cfg.cloud.region = os.getenv("S3_REGION", cfg.cloud.region)
    cfg.cloud.public_base_url = os.getenv(
        "S3_PUBLIC_BASE_URL", cfg.cloud.public_base_url
    )
    if env_gd_auth := os.getenv("GDRIVE_AUTH_MODE"):
        if env_gd_auth in ("oauth", "service_account"):
            cfg.cloud.gdrive_auth_mode = env_gd_auth  # type: ignore[assignment]
    cfg.cloud.gdrive_credentials_file = os.getenv(
        "GDRIVE_CREDENTIALS_FILE", cfg.cloud.gdrive_credentials_file
    )
    cfg.cloud.gdrive_token_file = os.getenv(
        "GDRIVE_TOKEN_FILE", cfg.cloud.gdrive_token_file
    )
    cfg.cloud.gdrive_parent_folder_id = os.getenv(
        "GDRIVE_PARENT_FOLDER_ID", cfg.cloud.gdrive_parent_folder_id
    )
    cfg.cloud.gallery_web_url = os.getenv("GALLERY_WEB_URL", cfg.cloud.gallery_web_url)
    cfg.cloud.gallery_hmac_secret = os.getenv(
        "GALLERY_HMAC_SECRET", cfg.cloud.gallery_hmac_secret
    )
    if env_pub := os.getenv("PHOTOBOOTH_PUBLIC_BASE_URL"):
        cfg.server.public_base_url = env_pub

    return cfg
