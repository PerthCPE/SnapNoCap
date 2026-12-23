"""Thread-safe Session State Machine with strict pre-shoot filter locking."""

from __future__ import annotations

import threading
import uuid
from datetime import datetime
from typing import Optional

from app.config import AppConfig
from app.models import CapturedPhoto, SessionPhase, SessionState


class SessionLockError(Exception):
    """Raised when attempting to modify a locked parameter (e.g., filter after Start)."""


class InvalidStateError(Exception):
    """Raised when an action is invalid for the current session phase."""


class SessionManager:
    """Manages the active photo booth session lifecycle."""

    def __init__(self, config: AppConfig, valid_filter_ids: set[str], valid_frame_ids: set[str]):
        self._config = config
        self._valid_filter_ids = valid_filter_ids
        self._valid_frame_ids = valid_frame_ids
        self._lock = threading.RLock()
        self._session: SessionState = self._new_session_obj()

    def _new_session_obj(self) -> SessionState:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        short_id = uuid.uuid4().hex[:6]
        default_filter = "pastel_pop" if "pastel_pop" in self._valid_filter_ids else next(iter(self._valid_filter_ids))
        return SessionState(
            session_id=f"pb_{ts}_{short_id}",
            phase=SessionPhase.SETUP,
            filter_id=default_filter,
            filter_locked=False,
            frame_id=None,
            frame_locked=False,
            total_shots=self._config.shooting.total_shots,
            countdown_seconds=self._config.shooting.countdown_seconds,
            bts_speed_multiplier=self._config.bts_gif.speed_multiplier,
        )

    @property
    def current(self) -> SessionState:
        with self._lock:
            return self._session.model_copy(deep=True)

    def reset(self) -> SessionState:
        """Start a fresh session in SETUP phase."""
        with self._lock:
            self._session = self._new_session_obj()
            return self._session.model_copy(deep=True)

    def set_filter(self, filter_id: str) -> SessionState:
        """Select a filter. Strictly rejected once shooting has started."""
        with self._lock:
            if self._session.filter_locked or self._session.phase != SessionPhase.SETUP:
                raise SessionLockError(
                    "ไม่สามารถเปลี่ยนฟิลเตอร์ได้หลังจากกดปุ่มเริ่มถ่ายรูปแล้ว (Filter is locked)."
                )
            if filter_id not in self._valid_filter_ids:
                raise ValueError(f"Unknown filter_id: {filter_id}")
            self._session.filter_id = filter_id
            return self._session.model_copy(deep=True)

    def lock_and_start(self) -> SessionState:
        """Lock the selected filter and transition SETUP -> SHOOTING."""
        with self._lock:
            if self._session.phase != SessionPhase.SETUP:
                raise InvalidStateError(
                    f"Cannot start shooting from phase {self._session.phase.value}"
                )
            self._session.filter_locked = True
            self._session.phase = SessionPhase.SHOOTING
            self._session.photos = []
            self._session.bts_frame_count = 0
            self._session.error = None
            return self._session.model_copy(deep=True)

    def add_captured_photo(self, photo: CapturedPhoto) -> SessionState:
        """Record a captured photo during SHOOTING; auto-transitions to SELECTING on final shot."""
        with self._lock:
            if self._session.phase != SessionPhase.SHOOTING:
                raise InvalidStateError(
                    f"Cannot capture photo in phase {self._session.phase.value}"
                )
            self._session.photos.append(photo)
            if len(self._session.photos) >= self._session.total_shots:
                self._session.phase = SessionPhase.SELECTING
            return self._session.model_copy(deep=True)

    def increment_bts_frames(self, count: int = 1) -> int:
        with self._lock:
            self._session.bts_frame_count += count
            return self._session.bts_frame_count

    def set_bts_gif_ready(self, gif_url: str, duration_ms: int) -> SessionState:
        with self._lock:
            self._session.bts_gif_ready = True
            self._session.bts_gif_url = gif_url
            self._session.bts_gif_duration_ms = duration_ms
            return self._session.model_copy(deep=True)

    def set_frame(self, frame_id: str) -> SessionState:
        """Select a digital frame during SELECTING (after shooting completes)."""
        with self._lock:
            if self._session.frame_locked or self._session.phase != SessionPhase.SELECTING:
                raise SessionLockError(
                    "เลือกกรอบดิจิตัลได้เฉพาะขั้นตอนหลังถ่ายครบ 10 รูป และก่อนกดยืนยันกรอบเท่านั้น"
                )
            if frame_id not in self._valid_frame_ids:
                raise ValueError(f"Unknown frame_id: {frame_id}")
            self._session.frame_id = frame_id
            return self._session.model_copy(deep=True)

    def begin_render(self, frame_id: str, selected_indices: list[int], required_slots: int) -> SessionState:
        """Validate frame & selected photos, lock frame, and move SELECTING -> RENDERING."""
        with self._lock:
            if self._session.phase != SessionPhase.SELECTING:
                raise InvalidStateError(
                    f"Cannot confirm frame in phase {self._session.phase.value}"
                )
            if frame_id not in self._valid_frame_ids:
                raise ValueError(f"Unknown frame_id: {frame_id}")
            if len(selected_indices) != required_slots:
                raise ValueError(
                    f"กรอบนี้ต้องเลือกรูปทั้งหมด {required_slots} รูป (เลือกมา {len(selected_indices)} รูป)"
                )
            valid_indices = {p.index for p in self._session.photos}
            for idx in selected_indices:
                if idx not in valid_indices:
                    raise ValueError(f"Invalid photo index: {idx}")

            self._session.frame_id = frame_id
            self._session.frame_locked = True
            self._session.selected_indices = list(selected_indices)
            self._session.phase = SessionPhase.RENDERING
            self._session.error = None
            return self._session.model_copy(deep=True)

    def complete_render(
        self,
        framed_url: str,
        qr_url: str,
        download_url: str,
        delivery_mode: str,
        bts_gif_url: Optional[str] = None,
        bts_gif_duration_ms: int = 0,
    ) -> SessionState:
        """Transition RENDERING -> GIF_PREVIEW (if BTS GIF exists) or DONE."""
        with self._lock:
            if self._session.phase != SessionPhase.RENDERING:
                raise InvalidStateError(
                    f"Cannot complete render from phase {self._session.phase.value}"
                )
            self._session.framed_url = framed_url
            self._session.qr_url = qr_url
            self._session.download_url = download_url
            self._session.delivery_mode = delivery_mode
            if bts_gif_url:
                self._session.bts_gif_ready = True
                self._session.bts_gif_url = bts_gif_url
                self._session.bts_gif_duration_ms = bts_gif_duration_ms
                self._session.phase = SessionPhase.GIF_PREVIEW
            else:
                self._session.phase = SessionPhase.DONE
            return self._session.model_copy(deep=True)

    def finish_gif_preview(self) -> SessionState:
        """Transition GIF_PREVIEW -> DONE to show the QR Code screen."""
        with self._lock:
            if self._session.phase not in (SessionPhase.GIF_PREVIEW, SessionPhase.DONE):
                raise InvalidStateError(
                    f"Cannot finish GIF preview in phase {self._session.phase.value}"
                )
            self._session.phase = SessionPhase.DONE
            return self._session.model_copy(deep=True)

    def set_error(self, message: str) -> SessionState:
        with self._lock:
            self._session.error = message
            return self._session.model_copy(deep=True)
