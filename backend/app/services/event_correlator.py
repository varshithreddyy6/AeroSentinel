"""Deterministic event correlation engine.

Groups related observations over time into security events instead of
producing one incident per frame. Correlation state is persisted in the
database (open events are updated, not duplicated), so correlation survives
application restarts.

Correlation heuristics are deliberately conservative: two visually similar
vehicles are only linked as a *probable* repeated entry when they match on
colour + type within the configured time window, and the resulting event is
labelled ``probable`` rather than ``confirmed``.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.models import DetectedObject, Event, Frame


def _in_high_risk_window(ts: datetime) -> bool:
    """True when ``ts`` falls inside the configured high-risk window.

    F-03 fix: the window (e.g. 22:00-06:00) is expressed in the *property's
    local time*, so the comparison is done against the local clock, not UTC.
    Previously ``ts.hour`` (UTC, as emitted by the simulator) was compared
    directly, so a normal 10:11 Hyderabad observation (04:41 UTC) was falsely
    flagged as unusual-time activity.
    """
    start_s, end_s = (s.strip() for s in settings.high_risk_window.split("-"))
    sh, sm = map(int, start_s.split(":"))
    eh, em = map(int, end_s.split(":"))
    start_min = sh * 60 + sm
    end_min = eh * 60 + em
    # Convert the (UTC) timestamp to the property's local timezone.
    local_ts = _to_local(ts)
    cur = local_ts.hour * 60 + local_ts.minute
    if start_min <= end_min:
        return start_min <= cur < end_min
    # window wraps midnight
    return cur >= start_min or cur < end_min


def _as_utc(ts: datetime) -> datetime:
    """Normalize ORM timestamps to aware UTC for safe arithmetic.

    SQLite's ``DateTime`` columns deserialize as naive datetimes even when an
    aware UTC value was written. Treat naive stored values as UTC (the app's
    storage convention) so they can be compared with fresh aware timestamps.
    """
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def _to_local(ts: datetime) -> datetime:
    """Return ``ts`` rendered in the property's configured local timezone.

    Uses zoneinfo; falls back to UTC if the zone cannot be resolved so the
    rule never raises. Naive SQLite timestamps are interpreted as UTC.
    """
    utc_ts = _as_utc(ts)
    try:
        from zoneinfo import ZoneInfo

        return utc_ts.astimezone(ZoneInfo(settings.property_timezone))
    except Exception:
        return utc_ts


def _format_property_local(ts: datetime) -> str:
    """Human-readable timestamp in the property timezone, with offset/zone.

    Rule descriptions must not embed naive UTC timestamps beside a local-time
    window like ``22:00-06:00`` — that made alerts appear to fire outside the
    window for viewers in other timezones.
    """
    local = _to_local(ts)
    return f"{local.isoformat(timespec='seconds')} ({settings.property_timezone})"


def _recent_person_span(db: Session, session_id: str, location: str, ts: datetime) -> dict:
    """Return count/span of recent person observations at a location."""
    stmt = (
        select(Frame.timestamp)
        .join(DetectedObject, DetectedObject.frame_id == Frame.id)
        .where(
            Frame.session_id == session_id,
            Frame.location == location,
            DetectedObject.category == "person",
            Frame.timestamp <= ts,
        )
        .order_by(Frame.timestamp.desc())
        .limit(12)
    )
    stamps = [r[0] for r in db.execute(stmt).all()]
    if not stamps:
        return {"count": 0, "span_seconds": 0, "frame_ids": []}
    frame_ids = (
        select(Frame.id)
        .join(DetectedObject, DetectedObject.frame_id == Frame.id)
        .where(
            Frame.session_id == session_id,
            Frame.location == location,
            DetectedObject.category == "person",
            Frame.timestamp <= ts,
        )
        .order_by(Frame.timestamp.desc())
        .limit(12)
    )
    ids = [r[0] for r in db.execute(frame_ids).all()]
    normalized_stamps = [_as_utc(stamp) for stamp in stamps]
    span = (max(normalized_stamps) - min(normalized_stamps)).total_seconds()
    return {"count": len(stamps), "span_seconds": span, "frame_ids": ids}


def _recent_vehicle_observations(
    db: Session, session_id: str, description: str, ts: datetime, exclude_frame_id: str | None = None
) -> list[dict]:
    stmt = (
        select(Frame.id, Frame.timestamp, Frame.location)
        .join(DetectedObject, DetectedObject.frame_id == Frame.id)
        .where(
            Frame.session_id == session_id,
            DetectedObject.category == "vehicle",
            DetectedObject.description == description,
            Frame.timestamp <= ts,
        )
    )
    if exclude_frame_id:
        stmt = stmt.where(Frame.id != exclude_frame_id)
    stmt = stmt.order_by(Frame.timestamp.desc()).limit(10)
    rows = db.execute(stmt).all()
    return [{"frame_id": r[0], "timestamp": r[1], "location": r[2]} for r in rows]


def _open_event(db: Session, session_id: str, category: str, location: str) -> Event | None:
    stmt = (
        select(Event)
        .where(
            Event.session_id == session_id,
            Event.category == category,
            Event.location == location,
            Event.status == "open",
        )
        .order_by(Event.start_time.desc())
        .limit(1)
    )
    return db.execute(stmt).scalars().first()


class EventCorrelator:
    """Correlates frame observations into persistent security events."""

    def correlate_frame(
        self,
        db: Session,
        session_id: str,
        frame: Frame,
        objects: list[dict],
    ) -> list[Event]:
        """Evaluate one processed frame and persist any new/updated events."""
        created: list[Event] = []
        ts = frame.timestamp
        location = frame.location or ""
        restricted = settings.restricted_zone_set

        persons = [o for o in objects if o.get("category") == "person"]
        vehicles = [o for o in objects if o.get("category") == "vehicle"]

        # ---- Person-based rules --------------------------------------
        if persons:
            evidence_ids = [frame.id]

            # Restricted-zone presence.
            if location.lower() in restricted:
                ev = _open_event(db, session_id, "restricted_zone_entry", location)
                if ev is None:
                    ev = Event(
                        session_id=session_id,
                        category="restricted_zone_entry",
                        start_time=ts,
                        end_time=ts,
                        location=location,
                        description=(
                            f"Person detected inside restricted zone '{location}' "
                            f"at {_format_property_local(ts)}."
                        ),
                        severity="high",
                        evidence={"rule": "restricted_zone_presence", "frame_ids": evidence_ids},
                    )
                    db.add(ev)
                    db.commit()
                    created.append(ev)
                else:
                    ev.end_time = ts
                    ev.evidence.setdefault("frame_ids", [])
                    if frame.id not in ev.evidence["frame_ids"]:
                        ev.evidence["frame_ids"].append(frame.id)
                    db.commit()

            # Unusual time-window activity.
            if _in_high_risk_window(ts):
                ev = _open_event(db, session_id, "unusual_time_activity", location)
                if ev is None:
                    ev = Event(
                        session_id=session_id,
                        category="unusual_time_activity",
                        start_time=ts,
                        end_time=ts,
                        location=location,
                        description=(
                            f"Person detected in monitored zone '{location}' during the "
                            f"high-risk window ({settings.high_risk_window}) at {_format_property_local(ts)}."
                        ),
                        severity="medium",
                        evidence={"rule": "high_risk_window", "frame_ids": evidence_ids},
                    )
                    db.add(ev)
                    db.commit()
                    created.append(ev)

            # Loitering: person remains at the location across observations.
            span_info = _recent_person_span(db, session_id, location, ts)
            if span_info["count"] >= 2 and span_info["span_seconds"] >= settings.loitering_threshold_seconds:
                ev = _open_event(db, session_id, "loitering", location)
                if ev is None:
                    ev = Event(
                        session_id=session_id,
                        category="loitering",
                        start_time=ts - _seconds(span_info["span_seconds"]),
                        end_time=ts,
                        location=location,
                        description=(
                            f"Person remained near '{location}' for "
                            f"{int(span_info['span_seconds'])}s, exceeding the "
                            f"{settings.loitering_threshold_seconds}s loitering threshold."
                        ),
                        severity="high",
                        evidence={
                            "rule": "loitering_duration",
                            "threshold_seconds": settings.loitering_threshold_seconds,
                            "observations": span_info["count"],
                            "span_seconds": span_info["span_seconds"],
                            "frame_ids": span_info["frame_ids"],
                        },
                    )
                    db.add(ev)
                    db.commit()
                    created.append(ev)
                else:
                    ev.end_time = ts
                    ev.evidence["frame_ids"] = span_info["frame_ids"]
                    ev.evidence["observations"] = span_info["count"]
                    db.commit()

        # ---- Vehicle-based rules --------------------------------------
        for v in vehicles:
            desc = v.get("description", "vehicle")
            # C4 fix: persist the vehicle_detected event (was constructed but
            # never db.add()ed, so it was silently lost). Dedupe via
            # _open_event so a long video doesn't spawn one event per frame.
            ev = _open_event(db, session_id, "vehicle_detected", location)
            if ev is None:
                ev = Event(
                    session_id=session_id,
                    category="vehicle_detected",
                    start_time=ts,
                    end_time=ts,
                    location=location,
                    description=f"Vehicle observed: {desc} at '{location}'.",
                    severity="info",
                    evidence={"rule": "vehicle_detected", "frame_ids": [frame.id], "object": desc},
                )
                db.add(ev)
                db.commit()
                created.append(ev)
            else:
                ev.end_time = ts
                ev.evidence.setdefault("frame_ids", []).append(frame.id)
                if desc not in ev.evidence.get("objects", []):
                    ev.evidence.setdefault("objects", []).append(desc)
                db.commit()
            # Repeated-entry correlation (probable, not confirmed).
            prior = _recent_vehicle_observations(db, session_id, desc, ts, exclude_frame_id=frame.id)
            elapsed = (_as_utc(ts) - _as_utc(prior[0]["timestamp"])).total_seconds() if prior else None
            if prior and elapsed is not None and 0 <= elapsed <= settings.repeated_vehicle_window_minutes * 60:
                correlation_id = f"probable-vehicle-{uuid.uuid5(uuid.NAMESPACE_OID, desc + location).hex[:10]}"
                ev = _open_event(db, session_id, "repeated_vehicle_entry", location)
                if ev is None:
                    ev = Event(
                        session_id=session_id,
                        category="repeated_vehicle_entry",
                        start_time=prior[0]["timestamp"],
                        end_time=ts,
                        location=location,
                        description=(
                            f"Probable repeated entry: {desc} observed at '{location}' "
                            f"on {len(prior) + 1} occasions within "
                            f"{settings.repeated_vehicle_window_minutes} minutes. "
                            "Match is heuristic and labelled probable, not confirmed."
                        ),
                        severity="medium",
                        evidence={
                            "rule": "repeated_vehicle_appearance",
                            "correlation_id": correlation_id,
                            "probable": True,
                            "frame_ids": [f["frame_id"] for f in prior] + [frame.id],
                            "observations": [f["timestamp"].isoformat() for f in prior] + [ts.isoformat()],
                            "observation_timezone": "UTC",
                        },
                    )
                    db.add(ev)
                    db.commit()
                    created.append(ev)
                else:
                    ev.end_time = ts
                    ev.evidence["frame_ids"].append(frame.id)
                    db.commit()

        db.commit()
        return created


def _seconds(span: float):
    from datetime import timedelta

    return timedelta(seconds=span)
