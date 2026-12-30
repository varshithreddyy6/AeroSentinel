"""Alert listing, detail and acknowledgement endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import SEVERITIES
from app.core.deps import get_current_user
from app.database.db import get_db
from app.database.models import Alert, MonitoringSession, User
from app.schemas.domain import AcknowledgeResponse, AlertOut
from app.services.alert_engine import acknowledge_alert

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


def _validate_severity(severity: str | None) -> None:
    # m2: reject arbitrary severity strings with 422 instead of silently 200+empty.
    if severity is not None and severity not in SEVERITIES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid severity '{severity}'. Valid: {', '.join(sorted(SEVERITIES))}",
        )


def _scope(stmt, user_id: str):
    """Scope a query to the requesting user via their monitoring sessions (C1)."""
    return stmt.join(MonitoringSession, Alert.session_id == MonitoringSession.id).where(
        MonitoringSession.user_id == user_id
    )


@router.get("", response_model=list[AlertOut])
def list_alerts(
    session_id: str | None = None,
    category: str | None = None,
    severity: str | None = None,
    acknowledged: bool | None = None,
    limit: int = Query(default=50, le=200),
    offset: int = 0,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _validate_severity(severity)
    stmt = _scope(select(Alert), user.id).order_by(Alert.created_at.desc()).offset(offset).limit(limit)
    if session_id:
        stmt = stmt.where(Alert.session_id == session_id)
    if category:
        stmt = stmt.where(Alert.category == category)
    if severity:
        stmt = stmt.where(Alert.severity == severity)
    if acknowledged is not None:
        stmt = stmt.where(Alert.acknowledged == acknowledged)
    alerts = db.execute(stmt).scalars().all()
    return [AlertOut.model_validate(a) for a in alerts]


@router.get("/{alert_id}", response_model=AlertOut)
def get_alert(alert_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    alert = db.execute(
        _scope(select(Alert).where(Alert.id == alert_id), user.id)
    ).scalars().first()
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    return AlertOut.model_validate(alert)


@router.post("/{alert_id}/acknowledge", response_model=AcknowledgeResponse)
def acknowledge(alert_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    alert = db.execute(
        _scope(select(Alert).where(Alert.id == alert_id), user.id)
    ).scalars().first()
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    acknowledge_alert(db, alert_id)
    return AcknowledgeResponse(alert_id=alert.id, acknowledged=alert.acknowledged, message="Alert acknowledged")
