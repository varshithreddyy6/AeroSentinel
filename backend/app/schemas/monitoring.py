"""Request/response schemas for monitoring sessions and telemetry."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SessionCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    drone_id: str = Field(default="DRN-SIM-001", max_length=64)


class SessionOut(BaseModel):
    id: str
    name: str
    drone_id: str
    status: str
    start_time: datetime | None = None
    end_time: datetime | None = None
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class MonitoringActionResponse(BaseModel):
    session: SessionOut
    message: str


class MonitoringStatusOut(BaseModel):
    active: bool
    session: SessionOut | None = None
    latest_telemetry: dict | None = None
    simulation_label: str = "SIMULATED TELEMETRY - not physical drone data"


class TelemetryOut(BaseModel):
    id: str
    session_id: str
    timestamp: datetime
    latitude: float
    longitude: float
    zone: str
    altitude: float
    speed: float
    heading: float
    battery: float
    flight_status: str
    is_simulated: bool = True

    model_config = ConfigDict(from_attributes=True)
