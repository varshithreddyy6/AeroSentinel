"""Contextual event summaries.

Generates an interpretive narrative for a security event from its stored
evidence. When an LLM is configured the factual evidence is passed for a
rephrase; otherwise a deterministic template is used. The generator label is
always returned so the origin of the text is explicit.
"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.models import Alert, Event, Frame

logger = logging.getLogger(__name__)


def summarize_event(db: Session, event_id: str) -> dict | None:
    event = db.execute(select(Event).where(Event.id == event_id)).scalars().first()
    if event is None:
        return None

    frames = (
        select(Frame)
        .where(Frame.id.in_(event.evidence.get("frame_ids", []) or []))
        .order_by(Frame.timestamp)
    )
    frame_rows = db.execute(frames).scalars().all()
    alerts = db.execute(select(Alert).where(Alert.event_id == event.id)).scalars().all()

    observations = []
    for f in frame_rows:
        caption = (f.caption or "")[:120]
        observations.append(
            {
                "frame_id": f.id,
                "timestamp": f.timestamp.isoformat(),
                "caption": caption,
                "objects": [
                    {"category": o.category, "description": o.description} for o in f.objects
                ],
            }
        )

    factual = _template_summary(event, observations, alerts)
    generator = "deterministic-rules"

    if settings.llm_api_key:
        rephrased = _llm_rephrase(event, factual)
        if rephrased:
            factual = rephrased
            generator = f"llm-refined ({settings.llm_model})"

    return {
        "event_id": event.id,
        "category": event.category,
        "summary": factual,
        "generator": generator,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "evidence": {
            "description": event.description,
            "severity": event.severity,
            "location": event.location,
            "start_time": event.start_time.isoformat(),
            "end_time": event.end_time.isoformat() if event.end_time else None,
            "frame_count": len(observations),
            "alerts": [
                {"id": a.id, "severity": a.severity, "acknowledged": a.acknowledged}
                for a in alerts
            ],
        },
    }


def _template_summary(event: Event, observations: list[dict], alerts: list[Alert]) -> str:
    parts = [f"A {event.category} event was recorded at '{event.location}'."]
    parts.append(f"It was classified with {event.severity} severity.")
    if observations:
        first = observations[0]
        last = observations[-1]
        parts.append(
            f"The event is supported by {len(observations)} indexed frame observation(s), "
            f"first at {first['timestamp']} and last at {last['timestamp']}."
        )
        if observations[0].get("objects"):
            objs = sorted({o["description"] for o in observations[0]["objects"]})
            parts.append(f"Observed objects: {', '.join(objs)}.")
    if alerts:
        parts.append(
            f"{len(alerts)} alert(s) were generated from this event "
            f"({', '.join(a.severity for a in alerts)})."
        )
    if event.evidence.get("probable"):
        parts.append(
            "The correlation behind this event is heuristic and should be treated as probable, "
            "not confirmed."
        )
    return " ".join(parts)


def _llm_rephrase(event: Event, factual: str) -> str | None:
    prompt = (
        "You are a security monitoring analyst. Rewrite the following event summary to be "
        "concise and professional, keeping every fact identical. Do not add facts.\n\n"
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
        logger.warning("LLM event rephrase failed: %s", exc)
        return None
