"""Local Raspberry Pi session storage manager."""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path

from PIL import Image, ImageOps

from app.config import AppConfig
from app.imaging.adjustments import apply_adjustments
from app.imaging.filters import apply_filter
from app.models import ImageAdjustments, SessionState


class LocalStorage:
    """Persists photos, framed collages, 1.4x BTS GIFs, and metadata on the Pi."""

    def __init__(self, config: AppConfig):
        self._config = config
        self.root = config.data_path
        self.root.mkdir(parents=True, exist_ok=True)

    def session_dir(self, session_id: str) -> Path:
        d = self.root / session_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def photos_dir(self, session_id: str) -> Path:
        d = self.session_dir(session_id) / "photos"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def raw_dir(self, session_id: str) -> Path:
        d = self.session_dir(session_id) / "raw"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def bts_dir(self, session_id: str) -> Path:
        d = self.session_dir(session_id) / "bts_frames"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save_captured_bgr(
        self,
        session_id: str,
        shot_index: int,
        frame_bgr,
        filter_id: str,
        adjustments: ImageAdjustments | None = None,
    ) -> Path:
        """Zero-Disk-Bounce fast path: filter & save an in-memory BGR frame directly with C++ OpenCV."""
        import cv2
        from app.imaging.fast_cv import apply_fast_bgr

        filename = f"{shot_index:02d}.jpg"
        filtered_path = self.photos_dir(session_id) / filename

        if self._config.storage.keep_raw_originals:
            raw_dest = self.raw_dir(session_id) / filename
            cv2.imwrite(str(raw_dest), frame_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 95])

        img = frame_bgr
        h, w = img.shape[:2]
        max_px = self._config.storage.web_image_max_px
        if max(w, h) > max_px:
            scale = max_px / max(w, h)
            img = cv2.resize(img, (max(1, int(round(w * scale))), max(1, int(round(h * scale)))), interpolation=cv2.INTER_AREA)

        out_bgr = apply_fast_bgr(img, adjustments, filter_id, mirror=False)
        cv2.imwrite(str(filtered_path), out_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), self._config.storage.jpeg_quality])
        return filtered_path

    def save_captured_photo(
        self,
        session_id: str,
        shot_index: int,
        captured_temp_path: Path,
        filter_id: str,
        adjustments: ImageAdjustments | None = None,
    ) -> Path:
        """Process a captured shot: optionally keep 24MP raw, apply lighting calibration, then locked filter."""
        filename = f"{shot_index:02d}.jpg"
        filtered_path = self.photos_dir(session_id) / filename

        # Ultra-fast C++ OpenCV path (~3.2x faster than Pillow ImageEnhance on Raspberry Pi 3)
        saved_fast = False
        try:
            import cv2
            from app.imaging.fast_cv import apply_fast_bgr

            bgr = cv2.imread(str(captured_temp_path), cv2.IMREAD_COLOR)
            if bgr is not None and bgr.size > 0:
                h, w = bgr.shape[:2]
                max_px = self._config.storage.web_image_max_px
                if max(w, h) > max_px:
                    scale = max_px / max(w, h)
                    bgr = cv2.resize(
                        bgr,
                        (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
                        interpolation=cv2.INTER_AREA,
                    )
                out_bgr = apply_fast_bgr(bgr, adjustments, filter_id, mirror=False)
                if cv2.imwrite(
                    str(filtered_path),
                    out_bgr,
                    [int(cv2.IMWRITE_JPEG_QUALITY), self._config.storage.jpeg_quality],
                ):
                    saved_fast = True
        except Exception:
            saved_fast = False

        if not saved_fast:
            with Image.open(captured_temp_path) as raw_img:
                img = ImageOps.exif_transpose(raw_img).convert("RGB")
                max_px = self._config.storage.web_image_max_px
                if max(img.width, img.height) > max_px:
                    img.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
                calibrated = apply_adjustments(img, adjustments)
                filtered = apply_filter(calibrated, filter_id)
                filtered.save(
                    filtered_path,
                    format="JPEG",
                    quality=self._config.storage.jpeg_quality,
                )

        if self._config.storage.keep_raw_originals:
            raw_dest = self.raw_dir(session_id) / filename
            if captured_temp_path.resolve() != raw_dest.resolve():
                shutil.move(str(captured_temp_path), str(raw_dest))
        else:
            if captured_temp_path.exists():
                captured_temp_path.unlink(missing_ok=True)

        return filtered_path

    def save_bts_frame(
        self,
        session_id: str,
        jpeg_bytes: bytes,
        frame_num: int,
        width_px: int,
    ) -> Path:
        """Save a lightweight resized Live View frame for the 1.4x BTS GIF."""
        dest = self.bts_dir(session_id) / f"bts_{frame_num:04d}.jpg"
        with Image.open(io.BytesIO(jpeg_bytes)) as img:
            rgb = img.convert("RGB")
            if rgb.width > width_px:
                new_h = max(1, int(round(rgb.height * (width_px / rgb.width))))
                rgb = rgb.resize((width_px, new_h), Image.Resampling.BILINEAR)
            rgb.save(dest, format="JPEG", quality=75)
        return dest

    def framed_path(self, session_id: str) -> Path:
        return self.session_dir(session_id) / "framed.jpg"

    def bts_gif_path(self, session_id: str) -> Path:
        return self.session_dir(session_id) / "bts_1.4x.gif"

    def qr_path(self, session_id: str) -> Path:
        return self.session_dir(session_id) / "qr.png"

    def save_metadata(self, state: SessionState) -> Path:
        meta_path = self.session_dir(state.session_id) / "meta.json"
        meta_path.write_text(state.model_dump_json(indent=2), encoding="utf-8")
        return meta_path

    def load_metadata(self, session_id: str) -> SessionState | None:
        meta_path = self.root / session_id / "meta.json"
        if not meta_path.exists():
            return None
        return SessionState.model_validate_json(meta_path.read_text(encoding="utf-8"))

    def list_session_photos(self, session_id: str) -> list[Path]:
        pdir = self.root / session_id / "photos"
        if not pdir.exists():
            return []
        return sorted(pdir.glob("*.jpg"))

    def cleanup_bts_frames(self, session_id: str) -> None:
        """Remove temporary BTS JPEG frames after the final GIF has been encoded."""
        bdir = self.root / session_id / "bts_frames"
        if bdir.exists():
            shutil.rmtree(bdir, ignore_errors=True)
