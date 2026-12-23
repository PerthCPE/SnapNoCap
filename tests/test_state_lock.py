"""Tests for SessionManager state transitions and strict pre-shoot filter lock."""

from __future__ import annotations

import pytest

from app.config import AppConfig
from app.models import CapturedPhoto, SessionPhase
from app.state import InvalidStateError, SessionLockError, SessionManager


def _make_manager(total_shots: int = 10) -> SessionManager:
    cfg = AppConfig()
    cfg.shooting.total_shots = total_shots
    return SessionManager(
        config=cfg,
        valid_filter_ids={"original", "pastel_pop", "bw_mono"},
        valid_frame_ids={"pastel_4cut", "sunny_3cut"},
    )


def test_filter_can_change_in_setup_then_strictly_locked_after_start():
    mgr = _make_manager(total_shots=2)
    st = mgr.set_filter("bw_mono")
    assert st.filter_id == "bw_mono"
    assert st.filter_locked is False

    # Cannot pick frame before shooting completes
    with pytest.raises(SessionLockError):
        mgr.set_frame("pastel_4cut")

    # Start shooting -> locks filter
    st = mgr.lock_and_start()
    assert st.phase == SessionPhase.SHOOTING
    assert st.filter_locked is True

    # Attempting to change filter during SHOOTING must fail
    with pytest.raises(SessionLockError):
        mgr.set_filter("original")

    # Capture 2 shots -> transitions to SELECTING
    mgr.add_captured_photo(CapturedPhoto(index=1, filename="01.jpg", url="/m/1", captured_at="t1"))
    st = mgr.add_captured_photo(CapturedPhoto(index=2, filename="02.jpg", url="/m/2", captured_at="t2"))
    assert st.phase == SessionPhase.SELECTING

    # Filter MUST still be locked in SELECTING
    with pytest.raises(SessionLockError):
        mgr.set_filter("pastel_pop")

    # Frame selection is allowed in SELECTING
    st = mgr.set_frame("pastel_4cut")
    assert st.frame_id == "pastel_4cut"
    assert st.frame_locked is False

    # Confirm frame -> locks frame and moves to RENDERING
    st = mgr.begin_render("pastel_4cut", [1, 2], required_slots=2)
    assert st.phase == SessionPhase.RENDERING
    assert st.frame_locked is True

    with pytest.raises(SessionLockError):
        mgr.set_frame("sunny_3cut")

    # Complete render with BTS GIF -> enters GIF_PREVIEW first, then DONE
    st = mgr.complete_render(
        framed_url="/m/framed.jpg",
        qr_url="/m/qr.png",
        download_url="http://localhost:8000/s/1",
        delivery_mode="local",
        bts_gif_url="/m/bts_1.4x.gif",
        bts_gif_duration_ms=4200,
    )
    assert st.phase == SessionPhase.GIF_PREVIEW
    assert st.bts_gif_duration_ms == 4200

    st = mgr.finish_gif_preview()
    assert st.phase == SessionPhase.DONE

    # Reset unlocks everything for a new session
    fresh = mgr.reset()
    assert fresh.phase == SessionPhase.SETUP
    assert fresh.filter_locked is False
    assert fresh.frame_locked is False
    assert fresh.session_id != st.session_id


def test_invalid_slot_count_or_photo_index_rejected():
    mgr = _make_manager(total_shots=2)
    mgr.lock_and_start()
    mgr.add_captured_photo(CapturedPhoto(index=1, filename="01.jpg", url="/m/1", captured_at="t1"))
    mgr.add_captured_photo(CapturedPhoto(index=2, filename="02.jpg", url="/m/2", captured_at="t2"))

    with pytest.raises(ValueError):
        mgr.begin_render("pastel_4cut", [1], required_slots=2)

    with pytest.raises(ValueError):
        mgr.begin_render("pastel_4cut", [1, 99], required_slots=2)

    with pytest.raises(InvalidStateError):
        mgr.lock_and_start()
