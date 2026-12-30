"""Deterministic demonstration scenarios.

Each scenario defines a list of *simulated* frame observations (captions and
detected objects) that are written to the database with the provider labelled
``simulated``. This is explicitly NOT VLM output - it is a scripted fixture so
that event correlation, alerting and indexing can be demonstrated
reproducibly without a physical drone or a vision API.

F-03 fix: scenario timestamps are anchored to a *fixed* local time (in the
property's configured timezone) rather than ``datetime.now()``. This makes the
normal-activity fixture deterministically produce zero alerts (its observations
fall in daytime, outside the high-risk window) regardless of when the scenario
is run, and the midnight-loitering fixture deterministically lands inside the
high-risk window. Behaviour is therefore reproducible across timezones and
run times.

Scenarios:
  A normal_activity      - routine vehicle + person, no alerts.
  B repeated_vehicle     - blue pickup observed twice -> repeated-entry event.
  C midnight_loitering   - person at main gate across time -> loitering alert.
  D drone_safety         - low battery telemetry -> safety alert.
  E restricted_zone      - object in restricted zone -> alert.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.config import settings


def _local_base(hour: int, minute: int = 0, day_offset: int = 0) -> datetime:
    """Return a fixed UTC instant corresponding to ``hour:minute`` local time.

    The anchor is computed from a fixed epoch date so the local wall-clock time
    is deterministic; ``day_offset`` shifts the anchor day for scenarios that
    need a distinct day without changing the local hour.
    """
    try:
        from zoneinfo import ZoneInfo

        tz = ZoneInfo(settings.property_timezone)
    except Exception:
        tz = timezone.utc
    # Fixed reference date; only the hour/minute/day matter for the rules.
    ref = datetime(2026, 1, 1, hour, minute, tzinfo=tz) + timedelta(days=day_offset)
    return ref.astimezone(timezone.utc)


# Fixed anchors in the property's local time. Deterministic across runs.
_NORMAL_BASE = _local_base(10, 0)          # daytime -> outside high-risk window
_REPEAT_BASE = _local_base(11, 0)
_MIDNIGHT_BASE = _local_base(0, 5)         # 00:05 local -> inside high-risk window
_RESTRICTED_BASE = _local_base(12, 0)
_SAFETY_BASE = _local_base(13, 0)


def scenario_base_near_anchor(scenario_key: str, anchor: datetime) -> datetime:
    """Move a fixed scenario's local time-of-day near an anchor timestamp.

    The standalone scenario endpoint retains its fixed 2026 anchor for
    deterministic rule evaluation. When a scenario is deliberately loaded
    into an existing monitoring session, its scripted clock is shifted to the
    nearest occurrence of its fixed local time-of-day so Mission Control does
    not combine January fixture timestamps with a current timeline months later.
    """
    if scenario_key not in _SCENARIO_BASE:
        raise KeyError(f"Unknown scenario: {scenario_key}")
    try:
        from zoneinfo import ZoneInfo

        tz = ZoneInfo(settings.property_timezone)
    except Exception:
        tz = timezone.utc

    if anchor.tzinfo is None:
        # Database DateTime values from SQLite are naive UTC.
        anchor = anchor.replace(tzinfo=timezone.utc)
    local_anchor = anchor.astimezone(tz)
    local_template = _SCENARIO_BASE[scenario_key].astimezone(tz)
    same_day_base = datetime(
        local_anchor.year,
        local_anchor.month,
        local_anchor.day,
        local_template.hour,
        local_template.minute,
        local_template.second,
        local_template.microsecond,
        tzinfo=tz,
    )
    # Pick the closest occurrence of that wall-clock time. This keeps a
    # midnight fixture loaded at 23:00 within about an hour, not nearly a day.
    local_base = min(
        (same_day_base - timedelta(days=1), same_day_base, same_day_base + timedelta(days=1)),
        key=lambda candidate: abs((candidate - local_anchor).total_seconds()),
    )
    return local_base.astimezone(timezone.utc)


def _t(base: datetime, minutes: float) -> datetime:
    return base + timedelta(minutes=minutes)


SCENARIOS: dict[str, dict] = {
    "normal_activity": {
        "name": "Scenario A - Normal property activity",
        "description": (
            "A vehicle enters the property and a person walks through a "
            "monitored area. No security alert is generated."
        ),
        "zone": "parking_area",
        "altitude": 55.0,
        "frames": [
            {
                "minutes": 0,
                "caption": "A white sedan is parked in the parking area near the property entrance.",
                "location": "parking_area",
                "objects": [
                    {"category": "vehicle", "description": "white sedan", "attributes": {"color": "white", "type": "sedan"}, "confidence": None},
                ],
            },
            {
                "minutes": 2,
                "caption": "A person is walking across the parking area toward the building.",
                "location": "parking_area",
                "objects": [
                    {"category": "person", "description": "person walking", "attributes": {"activity": "walking"}, "confidence": None},
                ],
            },
            {
                "minutes": 4,
                "caption": "The parking area is calm; no unusual activity is observed.",
                "location": "parking_area",
                "objects": [],
            },
        ],
    },
    "repeated_vehicle": {
        "name": "Scenario B - Repeated vehicle entry",
        "description": (
            "A blue pickup truck is observed near the main gate, appears again "
            "later, and the system correlates the observations into a probable "
            "repeated-entry event (labelled probable, not confirmed)."
        ),
        "zone": "main_gate",
        "altitude": 45.0,
        "frames": [
            {
                "minutes": 0,
                "caption": "A blue pickup truck is stopped near the main gate of the property.",
                "location": "main_gate",
                "objects": [
                    {"category": "vehicle", "description": "blue pickup truck", "attributes": {"color": "blue", "type": "pickup truck"}, "confidence": None},
                ],
            },
            {
                "minutes": 10,
                "caption": "The blue pickup truck is no longer visible at the main gate.",
                "location": "main_gate",
                "objects": [],
            },
            {
                "minutes": 25,
                "caption": "A blue pickup truck is observed again near the main gate, entering the property.",
                "location": "main_gate",
                "objects": [
                    {"category": "vehicle", "description": "blue pickup truck", "attributes": {"color": "blue", "type": "pickup truck"}, "confidence": None},
                ],
            },
        ],
    },
    "midnight_loitering": {
        "name": "Scenario C - Midnight loitering",
        "description": (
            "A person appears near the main gate at midnight and remains there "
            "across multiple observations, exceeding the loitering threshold and "
            "producing a loitering alert."
        ),
        "zone": "main_gate",
        "altitude": 45.0,
        "frames": [
            {
                "minutes": 0,
                "caption": "A person is standing near the main gate at night.",
                "location": "main_gate",
                "objects": [
                    {"category": "person", "description": "person standing near gate", "attributes": {"activity": "standing"}, "confidence": None},
                ],
            },
            {
                "minutes": 1,
                "caption": "The person remains standing near the main gate.",
                "location": "main_gate",
                "objects": [
                    {"category": "person", "description": "person standing near gate", "attributes": {"activity": "standing"}, "confidence": None},
                ],
            },
            {
                "minutes": 2,
                "caption": "The same person is still present at the main gate.",
                "location": "main_gate",
                "objects": [
                    {"category": "person", "description": "person standing near gate", "attributes": {"activity": "standing"}, "confidence": None},
                ],
            },
            {
                "minutes": 3,
                "caption": "The person continues to loiter at the main gate.",
                "location": "main_gate",
                "objects": [
                    {"category": "person", "description": "person standing near gate", "attributes": {"activity": "standing"}, "confidence": None},
                ],
            },
        ],
    },
    "restricted_zone": {
        "name": "Scenario E - Restricted-zone activity",
        "description": (
            "An object is detected inside a configured restricted zone (garage) "
            "and the event is recorded with an alert."
        ),
        "zone": "garage",
        "altitude": 40.0,
        "frames": [
            {
                "minutes": 0,
                "caption": "A person is detected inside the restricted garage area.",
                "location": "garage",
                "objects": [
                    {"category": "person", "description": "person inside restricted garage", "attributes": {"activity": "present"}, "confidence": None},
                ],
            },
        ],
    },
    "drone_safety": {
        "name": "Scenario D - Drone safety",
        "description": (
            "Simulated telemetry shows the drone battery dropping below the "
            "configured threshold, generating a drone safety alert."
        ),
        "zone": "perimeter",
        "altitude": 60.0,
        "frames": [],
    },
}

# Per-scenario fixed anchor times (local wall-clock determinism).
_SCENARIO_BASE: dict[str, datetime] = {
    "normal_activity": _NORMAL_BASE,
    "repeated_vehicle": _REPEAT_BASE,
    "midnight_loitering": _MIDNIGHT_BASE,
    "restricted_zone": _RESTRICTED_BASE,
    "drone_safety": _SAFETY_BASE,
}


def scenario_frames(scenario_key: str, base: datetime | None = None) -> list[dict]:
    """Return the scripted frames for a scenario with absolute timestamps.

    The default base is the scenario's fixed local-time anchor (F-03 fix), so
    scenario behaviour is deterministic and timezone-correct.
    """
    scenario = SCENARIOS[scenario_key]
    base = base or _SCENARIO_BASE[scenario_key]
    out = []
    for i, f in enumerate(scenario["frames"]):
        out.append(
            {
                "frame_number": i + 1,
                "timestamp": base + timedelta(minutes=f["minutes"]),
                "caption": f["caption"],
                "location": f["location"],
                "objects": f["objects"],
            }
        )
    return out
