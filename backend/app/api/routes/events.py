"""Event listing, detail and contextual summary endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.db import get_db
from app.database.models import Event, User
from app.schemas.domain import EventOut
from app.services.event_summary import summarize_event

router = APIRouter(prefix="/api/events", tags=["events"])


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
    stmt = select(Event).order_by(Event.start_time.desc()).offset(offset).limit(limit)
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
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return EventOut.model_validate(event)


@router.get("/{event_id}/summary")
def event_summary(event_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    summary = summarize_event(db, event_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return summary
