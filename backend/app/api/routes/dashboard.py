"""Dashboard summary endpoint aggregating key system statistics."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.db import get_db
from app.database.models import (
    Alert,
    DetectedObject,
    Event,
    Frame,
    MonitoringSession,
    Telemetry,
    User,
    Video,
)
from app.schemas.domain import AlertOut, DashboardSummary, EventOut
from app.services.video_summarizer import summarize_session

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    counts = {
        "total_sessions": db.execute(select(func.count(MonitoringSession.id))).scalar_one(),
        "active_sessions": db.execute(
            select(func.count(MonitoringSession.id)).where(
                MonitoringSession.status.in_(["running", "paused"])
            )
        ).scalar_one(),
        "total_videos": db.execute(select(func.count(Video.id))).scalar_one(),
        "total_frames": db.execute(select(func.count(Frame.id))).scalar_one(),
        "total_objects": db.execute(select(func.count(DetectedObject.id))).scalar_one(),
        "total_events": db.execute(select(func.count(Event.id))).scalar_one(),
        "total_alerts": db.execute(select(func.count(Alert.id))).scalar_one(),
        "unacknowledged_alerts": db.execute(
            select(func.count(Alert.id)).where(Alert.acknowledged == False)  # noqa: E712
        ).scalar_one(),
    }

    latest_t = db.execute(select(Telemetry).order_by(Telemetry.timestamp.desc()).limit(1)).scalars().first()
    latest_telemetry = None
    if latest_t is not None:
        latest_telemetry = {
            "timestamp": latest_t.timestamp.isoformat(),
            "zone": latest_t.zone,
            "altitude": latest_t.altitude,
            "battery": latest_t.battery,
            "speed": latest_t.speed,
            "heading": latest_t.heading,
            "is_simulated": latest_t.is_simulated,
        }

    recent_alerts = db.execute(
        select(Alert).order_by(Alert.created_at.desc()).limit(5)
    ).scalars().all()
    recent_events = db.execute(
        select(Event).order_by(Event.start_time.desc()).limit(5)
    ).scalars().all()

    object_counts = db.execute(
        select(DetectedObject.category, func.count(DetectedObject.id))
        .group_by(DetectedObject.category)
    ).all()

    session_rows = db.execute(
        select(MonitoringSession).order_by(MonitoringSession.created_at.desc()).limit(5)
    ).scalars().all()
    session_summaries = []
    for s in session_rows:
        frames_n = db.execute(
            select(func.count(Frame.id)).where(Frame.session_id == s.id)
        ).scalar_one()
        alerts_n = db.execute(
            select(func.count(Alert.id)).where(Alert.session_id == s.id)
        ).scalar_one()
        session_summaries.append(
            {"session_id": s.id, "name": s.name, "status": s.status, "frames": frames_n, "alerts": alerts_n}
        )

    return DashboardSummary(
        **counts,
        latest_telemetry=latest_telemetry,
        recent_alerts=[AlertOut.model_validate(a) for a in recent_alerts],
        recent_events=[EventOut.model_validate(e) for e in recent_events],
        object_type_counts={c: n for c, n in object_counts},
        session_summaries=session_summaries,
    )
