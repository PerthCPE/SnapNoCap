"""Pluggable Cloud Uploader (Google Drive / S3 / Cloudflare R2) with Local LAN Fallback."""

from __future__ import annotations

import logging
import mimetypes
from pathlib import Path

from app.config import AppConfig
from app.storage.gdrive import is_gdrive_configured, upload_session_to_gdrive

logger = logging.getLogger(__name__)


def _build_static_gallery_html(
    session_id: str,
    photo_filenames: list[str],
    has_gif: bool,
    speed_multiplier: float,
) -> str:
    """Generate a self-contained static HTML download gallery for S3/R2 public hosting."""
    photo_cards = "\n".join(
        f"""
        <div class="card">
          <img src="photos/{fn}" alt="Photo {idx}" loading="lazy" />
          <a class="btn small" href="photos/{fn}" download="photobooth_{session_id}_{fn}">ดาวน์โหลดรูป #{idx}</a>
        </div>"""
        for idx, fn in enumerate(photo_filenames, start=1)
    )
    gif_section = ""
    if has_gif:
        gif_section = f"""
      <section class="panel">
        <h2>🎬 BTS GIF ช่วงกำลังถ่าย ({speed_multiplier:.1f}x)</h2>
        <img class="hero" src="bts_1.4x.gif" alt="BTS GIF" />
        <a class="btn secondary" href="bts_1.4x.gif" download="photobooth_{session_id}_bts.gif">ดาวน์โหลด GIF ({speed_multiplier:.1f}x)</a>
      </section>"""

    return f"""<!DOCTYPE html>
<html lang="th">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Photo Booth Gallery • {session_id}</title>
  <style>
    body {{ margin:0; font-family: system-ui, -apple-system, sans-serif; background:#FFF5F8; color:#3D2C4E; padding:18px; }}
    .wrap {{ max-width:680px; margin:0 auto; }}
    header {{ text-align:center; margin-bottom:20px; }}
    h1 {{ margin:0; color:#E85D88; font-size:1.8rem; }}
    .panel {{ background:#fff; border-radius:24px; padding:18px; margin-bottom:18px; box-shadow:0 8px 24px rgba(232,93,136,0.12); text-align:center; }}
    .hero {{ max-width:100%; max-height:65vh; border-radius:16px; display:block; margin:12px auto; }}
    .btn {{ display:inline-block; background:#FF7AA2; color:#fff; text-decoration:none; font-weight:700; padding:14px 24px; border-radius:999px; margin-top:8px; }}
    .btn.secondary {{ background:#4CC9B0; }}
    .btn.small {{ padding:10px 14px; font-size:0.9rem; width:100%; box-sizing:border-box; }}
    .grid {{ display:grid; grid-template-columns:repeat(2,1fr); gap:12px; margin-top:12px; }}
    .card {{ background:#FFF9FB; border-radius:16px; padding:10px; }}
    .card img {{ width:100%; border-radius:12px; display:block; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <h1>✨ Pastel Pop Photo Booth</h1>
      <p>กดปุ่มด้านล่าง หรือแตะค้างที่รูปเพื่อบันทึกลงมือถือได้เลย!</p>
    </header>
    <section class="panel">
      <h2>🖼️ รูปกรอบดิจิตัลของคุณ</h2>
      <img class="hero" src="framed.jpg" alt="Framed Photo" />
      <a class="btn" href="framed.jpg" download="photobooth_{session_id}_framed.jpg">ดาวน์โหลดรูปกรอบดิจิตัล</a>
    </section>
    {gif_section}
    <section class="panel">
      <h2>📸 รูปเดี่ยวทั้งหมด ({len(photo_filenames)} รูป)</h2>
      <div class="grid">{photo_cards}</div>
    </section>
  </div>
</body>
</html>"""


class CloudUploader:
    """Uploads session deliverables to S3-compatible storage (R2/S3/Supabase) with local fallback."""

    def __init__(self, config: AppConfig):
        self._config = config

    def is_enabled(self) -> bool:
        c = self._config.cloud
        if c.provider == "gdrive":
            return is_gdrive_configured(c)
        return (
            c.provider == "s3"
            and bool(c.bucket_name)
            and bool(c.access_key_id)
            and bool(c.secret_access_key)
            and bool(c.public_base_url)
        )

    def publish_session(
        self,
        session_id: str,
        session_dir: Path,
        local_gallery_url: str,
    ) -> tuple[str, str]:
        """Upload session assets to Cloud (Google Drive or S3) if enabled; fall back to local LAN URL on failure.

        Returns (download_url, delivery_mode) where delivery_mode is 'cloud' or 'local'.
        """
        if not self.is_enabled():
            return local_gallery_url, "local"

        if self._config.cloud.provider == "gdrive":
            try:
                folder_url = upload_session_to_gdrive(
                    cloud_cfg=self._config.cloud,
                    session_id=session_id,
                    session_dir=session_dir,
                )
                return folder_url, "cloud"
            except Exception as exc:
                logger.warning("Google Drive upload failed for %s (%s)", session_id, exc)
                if self._config.cloud.fallback_to_local:
                    logger.info("Falling back to Local Pi LAN URL: %s", local_gallery_url)
                    return local_gallery_url, "local"
                raise

        try:
            import boto3  # lazy import so offline Pi boots faster

            c = self._config.cloud
            client = boto3.client(
                "s3",
                endpoint_url=c.endpoint_url or None,
                aws_access_key_id=c.access_key_id,
                aws_secret_access_key=c.secret_access_key,
                region_name=c.region or "auto",
            )

            prefix = f"sessions/{session_id}"
            uploads: list[tuple[Path, str]] = []

            framed = session_dir / "framed.jpg"
            if framed.exists():
                uploads.append((framed, f"{prefix}/framed.jpg"))

            gif = session_dir / "bts_1.4x.gif"
            if gif.exists():
                uploads.append((gif, f"{prefix}/bts_1.4x.gif"))

            photos_dir = session_dir / "photos"
            photo_names: list[str] = []
            if photos_dir.exists():
                for p in sorted(photos_dir.glob("*.jpg")):
                    photo_names.append(p.name)
                    uploads.append((p, f"{prefix}/photos/{p.name}"))

            for local_file, key in uploads:
                ctype, _ = mimetypes.guess_type(local_file.name)
                client.upload_file(
                    str(local_file),
                    c.bucket_name,
                    key,
                    ExtraArgs={"ContentType": ctype or "application/octet-stream"},
                )

            gallery_html = _build_static_gallery_html(
                session_id=session_id,
                photo_filenames=photo_names,
                has_gif=gif.exists(),
                speed_multiplier=self._config.bts_gif.speed_multiplier,
            )
            client.put_object(
                Bucket=c.bucket_name,
                Key=f"{prefix}/index.html",
                Body=gallery_html.encode("utf-8"),
                ContentType="text/html; charset=utf-8",
            )

            base = c.public_base_url.rstrip("/")
            public_url = f"{base}/{prefix}/index.html"
            logger.info("Uploaded session %s to Cloud -> %s", session_id, public_url)
            return public_url, "cloud"
        except Exception as exc:
            logger.warning("Cloud upload failed for %s (%s)", session_id, exc)
            if self._config.cloud.fallback_to_local:
                logger.info("Falling back to Local Pi LAN URL: %s", local_gallery_url)
                return local_gallery_url, "local"
            raise
