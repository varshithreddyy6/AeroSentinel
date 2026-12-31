"""Monitoring session lifecycle endpoints (simulated telemetry control).

C1 fix: every query is scoped to the requesting user via ``user_id``. The
simulator is now per-session, so users cannot see or control each other's
monitoring sessions.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user
from app.database.db import get_db
from app.database.models import MonitoringSession, Telemetry, User
from app.schemas.monitoring import (
    MonitoringActionResponse,
    MonitoringStatusOut,
    SessionCreateRequest,
    SessionOut,
)
from app.simulation.telemetry_simulator import simulator

router = APIRouter(prefix="/api/monitoring", tags=["monitoring"])


def _user_active_session(db: Session, user_id: str) -> MonitoringSession | None:
    """The requesting user's most recent running/paused/interrupted session.

    Including legacy ``interrupted`` rows lets Stop cleanly close a session
    left behind by an older backend version instead of returning 404.
    """
    return db.execute(
        select(MonitoringSession)
        .where(
            MonitoringSession.user_id == user_id,
            MonitoringSession.status.in_(["running", "paused", "interrupted"]),
        )
        .order_by(MonitoringSession.created_at.desc())
        .limit(1)
    ).scalars().first()


def _user_latest_session(db: Session, user_id: str) -> MonitoringSession | None:
    """The requesting user's most recent session of any status."""
    return db.execute(
        select(MonitoringSession)
        .where(MonitoringSession.user_id == user_id)
        .order_by(MonitoringSession.created_at.desc())
        .limit(1)
    ).scalars().first()


@router.post("/start", response_model=MonitoringActionResponse)
def start_monitoring(payload: SessionCreateRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    session = MonitoringSession(
        user_id=user.id,
        name=payload.name,
        drone_id=payload.drone_id,
        status="running",
        start_time=datetime.now(timezone.utc),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    try:
        simulator.start(session.id)
    except RuntimeError as exc:
        db.delete(session)
        db.commit()
        raise HTTPException(status_code=409, detail=str(exc))
    return MonitoringActionResponse(
        session=SessionOut.model_validate(session),
        message="Monitoring session started. Telemetry is SIMULATED for local demonstration.",
    )


@router.post("/pause", response_model=MonitoringActionResponse)
def pause_monitoring(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    session = _user_active_session(db, user.id)
    if session is None:
        raise HTTPException(status_code=404, detail="No active monitoring session")
    simulator.pause(session.id)
    session.status = "paused"
    db.commit()
    return MonitoringActionResponse(session=SessionOut.model_validate(session), message="Monitoring paused")


@router.post("/resume", response_model=MonitoringActionResponse)
def resume_monitoring(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    session = _user_active_session(db, user.id)
    if session is None:
        raise HTTPException(status_code=404, detail="No active monitoring session")
    simulator.resume(session.id)
    session.status = "running"
    db.commit()
    return MonitoringActionResponse(session=SessionOut.model_validate(session), message="Monitoring resumed")


@router.post("/stop", response_model=MonitoringActionResponse)
def stop_monitoring(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    session = _user_active_session(db, user.id)
    if session is None:
        raise HTTPException(status_code=404, detail="No active monitoring session")
    simulator.stop(session.id)
    session.status = "stopped"
    session.end_time = datetime.now(timezone.utc)
    db.commit()
    return MonitoringActionResponse(session=SessionOut.model_validate(session), message="Monitoring stopped")


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.execute(
        select(MonitoringSession)
        .where(MonitoringSession.user_id == user.id)
        .order_by(MonitoringSession.created_at.desc())
        .limit(50)
    ).scalars().all()
    return [SessionOut.model_validate(s) for s in rows]


@router.get("/status", response_model=MonitoringStatusOut)
def monitoring_status(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # DATA-03: legacy interrupted sessions are non-actionable in the UI;
    # normalize them to stopped so monitoring controls remain usable.
    stale = db.execute(
        select(MonitoringSession).where(
            MonitoringSession.user_id == user.id,
            MonitoringSession.status == "interrupted",
        )
    ).scalars().all()
    if stale:
        for sess in stale:
            sess.status = "stopped"
            if sess.end_time is None:
                sess.end_time = datetime.now(timezone.utc)
        db.commit()
    # C3 fix: report the user's session existence AND streaming state
    # separately. The frontend uses session.status for button states and
    # keeps polling while a session exists (not only while streaming).
    session = _user_latest_session(db, user.id)
    latest = None
    if session is not None:
        row = db.execute(
            select(Telemetry)
            .where(Telemetry.session_id == session.id)
            .order_by(Telemetry.timestamp.desc())
            .limit(1)
        ).scalars().first()
        if row is not None:
            latest = {
                "timestamp": row.timestamp.isoformat(),
                "zone": row.zone,
                "latitude": row.latitude,
                "longitude": row.longitude,
                "altitude": row.altitude,
                "speed": row.speed,
                "heading": row.heading,
                "battery": row.battery,
                "flight_status": row.flight_status,
                "is_simulated": row.is_simulated,
            }
    return MonitoringStatusOut(
        active=simulator.is_active(session.id) if session else False,
        session=SessionOut.model_validate(session) if session else None,
        latest_telemetry=latest,
        simulation_label=settings.simulation_label,
    )
