"""Deterministic demonstration scenarios.

Each scenario defines a list of *simulated* frame observations (captions and
detected objects) that are written to the database with the provider labelled
``simulated``. This is explicitly NOT VLM output - it is a scripted fixture so
that event correlation, alerting and indexing can be demonstrated
reproducibly without a physical drone or a vision API.

Scenarios:
  A normal_activity      - routine vehicle + person, no alerts.
  B repeated_vehicle     - blue pickup observed twice -> repeated-entry event.
  C midnight_loitering   - person at main gate across time -> loitering alert.
  D drone_safety         - low battery telemetry -> safety alert.
  E restricted_zone      - object in restricted zone -> alert.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

BASE_TIME = datetime.now(timezone.utc).replace(microsecond=0)


def _t(minutes: float) -> datetime:
    return BASE_TIME + timedelta(minutes=minutes)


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


def scenario_frames(scenario_key: str, base: datetime | None = None) -> list[dict]:
    """Return the scripted frames for a scenario with absolute timestamps."""
    scenario = SCENARIOS[scenario_key]
    base = base or BASE_TIME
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
