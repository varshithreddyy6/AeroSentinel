"""Persistent context management.

Builds session context from the database (events, alerts, telemetry summary,
object observations, recent frames) rather than from a single latest-frame
description. Retrieval is capped so that only relevant, bounded context is
handed to the AI analyst.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Alert, DetectedObject, Event, Frame, MonitoringSession, Telemetry


def session_context(db: Session, session_id: str, recent_limit: int = 8, user_id: str | None = None) -> dict:
    """Return a bounded, database-backed context bundle for a session.

    H3/C1: verifies the session exists and (when ``user_id`` is given) is
    owned by that user; raises ValueError otherwise.
    """
    session = db.get(MonitoringSession, session_id)
    if session is None:
        raise ValueError("Session not found")
    if user_id is not None and session.user_id != user_id:
        raise ValueError("Session not found")

    frames_total = db.execute(
        select(func.count(Frame.id)).where(Frame.session_id == session_id)
    ).scalar_one()

    recent_frames = (
        select(Frame.id, Frame.timestamp, Frame.caption, Frame.location)
        .where(Frame.session_id == session_id)
        .order_by(Frame.timestamp.desc())
        .limit(recent_limit)
    ).all()

    events = db.execute(
        select(Event)
        .where(Event.session_id == session_id)
        .order_by(Event.start_time.desc())
        .limit(20)
    ).scalars().all()

    alerts = db.execute(
        select(Alert)
        .where(Alert.session_id == session_id)
        .order_by(Alert.created_at.desc())
        .limit(20)
    ).scalars().all()

    object_rows = (
        select(DetectedObject.category, DetectedObject.description, func.count(DetectedObject.id))
        .join(Frame, Frame.id == DetectedObject.frame_id)
        .where(Frame.session_id == session_id)
        .group_by(DetectedObject.category, DetectedObject.description)
        .order_by(func.count(DetectedObject.id).desc())
        .limit(12)
    ).all()

    telemetry = (
        select(func.min(Telemetry.battery), func.max(Telemetry.altitude), func.count(Telemetry.id))
        .where(Telemetry.session_id == session_id)
    ).one()

    return {
        "session_id": session_id,
        "frames_total": frames_total,
        "recent_frames": [
            {"id": r.id, "timestamp": r.timestamp.isoformat(), "caption": r.caption[:220], "location": r.location}
            for r in recent_frames
        ],
        "events": [
            {
                "id": e.id,
                "category": e.category,
                "severity": e.severity,
                "location": e.location,
                "start_time": e.start_time.isoformat(),
                "end_time": e.end_time.isoformat() if e.end_time else None,
                "description": e.description,
            }
            for e in events
        ],
        "alerts": [
            {
                "id": a.id,
                "category": a.category,
                "severity": a.severity,
                "message": a.message,
                "acknowledged": a.acknowledged,
                "created_at": a.created_at.isoformat(),
            }
            for a in alerts
        ],
        "object_observations": [
            {"category": c, "description": d, "count": n} for c, d, n in object_rows
        ],
        "telemetry_summary": {
            "records": telemetry[2],
            "min_battery_pct": telemetry[0],
            "max_altitude_m": telemetry[1],
        },
    }
