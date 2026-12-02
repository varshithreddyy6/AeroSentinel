"""Telemetry ingestion, validation and drone-safety event detection."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.models import Event
from app.models.telemetry_helpers import record_telemetry
from app.services.alert_engine import create_alert_for_event


class TelemetryValidationError(ValueError):
    """Raised when telemetry values are missing or out of range."""


def validate_telemetry(record: dict) -> dict:
    """Validate a telemetry record; raise TelemetryValidationError on problems."""
    required = ["latitude", "longitude", "altitude", "speed", "heading", "battery"]
    for field in required:
        if field not in record:
            raise TelemetryValidationError(f"Missing telemetry field: {field}")
    try:
        lat = float(record["latitude"])
        lon = float(record["longitude"])
        alt = float(record["altitude"])
        speed = float(record["speed"])
        heading = float(record["heading"])
        battery = float(record["battery"])
    except (TypeError, ValueError) as exc:
        raise TelemetryValidationError(f"Non-numeric telemetry value: {exc}") from exc

    if not (-90.0 <= lat <= 90.0):
        raise TelemetryValidationError("latitude must be within [-90, 90]")
    if not (-180.0 <= lon <= 180.0):
        raise TelemetryValidationError("longitude must be within [-180, 180]")
    if alt < 0 or alt > 1000:
        raise TelemetryValidationError("altitude out of plausible range [0, 1000] m")
    if speed < 0 or speed > 200:
        raise TelemetryValidationError("speed out of plausible range [0, 200] m/s")
    if not (0 <= heading <= 360):
        raise TelemetryValidationError("heading must be within [0, 360] degrees")
    if not (0 <= battery <= 100):
        raise TelemetryValidationError("battery must be within [0, 100] %")

    record["latitude"], record["longitude"], record["altitude"] = lat, lon, alt
    record["speed"], record["heading"], record["battery"] = speed, heading, battery
    return record


def ingest_telemetry(db: Session, record: dict) -> dict:
    """Validate, persist and safety-evaluate one telemetry record."""
    record = validate_telemetry(record)
    record.setdefault("timestamp", datetime.now(timezone.utc))
    record.setdefault("is_simulated", True)
    row = record_telemetry(db, record)
    events = evaluate_safety(db, row)
    return {"telemetry": {c: getattr(row, c) for c in
                         ("id", "session_id", "timestamp", "zone", "altitude", "battery")},
            "events": [e.id for e in events]}


def evaluate_safety(db: Session, telemetry_row) -> list[Event]:
    """Create or update drone-safety events from a telemetry record."""
    created: list[Event] = []
    session_id = telemetry_row.session_id
    ts = telemetry_row.timestamp

    if telemetry_row.battery <= settings.low_battery_threshold_pct:
        ev = _open_safety_event(db, session_id, "drone_safety_low_battery", ts)
        if ev is None:
            ev = Event(
                session_id=session_id,
                category="drone_safety_low_battery",
                start_time=ts,
                end_time=ts,
                location=telemetry_row.zone,
                description=(
                    f"Drone battery at {telemetry_row.battery}% is below the "
                    f"{settings.low_battery_threshold_pct}% threshold."
                ),
                severity="medium",
                evidence={"rule": "low_battery", "battery": telemetry_row.battery},
            )
            db.add(ev)
            db.commit()
            created.append(ev)
        create_alert_for_event(db, ev)

    if telemetry_row.altitude > settings.max_drone_altitude_m:
        ev = _open_safety_event(db, session_id, "drone_safety_high_altitude", ts)
        if ev is None:
            ev = Event(
                session_id=session_id,
                category="drone_safety_high_altitude",
                start_time=ts,
                end_time=ts,
                location=telemetry_row.zone,
                description=(
                    f"Drone altitude {telemetry_row.altitude}m exceeds the "
                    f"{settings.max_drone_altitude_m}m limit."
                ),
                severity="high",
                evidence={"rule": "max_altitude", "altitude": telemetry_row.altitude},
            )
            db.add(ev)
            db.commit()
            created.append(ev)
        create_alert_for_event(db, ev)

    return created


def _open_safety_event(db: Session, session_id: str, category: str, ts: datetime) -> Event | None:
    stmt = (
        select(Event)
        .where(
            Event.session_id == session_id,
            Event.category == category,
            Event.status == "open",
        )
        .order_by(Event.start_time.desc())
        .limit(1)
    )
    return db.execute(stmt).scalars().first()
