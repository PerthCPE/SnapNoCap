"""Pydantic data models for the Photo Booth API and session state."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class SessionPhase(str, Enum):
    SETUP = "SETUP"
    SHOOTING = "SHOOTING"
    SELECTING = "SELECTING"
    RENDERING = "RENDERING"
    GIF_PREVIEW = "GIF_PREVIEW"
    DONE = "DONE"


class FilterInfo(BaseModel):
    id: str
    name: str
    name_th: str
    css_filter: str
    badge_color: str


class FrameSlot(BaseModel):
    x: int
    y: int
    w: int
    h: int


class FrameTemplate(BaseModel):
    id: str
    name: str
    name_th: str
    canvas_w: int
    canvas_h: int
    overlay_file: str
    preview_url: str
    slots: list[FrameSlot]
    accent_color: str = "#FF8FAB"

    @property
    def slot_count(self) -> int:
        return len(self.slots)


class CapturedPhoto(BaseModel):
    index: int  # 1-based (1..10)
    filename: str
    url: str
    captured_at: str


class SessionState(BaseModel):
    session_id: str
    phase: SessionPhase = SessionPhase.SETUP
    filter_id: str = "pastel_pop"
    filter_locked: bool = False
    frame_id: Optional[str] = None
    frame_locked: bool = False
    total_shots: int = 10
    countdown_seconds: int = 10
    photos: list[CapturedPhoto] = Field(default_factory=list)
    selected_indices: list[int] = Field(default_factory=list)
    bts_frame_count: int = 0
    bts_gif_ready: bool = False
    bts_gif_url: Optional[str] = None
    bts_gif_duration_ms: int = 0
    bts_speed_multiplier: float = 1.4
    framed_url: Optional[str] = None
    qr_url: Optional[str] = None
    download_url: Optional[str] = None
    delivery_mode: str = "local"  # "cloud" or "local"
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    error: Optional[str] = None


class SetFilterRequest(BaseModel):
    filter_id: str


class SetFrameRequest(BaseModel):
    frame_id: str


class ConfirmFrameRequest(BaseModel):
    frame_id: str
    selected_indices: list[int]


class ImageAdjustments(BaseModel):
    brightness: float = Field(default=1.0, ge=0.4, le=1.8)
    exposure: float = Field(default=0.0, ge=-1.0, le=1.0)
    contrast: float = Field(default=1.0, ge=0.5, le=1.8)
    saturation: float = Field(default=1.0, ge=0.0, le=2.0)
    warmth: float = Field(default=0.0, ge=-0.5, le=0.5)
    mirror_live: bool = True
