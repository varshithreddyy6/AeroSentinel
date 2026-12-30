"""Event listing, detail and contextual summary endpoints.

C1 fix: all queries are scoped to the requesting user via their
monitoring sessions.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import EVENT_CATEGORIES, SEVERITIES
from app.core.deps import get_current_user
from app.database.db import get_db
from app.database.models import Event, MonitoringSession, User
from app.schemas.domain import EventOut
from app.services.event_summary import summarize_event

router = APIRouter(prefix="/api/events", tags=["events"])


def _scope(stmt, user_id: str):
    return stmt.join(MonitoringSession, Event.session_id == MonitoringSession.id).where(
        MonitoringSession.user_id == user_id
    )


def _validate_filters(category: str | None, severity: str | None) -> None:
    # m2: reject arbitrary category/severity strings with 422.
    if category is not None and category not in EVENT_CATEGORIES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid category '{category}'. Valid: {', '.join(sorted(EVENT_CATEGORIES))}",
        )
    if severity is not None and severity not in SEVERITIES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid severity '{severity}'. Valid: {', '.join(sorted(SEVERITIES))}",
        )


@router.get("", response_model=list[EventOut])
def list_events(
    session_id: str | None = None,
    category: str | None = None,
    severity: str | None = None,
    limit: int = Query(default=50, le=200),
    offset: int = 0,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _validate_filters(category, severity)
    stmt = _scope(select(Event), user.id).order_by(Event.start_time.desc()).offset(offset).limit(limit)
    if session_id:
        stmt = stmt.where(Event.session_id == session_id)
    if category:
        stmt = stmt.where(Event.category == category)
    if severity:
        stmt = stmt.where(Event.severity == severity)
    events = db.execute(stmt).scalars().all()
    return [EventOut.model_validate(e) for e in events]


@router.get("/{event_id}", response_model=EventOut)
def get_event(event_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    event = db.execute(
        _scope(select(Event).where(Event.id == event_id), user.id)
    ).scalars().first()
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return EventOut.model_validate(event)


@router.get("/{event_id}/summary")
def event_summary(event_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    event = db.execute(
        _scope(select(Event).where(Event.id == event_id), user.id)
    ).scalars().first()
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    summary = summarize_event(db, event_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return summary
