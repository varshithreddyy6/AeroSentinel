"""Rule-based alert engine.

Every alert is derived from a persisted event and its evidence; alerts are
never generated from hardcoded frontend data. Each event produces at most one
alert so repeated observations update the event rather than spamming alerts.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Alert, Event

# Event category -> (alert category, severity, default message template).
# Informational categories (e.g. vehicle_detected, person presence without a
# rule violation) intentionally do NOT generate alerts - only rule-triggered
# security events do.
ALERT_RULES: dict[str, tuple[str, str, str]] = {
    "loitering": ("loitering", "high", "Loitering alert: {description}"),
    "restricted_zone_entry": ("restricted_zone_entry", "high", "Restricted-zone alert: {description}"),
    "unusual_time_activity": ("unusual_time_activity", "medium", "Unusual activity alert: {description}"),
    "repeated_vehicle_entry": ("repeated_vehicle_entry", "medium", "Repeated vehicle entry alert: {description}"),
    "drone_safety_low_battery": ("drone_safety", "medium", "Drone safety alert: {description}"),
    "drone_safety_high_altitude": ("drone_safety", "high", "Drone safety alert: {description}"),
}


def create_alert_for_event(db: Session, event: Event) -> Alert | None:
    """Create the alert for an event, unless one already exists for it."""
    existing = db.execute(
        select(Alert)
        .where(Alert.event_id == event.id)
        .limit(1)
    ).scalars().first()
    if existing is not None:
        return None
    rule = ALERT_RULES.get(event.category)
    if rule is None:
        return None
    category, severity, template = rule
    alert = Alert(
        event_id=event.id,
        session_id=event.session_id,
        category=category,
        severity=severity,
        message=template.format(description=event.description),
        evidence={
            "event_category": event.category,
            "severity": severity,
            "event_evidence": event.evidence,
            "event_start": event.start_time.isoformat(),
            "event_end": event.end_time.isoformat() if event.end_time else None,
        },
        acknowledged=False,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


def acknowledge_alert(db: Session, alert_id: str) -> Alert | None:
    stmt = select(Alert).where(Alert.id == alert_id)
    alert = db.execute(stmt).scalars().first()
    if alert is None:
        return None
    alert.acknowledged = True
    alert.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    return alert
