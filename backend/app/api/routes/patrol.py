"""Mission Control — synchronized patrol replay timeline.

Provides a single endpoint that returns frames, telemetry, events and alerts
for a monitoring session, all ordered by timestamp. The frontend Mission
Control page steps through this data to present a cohesive patrol replay
experience, clearly labelled as simulated.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user
from app.database.db import get_db
from app.database.models import (
    Alert,
    Event,
    Frame,
    MonitoringSession,
    Telemetry,
    User,
)
from app.schemas.patrol import PatrolTimelineOut

router = APIRouter(prefix="/api/patrol", tags=["patrol"])


# Severity order for counting.
_SEVERITY_ORDER = ["critical", "high", "medium", "low", "info"]


def _owned_session(db: Session, session_id: str, user_id: str) -> MonitoringSession:
    row = db.execute(
        select(MonitoringSession).where(
            MonitoringSession.id == session_id,
            MonitoringSession.user_id == user_id,
        )
    ).scalars().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Monitoring session not found")
    return row


@router.get("/{session_id}/timeline", response_model=PatrolTimelineOut)
def patrol_timeline(
    session_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = _owned_session(db, session_id, user.id)

    # Frames — ordered by timestamp ascending for replay stepping.
    frames = db.execute(
        select(Frame)
        .where(Frame.session_id == session_id)
        .order_by(Frame.timestamp.asc())
        .limit(200)
    ).scalars().all()
    frame_data = [
        {
            "id": f.id,
            "frame_number": f.frame_number,
            "timestamp": f.timestamp.isoformat(),
            "caption": f.caption,
            "location": f.location,
            "altitude": f.altitude,
            "objects": [
                {
                    "id": o.id,
                    "category": o.category,
                    "description": o.description,
                    "confidence": o.confidence,
                }
                for o in f.objects
            ],
            "metadata": f.meta_info,
        }
        for f in frames
    ]

    # Telemetry — ordered ascending.
    telemetry_rows = db.execute(
        select(Telemetry)
        .where(Telemetry.session_id == session_id)
        .order_by(Telemetry.timestamp.asc())
        .limit(200)
    ).scalars().all()
    telemetry_data = [
        {
            "id": t.id,
            "timestamp": t.timestamp.isoformat(),
            "zone": t.zone,
            "latitude": t.latitude,
            "longitude": t.longitude,
            "altitude": t.altitude,
            "speed": t.speed,
            "heading": t.heading,
            "battery": t.battery,
            "flight_status": t.flight_status,
            "is_simulated": t.is_simulated,
        }
        for t in telemetry_rows
    ]

    # Events — ordered ascending.
    events = db.execute(
        select(Event)
        .where(Event.session_id == session_id)
        .order_by(Event.start_time.asc())
        .limit(100)
    ).scalars().all()
    event_data = [
        {
            "id": e.id,
            "category": e.category,
            "start_time": e.start_time.isoformat(),
            "end_time": e.end_time.isoformat() if e.end_time else None,
            "location": e.location,
            "description": e.description,
            "severity": e.severity,
            "status": e.status,
            "evidence": e.evidence,
        }
        for e in events
    ]

    # Alerts — ordered ascending.
    alerts = db.execute(
        select(Alert)
        .where(Alert.session_id == session_id)
        .order_by(Alert.created_at.asc())
        .limit(100)
    ).scalars().all()
    alert_data = [
        {
            "id": a.id,
            "event_id": a.event_id,
            "category": a.category,
            "severity": a.severity,
            "message": a.message,
            "evidence": a.evidence,
            "acknowledged": a.acknowledged,
            "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
            "created_at": a.created_at.isoformat(),
        }
        for a in alerts
    ]

    # Severity counts for the incident stream summary.
    counts: dict[str, int] = {s: 0 for s in _SEVERITY_ORDER}
    for e in events:
        sev = e.severity if e.severity in counts else "info"
        counts[sev] = counts.get(sev, 0) + 1

    return PatrolTimelineOut(
        session_id=session.id,
        session_name=session.name,
        drone_id=session.drone_id,
        status=session.status,
        start_time=session.start_time,
        end_time=session.end_time,
        simulation_label=settings.simulation_label,
        frames=frame_data,
        telemetry=telemetry_data,
        events=event_data,
        alerts=alert_data,
        severity_counts=counts,
    )


@router.post("/{session_id}/acknowledge-event")
def acknowledge_patrol_event(
    session_id: str,
    event_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Acknowledge an event's alert from the Mission Control incident stream."""
    session = _owned_session(db, session_id, user.id)
    event = db.execute(
        select(Event).where(Event.id == event_id, Event.session_id == session.id)
    ).scalars().first()
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    event.status = "acknowledged"
    # Acknowledge linked alerts.
    alerts = db.execute(
        select(Alert).where(Alert.event_id == event.id)
    ).scalars().all()
    from datetime import timezone as _tz

    now = datetime.now(_tz.utc)
    for a in alerts:
        a.acknowledged = True
        a.acknowledged_at = now
    db.commit()
    return {"event_id": event.id, "status": "acknowledged", "alerts_acknowledged": len(alerts)}


@router.get("/{session_id}/tracks")
def patrol_tracks(
    session_id: str,
    limit: int = 50,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Return object tracks for a patrol session (track continuity view)."""
    from app.database.models import ObjectTrack

    session = _owned_session(db, session_id, user.id)
    rows = db.execute(
        select(ObjectTrack)
        .where(ObjectTrack.session_id == session.id)
        .order_by(ObjectTrack.last_seen.desc())
        .limit(limit)
    ).scalars().all()
    return {
        "results": [
            {
                "track_id": t.track_id,
                "category": t.category,
                "description": t.description,
                "first_seen": t.first_seen.isoformat(),
                "last_seen": t.last_seen.isoformat(),
                "first_frame_id": t.first_frame_id,
                "last_frame_id": t.last_frame_id,
                "matching_method": t.matching_method,
                "movement_state": t.movement_state,
                "frame_count": len(t.frame_refs or []),
            }
            for t in rows
        ],
        "count": len(rows),
    }
