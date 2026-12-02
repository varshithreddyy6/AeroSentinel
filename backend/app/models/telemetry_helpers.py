"""Small helper functions that operate on ORM models."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.database.models import Telemetry


def record_telemetry(db: Session, record: dict) -> Telemetry:
    """Insert a telemetry record dict into the database."""
    row = Telemetry(
        id=record["id"],
        session_id=record["session_id"],
        timestamp=record["timestamp"],
        latitude=record["latitude"],
        longitude=record["longitude"],
        zone=record["zone"],
        altitude=record["altitude"],
        speed=record["speed"],
        heading=record["heading"],
        battery=record["battery"],
        flight_status=record["flight_status"],
        is_simulated=record.get("is_simulated", True),
    )
    db.add(row)
    db.commit()
    return row
