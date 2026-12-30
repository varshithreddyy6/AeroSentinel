"""Video / session summarization.

Summaries are generated from stored events and observations - never from
generic templates disconnected from the data. When an LLM is configured the
factual summary is passed for a rephrase, but all facts (counts, categories,
timestamps) originate from database records.
"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.models import Alert, Event, Frame, MonitoringSession, Telemetry

logger = logging.getLogger(__name__)


def summarize_session(db: Session, session_id: str, user_id: str | None = None) -> dict:
    """Build a factual summary of a monitoring session from stored records.

    H3 fix: raise ValueError if the session does not exist (or is not owned by
    ``user_id``), so callers can return 404 instead of fabricating a summary.
    """
    session = db.get(MonitoringSession, session_id)
    if session is None:
        raise ValueError("Session not found")
    if user_id is not None and session.user_id != user_id:
        raise ValueError("Session not found")

    frames_total = db.execute(
        select(func.count(Frame.id)).where(Frame.session_id == session_id)
    ).scalar_one()

    events = db.execute(
        select(Event)
        .where(Event.session_id == session_id)
        .order_by(Event.start_time)
        .limit(50)
    ).scalars().all()

    alerts = db.execute(
        select(Alert)
        .where(Alert.session_id == session_id)
        .order_by(Alert.created_at)
        .limit(50)
    ).scalars().all()

    telemetry = db.execute(
        select(func.min(Telemetry.battery), func.max(Telemetry.altitude)).where(
            Telemetry.session_id == session_id
        )
    ).one()

    by_category: dict[str, int] = {}
    for e in events:
        by_category[e.category] = by_category.get(e.category, 0) + 1

    parts: list[str] = []
    if frames_total:
        parts.append(f"{frames_total} frames were processed and indexed.")

    vehicle_entries = by_category.get("repeated_vehicle_entry", 0)
    vehicle_det = by_category.get("vehicle_detected", 0)
    if vehicle_det:
        parts.append(f"{vehicle_det} vehicle observation(s) were recorded, with {vehicle_entries} probable repeated-entry correlation(s).")

    loitering = by_category.get("loitering", 0)
    if loitering:
        parts.append(f"{loitering} loitering incident(s) were identified from correlated person observations.")

    restricted = by_category.get("restricted_zone_entry", 0)
    if restricted:
        parts.append(f"{restricted} restricted-zone entry event(s) were recorded.")

    unusual = by_category.get("unusual_time_activity", 0)
    if unusual:
        parts.append(f"{unusual} unusual time-window activity event(s) were recorded.")

    if alerts:
        parts.append(
            f"{len(alerts)} alert(s) were generated across severities "
            f"({', '.join(sorted({a.severity for a in alerts}))})."
        )
    else:
        # H3: an empty (but existing) session should not produce a confident
        # security conclusion — distinguish "no data" from "no alerts".
        if frames_total == 0 and not events:
            parts.append("No data has been processed for this session yet.")
        else:
            parts.append("No security alerts were generated.")

    if telemetry[0] is not None:
        parts.append(
            f"Telemetry covered {telemetry[1]}m maximum altitude and "
            f"{telemetry[0]}% minimum battery."
        )

    factual = " ".join(parts)
    generator = "deterministic-rules"

    if settings.llm_api_key:
        rephrased = _llm_rephrase(factual, events, alerts)
        if rephrased:
            factual = rephrased
            generator = f"llm-refined ({settings.llm_model})"

    return {
        "session_id": session_id,
        "summary": factual,
        "generator": generator,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "evidence": {
            "frames_processed": frames_total,
            "event_counts": by_category,
            "alert_count": len(alerts),
            "min_battery_pct": telemetry[0],
            "max_altitude_m": telemetry[1],
        },
    }


def _llm_rephrase(factual: str, events, alerts) -> str | None:
    prompt = (
        "You are a security monitoring analyst. Rewrite the following session "
        "summary to be concise and professional, keeping every fact (numbers, "
        "categories, timestamps) identical. Do not add facts.\n\n"
        f"Summary: {factual}"
    )
    payload = {
        "model": settings.llm_model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
    }
    req = urllib.request.Request(
        f"{settings.llm_base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.llm_api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()
    except (urllib.error.URLError, KeyError, ValueError, IndexError) as exc:
        logger.warning("LLM rephrase failed, using factual summary: %s", exc)
        return None
