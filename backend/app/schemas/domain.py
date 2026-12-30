"""Request/response schemas for frames, events, alerts, analyst and dashboard."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------- frames
class ObjectOut(BaseModel):
    id: str
    category: str
    description: str
    attributes: dict = {}
    confidence: float | None = None
    correlation_id: str | None = None

    model_config = ConfigDict(from_attributes=True)


class FrameOut(BaseModel):
    id: str
    video_id: str
    session_id: str
    frame_number: int
    timestamp: datetime
    image_path: str
    caption: str
    location: str
    altitude: float | None = None
    drone_location: dict = {}
    metadata: dict = Field(default_factory=dict, validation_alias="meta_info")
    objects: list[ObjectOut] = []

    model_config = ConfigDict(from_attributes=True)


class FrameSearchResult(BaseModel):
    frame: FrameOut
    match_type: str  # fts | structured
    score: float | None = None


# ---------------------------------------------------------------- events
class EventOut(BaseModel):
    id: str
    session_id: str
    category: str
    start_time: datetime
    end_time: datetime | None = None
    location: str
    description: str
    severity: str
    evidence: dict = {}
    status: str

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- alerts
class AlertOut(BaseModel):
    id: str
    event_id: str | None = None
    session_id: str
    category: str
    severity: str
    location: str = ""
    message: str
    evidence: dict = {}
    acknowledged: bool
    acknowledged_at: datetime | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AcknowledgeResponse(BaseModel):
    alert_id: str
    acknowledged: bool
    message: str


# ---------------------------------------------------------------- telemetry
class TelemetryQueryOut(BaseModel):
    results: list[dict]
    count: int


# ---------------------------------------------------------------- analyst
class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    session_id: str | None = None
    conversation_id: str | None = None


class ToolCallRecord(BaseModel):
    tool: str
    arguments: dict
    result_summary: str


class ChatResponse(BaseModel):
    conversation_id: str
    answer: str
    tool_calls: list[ToolCallRecord] = []
    evidence: dict = {}
    model_backend: str  # "llm" | "deterministic-planner"


class ConversationOut(BaseModel):
    id: str
    title: str
    session_id: str | None = None
    created_at: datetime
    message_count: int = 0


class ConversationDetail(ConversationOut):
    messages: list[dict] = []


# ---------------------------------------------------------------- dashboard
class DashboardSummary(BaseModel):
    total_sessions: int
    active_sessions: int
    total_videos: int
    total_frames: int
    total_objects: int
    total_events: int
    total_alerts: int
    unacknowledged_alerts: int
    latest_telemetry: dict | None = None
    recent_alerts: list[AlertOut] = []
    recent_events: list[EventOut] = []
    object_type_counts: dict = {}
    session_summaries: list[dict] = []
