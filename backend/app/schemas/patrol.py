"""Request/response schemas for the Mission Control patrol replay workspace."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PatrolTimelineOut(BaseModel):
    """Synchronized patrol replay data for a single session.

    All items are ordered by timestamp so the frontend can step through the
    patrol frame-by-frame, showing the matching telemetry, events and alerts
    at each point in time.
    """

    session_id: str
    session_name: str
    drone_id: str
    status: str
    start_time: datetime | None = None
    end_time: datetime | None = None
    simulation_label: str = "SIMULATED PATROL - not physical drone data"
    frames: list[dict] = []
    telemetry: list[dict] = []
    events: list[dict] = []
    alerts: list[dict] = []
    # Severity counts for the incident stream summary.
    severity_counts: dict[str, int] = {}


class PatrolMarker(BaseModel):
    """A compact timeline marker for the patrol scrubber."""

    timestamp: datetime
    kind: str  # frame | event | alert
    label: str
    severity: str | None = None
    frame_id: str | None = None
    event_id: str | None = None

    model_config = ConfigDict(from_attributes=True)
