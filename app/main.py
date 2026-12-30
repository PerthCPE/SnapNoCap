"""FastAPI backend for the Raspberry Pi 3 + Sony ZV-E10 Photo Booth."""

from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.camera import BaseCamera, OpenCVCamera, create_camera, probe_opencv_cameras
from app.camera.base import CameraError
from app.config import AppConfig, load_config
from app.imaging.adjustments import (
    apply_adjustments_to_jpeg,
    load_saved_adjustments,
    save_adjustments,
)
from app.imaging.filters import FILTERS, list_filters
from app.imaging.frames import FRAMES_DIR, compose_framed_image, load_frame_templates
from app.imaging.gif_maker import create_bts_gif
from app.models import (
    CapturedPhoto,
    ConfirmFrameRequest,
    ImageAdjustments,
    SessionPhase,
    SessionState,
    SetFilterRequest,
    SetFrameRequest,
)
from app.state import InvalidStateError, SessionLockError, SessionManager
from app.storage.cloud import CloudUploader
from app.storage.local import LocalStorage
from app.storage.qr import build_local_gallery_url, generate_qr_png

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("photobooth")

WEB_DIR = Path(__file__).resolve().parent / "web"
TEMPLATES_DIR = WEB_DIR / "templates"
STATIC_DIR = WEB_DIR / "static"


class BtsRecorder:
    """Background thread that samples Live View frames during SHOOTING for the 1.4x BTS GIF."""

    def __init__(self, camera: BaseCamera, storage: LocalStorage, config: AppConfig):
        self._camera = camera
        self._storage = storage
        self._config = config
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._entries: list[tuple[Path, float]] = []
        self._session_id: str | None = None

    def start(self, session_id: str) -> None:
        self.stop()
        if not self._config.bts_gif.enabled:
            return
        with self._lock:
            self._session_id = session_id
            self._entries = []
            self._stop_event.clear()

        self._thread = threading.Thread(
            target=self._run,
            args=(session_id,),
            daemon=True,
            name=f"bts-recorder-{session_id}",
        )
        self._thread.start()

    def _run(self, session_id: str) -> None:
        interval = 1.0 / max(0.2, self._config.bts_gif.capture_fps)
        width_px = self._config.bts_gif.width_px
        max_raw_frames = self._config.bts_gif.max_frames * 2
        frame_num = 0
        cv2 = None
        try:
            import cv2 as _cv2
            cv2 = _cv2
        except ImportError:
            pass

        while not self._stop_event.is_set() and frame_num < max_raw_frames:
            t0 = time.monotonic()
            try:
                # Fast zero-PIL path when using OpenCV camera (eliminates JPEG decode+re-encode during shooting)
                if cv2 is not None and hasattr(self._camera, "get_preview_bgr"):
                    bgr = self._camera.get_preview_bgr(max_width=width_px)
                    if bgr is not None:
                        frame_num += 1
                        dest = self._storage.bts_dir(session_id) / f"bts_{frame_num:04d}.jpg"
                        cv2.imwrite(str(dest), bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 72])
                        with self._lock:
                            self._entries.append((dest, t0))
                else:
                    jpeg = self._camera.get_preview_frame()
                    if jpeg:
                        frame_num += 1
                        saved = self._storage.save_bts_frame(session_id, jpeg, frame_num, width_px)
                        with self._lock:
                            self._entries.append((saved, t0))
            except Exception as exc:
                logger.debug("BTS frame capture skipped: %s", exc)

            elapsed = time.monotonic() - t0
            wait_s = max(0.05, interval - elapsed)
            self._stop_event.wait(wait_s)

    def stop(self) -> list[tuple[Path, float]]:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        with self._lock:
            return list(self._entries)

    def count(self) -> int:
        with self._lock:
            return len(self._entries)


