"""Telemetry endpoints: list records and the latest reading.

C1 fix: all queries are scoped to the requesting user via their
monitoring sessions.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.db import get_db
from app.database.models import MonitoringSession, Telemetry, User
from app.schemas.domain import TelemetryQueryOut
from app.schemas.monitoring import TelemetryOut

router = APIRouter(prefix="/api/telemetry", tags=["telemetry"])


def _scope(stmt, user_id: str):
    return stmt.join(MonitoringSession, Telemetry.session_id == MonitoringSession.id).where(
        MonitoringSession.user_id == user_id
    )


@router.get("", response_model=TelemetryQueryOut)
def list_telemetry(
    session_id: str | None = None,
    limit: int = Query(default=50, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = _scope(select(Telemetry), user.id).order_by(Telemetry.timestamp.desc()).limit(limit)
    if session_id:
        stmt = stmt.where(Telemetry.session_id == session_id)
    rows = db.execute(stmt).scalars().all()
    results = [
        {
            "id": t.id,
            "session_id": t.session_id,
            "timestamp": t.timestamp.isoformat(),
            "latitude": t.latitude,
            "longitude": t.longitude,
            "zone": t.zone,
            "altitude": t.altitude,
            "speed": t.speed,
            "heading": t.heading,
            "battery": t.battery,
            "flight_status": t.flight_status,
            "is_simulated": t.is_simulated,
        }
        for t in rows
    ]
    return TelemetryQueryOut(results=results, count=len(results))


@router.get("/latest", response_model=TelemetryOut | None)
def latest_telemetry(
    session_id: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = _scope(select(Telemetry), user.id).order_by(Telemetry.timestamp.desc()).limit(1)
    if session_id:
        stmt = stmt.where(Telemetry.session_id == session_id)
    row = db.execute(stmt).scalars().first()
    if row is None:
        raise HTTPException(status_code=404, detail="No telemetry records found")
    return TelemetryOut.model_validate(row)
