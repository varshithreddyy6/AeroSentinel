"""Rule-based alert engine.

Every alert is derived from a persisted event and its evidence; alerts are
never generated from hardcoded frontend data. Each event produces at most one
alert so repeated observations update the event rather than spamming alerts.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Alert, Event

# Event category -> (alert category, severity, default message template, recommended action).
# Informational categories (e.g. vehicle_detected, person presence without a
# rule violation) intentionally do NOT generate alerts - only rule-triggered
# security events do.
ALERT_RULES: dict[str, tuple[str, str, str, str]] = {
    "loitering": (
        "loitering",
        "high",
        "Loitering alert: {description}",
        "Dispatch security to the location and request identification.",
    ),
    "restricted_zone_entry": (
        "restricted_zone_entry",
        "high",
        "Restricted-zone alert: {description}",
        "Send patrol to the restricted zone and verify authorisation.",
    ),
    "unusual_time_activity": (
        "unusual_time_activity",
        "medium",
        "Unusual activity alert: {description}",
        "Review camera feed and determine if activity is authorised.",
    ),
    "repeated_vehicle_entry": (
        "repeated_vehicle_entry",
        "medium",
        "Repeated vehicle entry alert: {description}",
        "Check vehicle against known visitor list and log visit.",
    ),
    "drone_safety_low_battery": (
        "drone_safety",
        "medium",
        "Drone safety alert: {description}",
        "Initiate return-to-home sequence and land at dock.",
    ),
    "drone_safety_high_altitude": (
        "drone_safety",
        "high",
        "Drone safety alert: {description}",
        "Reduce altitude and verify flight controls.",
    ),
}

# Alert cooldown: suppress a new alert for the same rule+location within this
# window. One loitering episode raises one alert, not one per frame.
ALERT_COOLDOWN_MINUTES = 30


def create_alert_for_event(db: Session, event: Event) -> Alert | None:
    """Create the alert for an event, or refresh the existing alert's evidence.

    DATA-04 fix: when an event has already been correlated (evidence updated,
    end_time extended), the linked alert's evidence/message is refreshed to
    stay in sync — preserving the acknowledged state.

    Cooldown: if a non-acknowledged alert for the same rule + location exists
    within the cooldown window, the existing alert's evidence is refreshed
    instead of creating a new alert. This prevents alert spam for a single
    ongoing incident observed across multiple frames.
    """
    rule = ALERT_RULES.get(event.category)
    if rule is None:
        return None
    category, severity, template, recommended_action = rule

    # Cooldown check: find a recent non-acknowledged alert with the same
    # event rule, category, location and session within the cooldown window.
    # Use the evidence event time for both the alert timestamp and its
    # cooldown window, so historical demo records remain internally coherent.
    event_time = event.start_time
    if event_time.tzinfo is not None:
        event_time = event_time.astimezone(timezone.utc).replace(tzinfo=None)
    cooldown_cutoff = event_time - timedelta(minutes=ALERT_COOLDOWN_MINUTES)
    cooldown_match = None
    if event.location:
        cooldown_match = db.execute(
            select(Alert)
            .join(Event, Event.id == Alert.event_id)
            .where(
                Alert.category == category,
                Event.category == event.category,
                Alert.location == event.location,
                Alert.session_id == event.session_id,
                Alert.acknowledged.is_(False),
                Alert.created_at >= cooldown_cutoff,
            )
            .order_by(Alert.created_at.desc())
            .limit(1)
        ).scalars().first()

    # Existing alert for this specific event (event-level refresh).
    existing = db.execute(
        select(Alert)
        .where(Alert.event_id == event.id)
        .limit(1)
    ).scalars().first()

    target_alert = existing or cooldown_match
    if target_alert is not None:
        # Refresh evidence so the alert does not stay stale after the event
        # gains new observations. Acknowledgement state is preserved.
        target_alert.evidence = {
            "event_category": event.category,
            "severity": severity,
            "event_evidence": event.evidence,
            "event_start": event.start_time.isoformat(),
            "event_end": event.end_time.isoformat() if event.end_time else None,
            "recommended_action": recommended_action,
        }
        target_alert.message = template.format(description=event.description)
        db.commit()
        db.refresh(target_alert)
        return target_alert

    alert = Alert(
        event_id=event.id,
        session_id=event.session_id,
        category=category,
        severity=severity,
        location=event.location or "",
        message=template.format(description=event.description),
        evidence={
            "event_category": event.category,
            "severity": severity,
            "event_evidence": event.evidence,
            "event_start": event.start_time.isoformat(),
            "event_end": event.end_time.isoformat() if event.end_time else None,
            "recommended_action": recommended_action,
        },
        acknowledged=False,
        created_at=event_time,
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