class PhotoBoothRuntime:
    """Holds all runtime services (config, camera, storage, state machine, background GIF pool)."""

    def __init__(self, config: AppConfig, camera: BaseCamera | None = None):
        self.config = config
        self.frames = load_frame_templates(FRAMES_DIR)
        if not self.frames:
            # Auto-generate default Pastel Pop frames if missing
            from scripts.generate_default_frames import build_frames

            build_frames()
            self.frames = load_frame_templates(FRAMES_DIR)

        self.camera = camera or create_camera(config.camera)
        self.storage = LocalStorage(config)
        self.adjustments_path = self.storage.root.parent / "camera_adjustments.json"
        self.adjustments = load_saved_adjustments(self.adjustments_path)
        self.cloud = CloudUploader(config)
        self.sessions = SessionManager(
            config=config,
            valid_filter_ids=set(FILTERS.keys()),
            valid_frame_ids=set(self.frames.keys()),
        )
        self.bts_recorder = BtsRecorder(self.camera, self.storage, config)
        self._executor = concurrent.futures.ThreadPoolExecutor(max_workers=2)
        self._gif_futures: dict[str, concurrent.futures.Future[tuple[Path, int]]] = {}
        self._capture_lock = threading.Lock()

    def start_background_gif_build(
        self,
        session_id: str,
        filter_id: str,
        entries: list[tuple[Path, float]],
    ) -> None:
        if not self.config.bts_gif.enabled:
            return
        fallback_photos = self.storage.list_session_photos(session_id)
        out_path = self.storage.bts_gif_path(session_id)

        def _build() -> tuple[Path, int]:
            path, dur_ms = create_bts_gif(
                frame_entries=entries,
                output_path=out_path,
                filter_id=filter_id,
                width_px=self.config.bts_gif.width_px,
                speed_multiplier=self.config.bts_gif.speed_multiplier,
                max_frames=self.config.bts_gif.max_frames,
                fallback_photos=fallback_photos,
                adjustments=self.adjustments,
            )
            self.storage.cleanup_bts_frames(session_id)
            if self.sessions.current.session_id == session_id:
                self.sessions.set_bts_gif_ready(f"/media/{session_id}/bts_1.4x.gif", dur_ms)
            return path, dur_ms

        self._gif_futures[session_id] = self._executor.submit(_build)

    def await_bts_gif(self, session_id: str, filter_id: str) -> tuple[str | None, int]:
        if not self.config.bts_gif.enabled:
            return None, 0
        fut = self._gif_futures.pop(session_id, None)
        if fut is not None:
            try:
                _, dur_ms = fut.result(timeout=45)
                return f"/media/{session_id}/bts_1.4x.gif", dur_ms
            except Exception as exc:
                logger.warning("Background BTS GIF failed: %s", exc)

        # Fallback synchronous build if future wasn't started
        gif_path = self.storage.bts_gif_path(session_id)
        if gif_path.exists():
            state = self.sessions.current
            return f"/media/{session_id}/bts_1.4x.gif", state.bts_gif_duration_ms or 4000

        photos = self.storage.list_session_photos(session_id)
        if photos:
            _, dur_ms = create_bts_gif(
                frame_entries=[],
                output_path=gif_path,
                filter_id=filter_id,
                width_px=self.config.bts_gif.width_px,
                speed_multiplier=self.config.bts_gif.speed_multiplier,
                max_frames=self.config.bts_gif.max_frames,
                fallback_photos=photos,
            )
            return f"/media/{session_id}/bts_1.4x.gif", dur_ms
        return None, 0

    def shutdown(self) -> None:
        self.bts_recorder.stop()
        self._executor.shutdown(wait=False)
        self.camera.close()


