"""SQLAlchemy ORM models for the Drone Security Analyst database.

Entities: User, MonitoringSession, Video, Frame, DetectedObject, Event,
Alert, Telemetry, AgentConversation, AgentMessage.

Images and videos are stored on the local filesystem; only paths are stored
in the database, keeping the SQLite file small and portable.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.db import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    salt: Mapped[str] = mapped_column(String(64), nullable=False)
    # F-04 fix: token version used for revocation. Tokens embed this value;
    # bumping it on logout invalidates all previously issued tokens.
    token_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class MonitoringSession(Base):
    __tablename__ = "monitoring_sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    drone_id: Mapped[str] = mapped_column(String(64), default="DRN-SIM-001")
    status: Mapped[str] = mapped_column(String(20), default="idle")  # idle/running/paused/stopped
    start_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    end_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    user: Mapped["User"] = relationship()
    videos: Mapped[list["Video"]] = relationship(back_populates="session")
    events: Mapped[list["Event"]] = relationship(back_populates="session")
    alerts: Mapped[list["Alert"]] = relationship(back_populates="session")
    telemetry: Mapped[list["Telemetry"]] = relationship(back_populates="session")


class Video(Base):
    __tablename__ = "videos"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("monitoring_sessions.id"), index=True, nullable=False
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    sample_interval: Mapped[float] = mapped_column(Float, default=2.0)
    processing_status: Mapped[str] = mapped_column(String(20), default="pending")
    # pending / processing / completed / failed
    frames_processed: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    session: Mapped["MonitoringSession"] = relationship(back_populates="videos")
    frames: Mapped[list["Frame"]] = relationship(back_populates="video")


class Frame(Base):
    __tablename__ = "frames"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    video_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("videos.id"), index=True, nullable=False
    )
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("monitoring_sessions.id"), index=True, nullable=False
    )
    frame_number: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime, index=True, nullable=False)
    image_path: Mapped[str] = mapped_column(String(512), nullable=False)
    caption: Mapped[str] = mapped_column(Text, default="")
    location: Mapped[str] = mapped_column(String(120), default="", index=True)
    altitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    drone_location: Mapped[dict] = mapped_column(JSON, default=dict)
    # Column is named "metadata"; the ORM attribute is meta_info to avoid the
    # reserved Declarative attribute name.
    meta_info: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    video: Mapped["Video"] = relationship(back_populates="frames")
    objects: Mapped[list["DetectedObject"]] = relationship(back_populates="frame")


class DetectedObject(Base):
    __tablename__ = "detected_objects"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    frame_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("frames.id"), index=True, nullable=False
    )
    category: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", index=True)
    attributes: Mapped[dict] = mapped_column(JSON, default=dict)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    frame: Mapped["Frame"] = relationship(back_populates="objects")


class ObjectTrack(Base):
    """Persistent object track across frames (track continuity).

    A track represents the same observed object seen across sequential
    frames within a single video/session. Matching is deterministic by
    category + proximity; same-object identity across different days or
    cameras is NOT claimed (it would require re-identification).
    """

    __tablename__ = "object_tracks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("monitoring_sessions.id"), index=True, nullable=False
    )
    video_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("videos.id"), index=True, nullable=True
    )
    track_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    first_seen: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    last_seen: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    first_frame_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_frame_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # Provenance: how this track was matched. 'deterministic' = same-session
    # proximity matching; 'probable' = unconfirmed re-identification.
    matching_method: Mapped[str] = mapped_column(String(40), default="deterministic")
    movement_state: Mapped[str] = mapped_column(String(40), default="stationary")
    frame_refs: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Event(Base):
    __tablename__ = "events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("monitoring_sessions.id"), index=True, nullable=False
    )
    category: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    location: Mapped[str] = mapped_column(String(120), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(20), default="info")
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    session: Mapped["MonitoringSession"] = relationship(back_populates="events")
    alerts: Mapped[list["Alert"]] = relationship(back_populates="event")


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    event_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("events.id"), index=True, nullable=True
    )
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("monitoring_sessions.id"), index=True, nullable=False
    )
    category: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="medium", index=True)
    location: Mapped[str] = mapped_column(String(120), default="", index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, index=True)

    event: Mapped["Event | None"] = relationship(back_populates="alerts")
    session: Mapped["MonitoringSession"] = relationship(back_populates="alerts")


class Telemetry(Base):
    __tablename__ = "telemetry"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("monitoring_sessions.id"), index=True, nullable=False
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime, index=True, nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    zone: Mapped[str] = mapped_column(String(120), default="", index=True)
    altitude: Mapped[float] = mapped_column(Float, nullable=False)
    speed: Mapped[float] = mapped_column(Float, nullable=False)
    heading: Mapped[float] = mapped_column(Float, nullable=False)
    battery: Mapped[float] = mapped_column(Float, nullable=False)
    flight_status: Mapped[str] = mapped_column(String(40), default="flying")
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    session: Mapped["MonitoringSession"] = relationship(back_populates="telemetry")


class AgentConversation(Base):
    __tablename__ = "agent_conversations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id"), index=True, nullable=False
    )
    session_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("monitoring_sessions.id"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), default="New conversation")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    messages: Mapped[list["AgentMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )


class AgentMessage(Base):
    __tablename__ = "agent_messages"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("agent_conversations.id"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user / assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tool_calls: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    conversation: Mapped["AgentConversation"] = relationship(back_populates="messages")
