"""Tool definitions for the AI Security Analyst agent.

Every tool reads from the database - the agent never fabricates historical
observations. Tools are exposed to an LLM via a JSON schema and can also be
invoked directly by the deterministic planner fallback.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Alert, DetectedObject, Event, Frame, Telemetry
from app.database.init_db import FTS_TABLE
from app.services.context_manager import session_context
from app.services.video_summarizer import summarize_session


def _frame_summary(f: Frame) -> dict:
    return {
        "frame_id": f.id,
        "timestamp": f.timestamp.isoformat(),
        "caption": f.caption[:200],
        "location": f.location,
        "objects": [
            {"category": o.category, "description": o.description} for o in f.objects
        ],
    }


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def search_frames(
    db: Session,
    query: str = "",
    session_id: str | None = None,
    object_type: str | None = None,
    object_description: str | None = None,
    location: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    limit: int = 10,
) -> dict:
    """Search indexed frames by description (FTS5) and structured filters."""
    stmt = select(Frame)
    count_stmt = select(Frame.id)
    filters = []
    if session_id:
        filters.append(Frame.session_id == session_id)
    if object_type:
        filters.append(DetectedObject.category == object_type)
    if location:
        filters.append(Frame.location == location)
    start = _parse_dt(start_time)
    end = _parse_dt(end_time)
    if start:
        filters.append(Frame.timestamp >= start)
    if end:
        filters.append(Frame.timestamp <= end)

    query = (query or "").strip()
    results: list[dict] = []
    match_type = "structured"
    score = None

    if filters or object_description:
        if object_description:
            filters.append(DetectedObject.description.ilike(f"%{object_description}%"))
        stmt = stmt.join(DetectedObject, DetectedObject.frame_id == Frame.id, isouter=not object_type)
        count_stmt = count_stmt.join(DetectedObject, DetectedObject.frame_id == Frame.id) if object_type or object_description else count_stmt
        for f in filters:
            stmt = stmt.where(f)
            count_stmt = count_stmt.where(f)
        stmt = stmt.order_by(Frame.timestamp.desc()).limit(limit)
        frames = db.execute(stmt).scalars().all()
        results = [_frame_summary(f) for f in frames]

    if query:
        # FTS5 search across caption + object descriptions + location.
        try:
            from sqlalchemy import text

            fts_sql = (
                f"SELECT f.id FROM {FTS_TABLE} ft "
                f"JOIN frames f ON ft.rowid = f.rowid "
                f"WHERE {FTS_TABLE} MATCH :q"
            )
            params: dict[str, Any] = {"q": query}
            extra = []
            if session_id:
                extra.append("f.session_id = :session_id")
                params["session_id"] = session_id
            if location:
                extra.append("f.location = :location")
                params["location"] = location
            if start:
                extra.append("f.timestamp >= :start")
                params["start"] = start.isoformat(sep=" ")
            if end:
                extra.append("f.timestamp <= :end")
                params["end"] = end.isoformat(sep=" ")
            if extra:
                fts_sql += " AND " + " AND ".join(extra)
            fts_sql += " ORDER BY rank LIMIT :lim"
            params["lim"] = limit
            ids = [r[0] for r in db.execute(text(fts_sql), params).all()]
            fts_frames = [f for f in db.execute(select(Frame).where(Frame.id.in_(ids))).scalars().all()]
            if fts_frames:
                results = [_frame_summary(f) for f in fts_frames]
                match_type = "fts"
                score = float(len(fts_frames))
        except Exception:
            # Fallback: LIKE search if FTS is unavailable.
            like = select(Frame).where(Frame.caption.ilike(f"%{query}%"))
            for f in filters:
                like = like.where(f)
            like = like.order_by(Frame.timestamp.desc()).limit(limit)
            frames = db.execute(like).scalars().all()
            results = [_frame_summary(f) for f in frames]
            match_type = "like-fallback"

    return {"results": results, "count": len(results), "match_type": match_type, "score": score}


def get_events(db: Session, session_id: str | None = None, category: str | None = None, limit: int = 20) -> dict:
    stmt = select(Event)
    if session_id:
        stmt = stmt.where(Event.session_id == session_id)
    if category:
        stmt = stmt.where(Event.category == category)
    stmt = stmt.order_by(Event.start_time.desc()).limit(limit)
    events = db.execute(stmt).scalars().all()
    return {
        "results": [
            {
                "event_id": e.id,
                "category": e.category,
                "severity": e.severity,
                "location": e.location,
                "start_time": e.start_time.isoformat(),
                "end_time": e.end_time.isoformat() if e.end_time else None,
                "description": e.description,
            }
            for e in events
        ],
        "count": len(events),
    }


def get_alerts(db: Session, session_id: str | None = None, acknowledged: bool | None = None, limit: int = 20) -> dict:
    stmt = select(Alert)
    if session_id:
        stmt = stmt.where(Alert.session_id == session_id)
    if acknowledged is not None:
        stmt = stmt.where(Alert.acknowledged == acknowledged)
    stmt = stmt.order_by(Alert.created_at.desc()).limit(limit)
    alerts = db.execute(stmt).scalars().all()
    return {
        "results": [
            {
                "alert_id": a.id,
                "category": a.category,
                "severity": a.severity,
                "message": a.message,
                "acknowledged": a.acknowledged,
                "created_at": a.created_at.isoformat(),
                "event_id": a.event_id,
            }
            for a in alerts
        ],
        "count": len(alerts),
    }


def query_telemetry(db: Session, session_id: str | None = None, limit: int = 10) -> dict:
    stmt = select(Telemetry)
    if session_id:
        stmt = stmt.where(Telemetry.session_id == session_id)
    stmt = stmt.order_by(Telemetry.timestamp.desc()).limit(limit)
    rows = db.execute(stmt).scalars().all()
    return {
        "results": [
            {
                "timestamp": t.timestamp.isoformat(),
                "zone": t.zone,
                "altitude_m": t.altitude,
                "speed_mps": t.speed,
                "heading_deg": t.heading,
                "battery_pct": t.battery,
                "flight_status": t.flight_status,
                "is_simulated": t.is_simulated,
            }
            for t in rows
        ],
        "count": len(rows),
    }


def get_session_context(db: Session, session_id: str) -> dict:
    ctx = session_context(db, session_id)
    return {"context": ctx, "count": 1}


def summarize_session_tool(db: Session, session_id: str) -> dict:
    summary = summarize_session(db, session_id)
    return {"summary": summary, "count": 1}


def get_object_observations(
    db: Session, session_id: str | None = None, object_type: str | None = None, limit: int = 12
) -> dict:
    stmt = (
        select(DetectedObject.category, DetectedObject.description, DetectedObject.attributes)
        .join(Frame, Frame.id == DetectedObject.frame_id)
    )
    if session_id:
        stmt = stmt.where(Frame.session_id == session_id)
    if object_type:
        stmt = stmt.where(DetectedObject.category == object_type)
    stmt = stmt.order_by(Frame.timestamp.desc()).limit(limit)
    rows = db.execute(stmt).all()
    return {
        "results": [
            {"category": c, "description": d, "attributes": a} for c, d, a in rows
        ],
        "count": len(rows),
    }


def count_objects(db: Session, object_type: str, session_id: str | None = None) -> dict:
    stmt = select(DetectedObject.id).join(Frame, Frame.id == DetectedObject.frame_id)
    if session_id:
        stmt = stmt.where(Frame.session_id == session_id)
    stmt = stmt.where(DetectedObject.category == object_type)
    n = len(db.execute(stmt).all())
    return {"object_type": object_type, "count": n}


TOOL_FUNCTIONS = {
    "search_frames": search_frames,
    "get_events": get_events,
    "get_alerts": get_alerts,
    "query_telemetry": query_telemetry,
    "get_session_context": get_session_context,
    "summarize_session": summarize_session_tool,
    "get_object_observations": get_object_observations,
    "count_objects": count_objects,
}

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "search_frames",
            "description": "Search indexed video frames by text description (FTS) and filters (object type, location, time range).",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Free-text search over captions, object descriptions and location."},
                    "session_id": {"type": "string"},
                    "object_type": {"type": "string", "description": "e.g. vehicle, person"},
                    "object_description": {"type": "string", "description": "e.g. blue truck"},
                    "location": {"type": "string", "description": "e.g. main_gate"},
                    "start_time": {"type": "string", "description": "ISO timestamp"},
                    "end_time": {"type": "string", "description": "ISO timestamp"},
                    "limit": {"type": "integer", "default": 10},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_events",
            "description": "Retrieve security events, optionally filtered by session and category.",
            "parameters": {
                "type": "object",
                "properties": {
                    "session_id": {"type": "string"},
                    "category": {"type": "string", "description": "e.g. loitering, repeated_vehicle_entry, drone_safety_low_battery"},
                    "limit": {"type": "integer", "default": 20},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_alerts",
            "description": "Retrieve security alerts, optionally filtered by session and acknowledgement status.",
            "parameters": {
                "type": "object",
                "properties": {
                    "session_id": {"type": "string"},
                    "acknowledged": {"type": "boolean"},
                    "limit": {"type": "integer", "default": 20},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_telemetry",
            "description": "Retrieve drone telemetry records (altitude, battery, zone, speed, heading).",
            "parameters": {
                "type": "object",
                "properties": {
                    "session_id": {"type": "string"},
                    "limit": {"type": "integer", "default": 10},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_session_context",
            "description": "Retrieve a bounded summary of a monitoring session: recent frames, events, alerts, object observations and telemetry.",
            "parameters": {
                "type": "object",
                "properties": {"session_id": {"type": "string"}},
                "required": ["session_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "summarize_session",
            "description": "Generate a summary of a monitoring session from stored events and observations.",
            "parameters": {
                "type": "object",
                "properties": {"session_id": {"type": "string"}},
                "required": ["session_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_object_observations",
            "description": "Retrieve detected object observations (category, description, attributes).",
            "parameters": {
                "type": "object",
                "properties": {
                    "session_id": {"type": "string"},
                    "object_type": {"type": "string"},
                    "limit": {"type": "integer", "default": 12},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "count_objects",
            "description": "Count how many observations of a given object type were recorded.",
            "parameters": {
                "type": "object",
                "properties": {
                    "object_type": {"type": "string", "description": "e.g. vehicle, person"},
                    "session_id": {"type": "string"},
                },
                "required": ["object_type"],
            },
        },
    },
]