def create_app(config: AppConfig | None = None, camera: BaseCamera | None = None) -> FastAPI:
    cfg = config or load_config()
    runtime = PhotoBoothRuntime(cfg, camera=camera)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        logger.info(
            "Photo Booth started | camera=%s | shots=%d | countdown=%ds | bts_speed=%.1fx",
            runtime.camera.driver_name,
            cfg.shooting.total_shots,
            cfg.shooting.countdown_seconds,
            cfg.bts_gif.speed_multiplier,
        )
        yield
        runtime.shutdown()

    app = FastAPI(title="Pastel Pop Photo Booth (Pi 3 + Sony ZV-E10)", lifespan=lifespan)
    app.state.runtime = runtime
    asset_ver = str(int(time.time()))

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

    # ------------------------------------------------------------------
    # Web Pages (Kiosk UI & Mobile QR Gallery)
    # ------------------------------------------------------------------
    @app.get("/", response_class=HTMLResponse)
    async def kiosk_page(request: Request):
        return templates.TemplateResponse(
            request=request,
            name="kiosk.html",
            context={"title": "Pastel Pop Photo Booth", "asset_ver": asset_ver},
        )

    @app.get("/s/{session_id}", response_class=HTMLResponse)
    async def mobile_gallery(request: Request, session_id: str):
        meta = runtime.storage.load_metadata(session_id)
        if meta is None:
            raise HTTPException(status_code=404, detail="ไม่พบเซสชันรูปภาพนี้")
        return templates.TemplateResponse(
            request=request,
            name="gallery.html",
            context={"session": meta},
        )

    # ------------------------------------------------------------------
    # Media File Serving (Saved Photos, Framed Collage, 1.4x GIF, QR PNG)
    # ------------------------------------------------------------------
    @app.get("/media/{session_id}/{subpath:path}")
    async def serve_media(session_id: str, subpath: str):
        base_dir = (runtime.storage.root / session_id).resolve()
        target = (base_dir / subpath).resolve()
        if not str(target).startswith(str(base_dir)) or not target.is_file():
            raise HTTPException(status_code=404, detail="File not found")
        return FileResponse(target)

    # ------------------------------------------------------------------
    # Live View MJPEG Stream
    # ------------------------------------------------------------------
    @app.get("/api/liveview")
    async def liveview_stream():
        if not cfg.camera.live_view_enabled:
            raise HTTPException(status_code=503, detail="Live view disabled in config")

        fps = max(1, cfg.camera.live_view_fps)
        frame_interval = 1.0 / fps

        async def _gen() -> AsyncGenerator[bytes, None]:
            while True:
                t0 = time.monotonic()
                frame = await asyncio.to_thread(runtime.camera.get_preview_frame)
                if frame:
                    frame = await asyncio.to_thread(
                        apply_adjustments_to_jpeg, frame, runtime.adjustments
                    )
                    yield (
                        b"--frame\r\n"
                        b"Content-Type: image/jpeg\r\n"
                        b"Cache-Control: no-cache\r\n\r\n"
                        + frame
                        + b"\r\n"
                    )
                elapsed = time.monotonic() - t0
                await asyncio.sleep(max(0.02, frame_interval - elapsed))

        return StreamingResponse(
            _gen(),
            media_type="multipart/x-mixed-replace; boundary=frame",
        )

    # ------------------------------------------------------------------
    # REST API: Config & Session Lifecycle
    # ------------------------------------------------------------------
    @app.get("/api/config")
    async def get_config():
        return {
            "camera_driver": runtime.camera.driver_name,
            "camera_connected": runtime.camera.is_connected(),
            "live_view_enabled": cfg.camera.live_view_enabled,
            "total_shots": cfg.shooting.total_shots,
            "countdown_seconds": cfg.shooting.countdown_seconds,
            "auto_reset_seconds": cfg.shooting.auto_reset_seconds,
            "bts_enabled": cfg.bts_gif.enabled,
            "bts_speed_multiplier": cfg.bts_gif.speed_multiplier,
            "cloud_enabled": runtime.cloud.is_enabled(),
            "adjustments": runtime.adjustments.model_dump(),
            "filters": [f.model_dump() for f in list_filters()],
            "frames": [fr.model_dump() for fr in runtime.frames.values()],
        }

    @app.get("/api/settings/adjustments", response_model=ImageAdjustments)
    async def get_adjustments():
        return runtime.adjustments

    @app.post("/api/settings/adjustments", response_model=ImageAdjustments)
    async def update_adjustments(payload: ImageAdjustments):
        runtime.adjustments = payload
        save_adjustments(runtime.adjustments_path, payload)
        return runtime.adjustments

    @app.get("/api/cameras")
    async def list_cameras():
        cams = await asyncio.to_thread(probe_opencv_cameras)
        return {
            "active_driver": runtime.camera.driver_name,
            "cameras": cams,
        }

    @app.post("/api/camera/switch")
    async def switch_camera(payload: dict):
        device_index = int(payload.get("device_index", -1))

        def _swap() -> str:
            with runtime._capture_lock:
                old = runtime.camera
                old.close()
                new_cam = OpenCVCamera(device_index=device_index)
                runtime.camera = new_cam
                runtime.bts_recorder._camera = new_cam
                return new_cam.driver_name

        try:
            driver = await asyncio.to_thread(_swap)
            return {"ok": True, "camera_driver": driver}
        except CameraError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/session", response_model=SessionState)
    async def get_session():
        st = runtime.sessions.current
        if st.phase == SessionPhase.SHOOTING:
            st.bts_frame_count = runtime.bts_recorder.count()
        return st

    @app.post("/api/session/reset", response_model=SessionState)
    async def reset_session():
        runtime.bts_recorder.stop()
        return runtime.sessions.reset()

    @app.post("/api/session/filter", response_model=SessionState)
    async def set_filter(payload: SetFilterRequest):
        try:
            return runtime.sessions.set_filter(payload.filter_id)
        except SessionLockError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/session/start", response_model=SessionState)
    async def start_shooting():
        try:
            st = runtime.sessions.lock_and_start()
        except InvalidStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        runtime.storage.session_dir(st.session_id)
        runtime.bts_recorder.start(st.session_id)
        return st

    @app.post("/api/session/capture", response_model=SessionState)
    async def capture_shot():
        st = runtime.sessions.current
        if st.phase != SessionPhase.SHOOTING:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot capture in phase {st.phase.value}",
            )

        shot_index = len(st.photos) + 1
        session_id = st.session_id
        filter_id = st.filter_id

        def _do_capture() -> CapturedPhoto:
            with runtime._capture_lock:
                temp_path = runtime.storage.session_dir(session_id) / f"_tmp_{shot_index:02d}.jpg"
                runtime.camera.capture_image(temp_path, shot_index=shot_index)
                filtered_path = runtime.storage.save_captured_photo(
                    session_id=session_id,
                    shot_index=shot_index,
                    captured_temp_path=temp_path,
                    filter_id=filter_id,
                    adjustments=runtime.adjustments,
                )
                return CapturedPhoto(
                    index=shot_index,
                    filename=filtered_path.name,
                    url=f"/media/{session_id}/photos/{filtered_path.name}",
                    captured_at=datetime.now().isoformat(),
                )

        try:
            photo = await asyncio.to_thread(_do_capture)
        except CameraError as exc:
            runtime.sessions.set_error(str(exc))
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        updated = runtime.sessions.add_captured_photo(photo)
        if updated.phase == SessionPhase.SELECTING:
            entries = runtime.bts_recorder.stop()
            updated.bts_frame_count = len(entries)
            runtime.start_background_gif_build(session_id, filter_id, entries)
            runtime.storage.save_metadata(updated)

        return updated

    @app.post("/api/session/frame", response_model=SessionState)
    async def set_frame(payload: SetFrameRequest):
        try:
            return runtime.sessions.set_frame(payload.frame_id)
        except SessionLockError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/session/confirm", response_model=SessionState)
    async def confirm_frame(payload: ConfirmFrameRequest):
        template = runtime.frames.get(payload.frame_id)
        if template is None:
            raise HTTPException(status_code=400, detail=f"Unknown frame_id: {payload.frame_id}")

        try:
            st = runtime.sessions.begin_render(
                frame_id=payload.frame_id,
                selected_indices=payload.selected_indices,
                required_slots=template.slot_count,
            )
        except (InvalidStateError, SessionLockError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        session_id = st.session_id

        def _render_and_publish() -> SessionState:
            # 1. Compose final Digital Frame
            chosen_paths = [
                runtime.storage.photos_dir(session_id) / f"{idx:02d}.jpg"
                for idx in payload.selected_indices
            ]
            framed_out = runtime.storage.framed_path(session_id)
            compose_framed_image(
                template=template,
                photo_paths=chosen_paths,
                output_path=framed_out,
                frames_dir=FRAMES_DIR,
                jpeg_quality=cfg.storage.jpeg_quality,
            )

            # 2. Ensure 1.4x BTS GIF is ready
            gif_url, gif_dur_ms = runtime.await_bts_gif(session_id, st.filter_id)

            # 3. Publish to Cloud (or fallback to Local Pi LAN URL) & generate QR
            local_url = build_local_gallery_url(
                session_id=session_id,
                port=cfg.server.port,
                public_base_url=cfg.server.public_base_url,
            )
            download_url, delivery_mode = runtime.cloud.publish_session(
                session_id=session_id,
                session_dir=runtime.storage.session_dir(session_id),
                local_gallery_url=local_url,
            )
            qr_out = runtime.storage.qr_path(session_id)
            generate_qr_png(download_url, qr_out)

            # 4. Transition RENDERING -> GIF_PREVIEW (then UI shows 1.4x GIF -> QR)
            final_state = runtime.sessions.complete_render(
                framed_url=f"/media/{session_id}/framed.jpg",
                qr_url=f"/media/{session_id}/qr.png",
                download_url=download_url,
                delivery_mode=delivery_mode,
                bts_gif_url=gif_url,
                bts_gif_duration_ms=gif_dur_ms,
            )
            runtime.storage.save_metadata(final_state)
            return final_state

        return await asyncio.to_thread(_render_and_publish)

    @app.post("/api/session/finish-gif", response_model=SessionState)
    async def finish_gif_preview():
        try:
            st = runtime.sessions.finish_gif_preview()
            runtime.storage.save_metadata(st)
            return st
        except InvalidStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    return app

