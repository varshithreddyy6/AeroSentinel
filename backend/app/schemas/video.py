"""Request/response schemas for videos, frames and image uploads."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProcessRequest(BaseModel):
    sample_interval_seconds: float = Field(default=2.0, gt=0, le=60)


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


class SimulateRequest(BaseModel):
    scenario: str = Field(pattern="^(normal_activity|repeated_vehicle|midnight_loitering|restricted_zone|drone_safety)$")
    session_id: str | None = None


class ImageUploadOut(BaseModel):
    frame_id: str
    caption: str
    location: str
    objects: list[dict]
    provider: str
    simulated: bool
