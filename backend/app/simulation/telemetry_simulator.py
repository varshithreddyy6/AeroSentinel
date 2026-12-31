"""Simulated drone telemetry generator.

This module produces *simulated* telemetry for local demonstration. The data
is explicitly labelled as simulated (``is_simulated=True``) and is never
presented as physical drone telemetry.

The simulator moves a virtual drone across defined property zones
(main_gate, parking_area, garage, perimeter) with realistic latitude /
longitude offsets, altitude, speed, heading and a slowly draining battery.
A ``trigger_safety_event`` helper lets demo scenarios force a low-battery or
high-altitude condition for alert demonstrations.

C1 fix: the simulator is now a *manager* of per-session simulators. Each
session gets its own thread and state, so multiple users can run independent
monitoring sessions and cannot see or control each other's data.
"""
from __future__ import annotations

import math
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
import logging

from app.core.config import settings

logger = logging.getLogger(__name__)

# Property reference point (arbitrary local demonstration coordinates).
PROPERTY_LAT = 17.4062
PROPERTY_LON = 78.4773

ZONES = {
    # zone: (lat_offset, lon_offset, altitude_m)
    "main_gate": (0.00090, 0.00110, 45.0),
    "parking_area": (-0.00080, 0.00040, 55.0),
    "garage": (0.00020, -0.00100, 40.0),
    "perimeter": (-0.00140, -0.00080, 60.0),
    "backyard": (-0.00030, -0.00160, 50.0),
}

ZONE_ORDER = ["main_gate", "parking_area", "garage", "perimeter"]


def zone_coords(zone: str) -> tuple[float, float, float]:
    lato, lono, alt = ZONES.get(zone, ZONES["perimeter"])
    return PROPERTY_LAT + lato, PROPERTY_LON + lono, alt


class _SessionSim:
    """Background simulator that emits telemetry for one session."""

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._paused = threading.Event()
        self._zone_index = 0
        self._battery = 92.0
        self._t_offset_seconds = 0.0
        self._safety_overrides: dict[str, float] = {}
        self._clock_origin: datetime | None = None

    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                raise RuntimeError("A simulation is already running for this session")
            self._zone_index = 0
            self._battery = 92.0
            self._t_offset_seconds = 0.0
            self._safety_overrides = {}
            from app.database.db import SessionLocal
            from app.database.models import MonitoringSession

            db = SessionLocal()
            try:
                session = db.get(MonitoringSession, self.session_id)
                origin = session.start_time if session is not None else None
            finally:
                db.close()
            if origin is None:
                origin = datetime.now(timezone.utc)
            elif origin.tzinfo is None:
                origin = origin.replace(tzinfo=timezone.utc)
            else:
                origin = origin.astimezone(timezone.utc)
            self._clock_origin = origin
            self._stop.clear()
            self._paused.clear()
            # Emit the first telemetry record synchronously so /monitoring/status
            # immediately after /monitoring/start always has latest_telemetry.
            self._ingest_once()
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def _ingest_once(self) -> None:
        """Persist one validated telemetry record through the ingestion pipeline."""
        record = self._make_record()
        from app.database.db import SessionLocal
        from app.services.telemetry_processor import ingest_telemetry

        db = SessionLocal()
        try:
            ingest_telemetry(db, record)
        except Exception as exc:
            logger.warning("Telemetry ingestion failed for session %s: %s", self.session_id, exc)
        finally:
            db.close()
        self._t_offset_seconds += settings.simulation_interval_seconds
        self._zone_index = (self._zone_index + 1) % len(ZONE_ORDER)
        self._battery = max(2.0, self._battery - 0.15 * settings.simulation_interval_seconds)

    def pause(self) -> None:
        with self._lock:
            self._paused.set()

    def resume(self) -> None:
        with self._lock:
            self._paused.clear()

    def stop(self) -> None:
        with self._lock:
            self._stop.set()
            self._paused.clear()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)

    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def is_active(self) -> bool:
        """True when telemetry is actually streaming (running and not paused)."""
        return self.is_running() and not self._paused.is_set()

    def trigger_safety_event(self, kind: str) -> None:
        with self._lock:
            if kind == "low_battery":
                self._battery = min(self._battery, settings.low_battery_threshold_pct - 2.0)
                self._safety_overrides["battery"] = self._battery
            elif kind == "high_altitude":
                self._safety_overrides["altitude"] = settings.max_drone_altitude_m + 15.0

    def _run(self) -> None:
        while not self._stop.is_set():
            if self._paused.is_set():
                time.sleep(0.5)
                continue
            # FUNC-02 fix: route through the validated ingestion pipeline
            # (which persists telemetry AND runs safety evaluation + alert
            # creation) instead of record_telemetry() alone, so the normal
            # monitoring stream produces low-battery/high-altitude alerts.
            self._ingest_once()
            time.sleep(settings.simulation_interval_seconds)

    def _make_record(self) -> dict:
        zone = ZONE_ORDER[self._zone_index]
        lat, lon, alt = zone_coords(zone)
        phase = self._t_offset_seconds * 0.05
        lat += 0.00006 * math.sin(phase)
        lon += 0.00006 * math.cos(phase)
        altitude = alt + (self._safety_overrides.get("altitude", alt) - alt) if "altitude" in self._safety_overrides else alt + 2.0 * math.sin(phase)
        battery = self._safety_overrides.get("battery", self._battery)
        origin = self._clock_origin or datetime.now(timezone.utc)
        timestamp = origin + timedelta(seconds=self._t_offset_seconds)
        return {
            "id": uuid.uuid4().hex,
            "session_id": self.session_id,
            "timestamp": timestamp,
            "latitude": round(lat, 6),
            "longitude": round(lon, 6),
            "zone": zone,
            "altitude": round(altitude, 1),
            "speed": round(4.5 + 2.0 * math.sin(phase), 2),
            "heading": round((phase * 57.3) % 360, 1),
            "battery": round(battery, 1),
            "flight_status": "flying",
            "is_simulated": True,
        }


