"""Request/response schemas for videos, frames and image uploads."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProcessRequest(BaseModel):
    # H6: clamp interval to [0.5, 60]; outside this range -> 422.
    sample_interval_seconds: float = Field(default=2.0, ge=0.5, le=60)


class VideoOut(BaseModel):
    id: str
    session_id: str
    filename: str
    duration_seconds: float | None = None
    sample_interval: float
    processing_status: str
    frames_processed: int
    error_message: str | None = None
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class ProcessStatusOut(BaseModel):
    video_id: str
    processing_status: str
    frames_processed: int
    error_message: str | None = None


class InjectFrameRequest(BaseModel):
    """Payload for a user-described test frame."""

    description: str | None = Field(default=None, max_length=2000)
    session_id: str | None = None
    location: str | None = Field(default=None, max_length=120)
    timestamp: datetime | None = None
    video_id: str | None = None


class SimulateRequest(BaseModel):
    # m1: plain string so an unknown scenario reaches the handler and returns
    # 404 ("Unknown scenario") instead of a schema 422.
    scenario: str
    session_id: str | None = None


class ImageUploadOut(BaseModel):
    frame_id: str
    caption: str
    location: str
    objects: list[dict]
    provider: str
    simulated: bool