class TelemetrySimulator:
    """Manager of per-session simulators (C1 fix: no global shared state)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sims: dict[str, _SessionSim] = {}

    def start(self, session_id: str) -> None:
        with self._lock:
            sim = self._sims.get(session_id)
            if sim is None:
                sim = _SessionSim(session_id)
                self._sims[session_id] = sim
            sim.start()

    def pause(self, session_id: str) -> None:
        with self._lock:
            sim = self._sims.get(session_id)
            if sim:
                sim.pause()

    def resume(self, session_id: str) -> None:
        with self._lock:
            sim = self._sims.get(session_id)
            if sim:
                sim.resume()

    def stop(self, session_id: str) -> None:
        with self._lock:
            sim = self._sims.get(session_id)
            if sim:
                sim.stop()
                # Keep the sim object so status can still report; clean up lazily.

    def is_active(self, session_id: str | None = None) -> bool:
        with self._lock:
            if session_id is not None:
                sim = self._sims.get(session_id)
                return bool(sim and sim.is_active())
            return any(s.is_active() for s in self._sims.values())

    def is_running(self, session_id: str | None = None) -> bool:
        with self._lock:
            if session_id is not None:
                sim = self._sims.get(session_id)
                return bool(sim and sim.is_running())
            return any(s.is_running() for s in self._sims.values())

    def get_sim(self, session_id: str) -> _SessionSim | None:
        with self._lock:
            return self._sims.get(session_id)

    def trigger_safety_event(self, session_id: str, kind: str) -> None:
        with self._lock:
            sim = self._sims.get(session_id)
            if sim:
                sim.trigger_safety_event(kind)

    @property
    def session_id(self) -> str | None:
        """Backwards-compat: returns the most recently active session, if any."""
        with self._lock:
            for sim in self._sims.values():
                if sim.is_running():
                    return sim.session_id
            return None


simulator = TelemetrySimulator()
