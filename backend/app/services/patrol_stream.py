"""Simulated live-video patrol streaming pipeline.

This module implements a genuine frame-by-frame analysis pipeline driven by
a prerecorded video, as required by the assignment. It is explicitly a
SIMULATED live feed: a bundled/uploaded video is replayed through OpenCV
VideoCapture at a controlled rate, sampled frames are analyzed by the
configured vision provider, synchronized simulated telemetry is generated
on the same mission clock, and observations flow through the existing
event/alert/indexing pipeline.

Design (documented for the report):
- A single background worker thread advances a mission clock and captures
  frames from a single VideoCapture. A session-level lock prevents duplicate
  capture loops on browser refresh.
- Frames are sampled at a bounded, configurable rate (default 1 fps) rather
  than 30 fps, so vision cost and latency stay bounded. The mission clock
  and the video's media clock are aligned: the frame at mission time T has
  telemetry at T and events at T.
- Mission state machine: Docked → Launching → Patrol → Returning → Docked,
  with Paused/Interrupted/Failed sub-states. Transitions are validated, not
  just label changes.
- Every processed frame is persisted (Frame + DetectedObject + ObjectTrack)
  and indexed in FTS5, so the analyst and Frame Explorer work over the same
  data as if it had arrived live.
- Provenance is preserved: heuristic vs VLM observations are distinguishable
  in the DB via the ``provider`` field and in the UI via badges. Confidence
  is stored only when the provider actually supplies it (None otherwise).
- A persistent ``SIMULATED PATROL`` label is attached to every status
  response and to the MJPEG stream headers.
"""
from __future__ import annotations

import base64
import io
import logging
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

import cv2
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.db import SessionLocal
from app.database.models import (
    Alert,
    DetectedObject,
    Event,
    Frame,
    MonitoringSession,
    ObjectTrack,
    Telemetry,
    Video,
)
from app.services.event_correlator import EventCorrelator
from app.services.vision_analyzer import get_vision_analyzer

logger = logging.getLogger(__name__)

# Mission state machine states.
STATE_DOCKED = "docked"
STATE_LAUNCHING = "launching"
STATE_PATROL = "patrol"
STATE_RETURNING = "returning"
STATE_DOCKED_DONE = "docked"
STATE_PAUSED = "paused"
STATE_FAILED = "failed"

# Valid transitions (prevents invalid label-only changes).
_VALID_TRANSITIONS = {
    STATE_DOCKED: {STATE_LAUNCHING, STATE_PAUSED, STATE_FAILED},
    STATE_LAUNCHING: {STATE_PATROL, STATE_FAILED},
    STATE_PATROL: {STATE_RETURNING, STATE_PAUSED, STATE_FAILED},
    STATE_RETURNING: {STATE_DOCKED_DONE, STATE_PAUSED, STATE_FAILED},
    STATE_PAUSED: {STATE_PATROL, STATE_RETURNING, STATE_DOCKED_DONE, STATE_FAILED},
    STATE_FAILED: {STATE_DOCKED},
}

_simulated_label = "SIMULATED PATROL — PRERECORDED VIDEO / SIMULATED TELEMETRY"


class PatrolStreamError(RuntimeError):
    """Raised for invalid patrol lifecycle operations."""


class PatrolStream:
    """Manages a single simulated live patrol for one session."""

    def __init__(self) -> None:
        self._locks: dict[str, threading.Lock] = {}
        self._states: dict[str, dict] = {}
        self._global_lock = threading.Lock()

    # ------------------------------------------------------------------ locks
    def _lock(self, session_id: str) -> threading.Lock:
        with self._global_lock:
            if session_id not in self._locks:
                self._locks[session_id] = threading.Lock()
                self._states[session_id] = {
                    "state": STATE_DOCKED,
                    "frame_index": 0,
                    "mission_time": 0.0,
                    "video_path": None,
                    "video_id": None,
                    "thread": None,
                    "stop_flag": threading.Event(),
                    "latest_frame_jpeg": None,
                    "stream_clients": 0,
                    "_clock_start": None,
                    "_paused_total": 0.0,
                    "_paused_at": None,
                }
            return self._locks[session_id]

    def _get_state(self, session_id: str) -> dict:
        with self._global_lock:
            if session_id not in self._states:
                self._locks[session_id] = threading.Lock()
                self._states[session_id] = {
                    "state": STATE_DOCKED,
                    "frame_index": 0,
                    "mission_time": 0.0,
                    "video_path": None,
                    "video_id": None,
                    "thread": None,
                    "stop_flag": threading.Event(),
                    "latest_frame_jpeg": None,
                    "stream_clients": 0,
                    "_clock_start": None,
                    "_paused_total": 0.0,
                    "_paused_at": None,
                }
            return self._states[session_id]

    # ------------------------------------------------------------- lifecycle
    def start(
        self,
        session_id: str,
        video_path: str | Path,
        video_id: str,
        sample_interval: float | None = None,
        speed: float = 1.0,
    ) -> dict:
        """Start (or restart) a simulated patrol for a session."""
        lock = self._lock(session_id)
        state = self._get_state(session_id)
        with lock:
            # Stop any existing run first (idempotent restart).
            self._stop_locked(session_id, state)
            interval = sample_interval or settings.default_sample_interval_seconds
            path = Path(video_path).resolve()
            if not path.is_file():
                raise PatrolStreamError("Video is not an available file")
            cap = cv2.VideoCapture(str(path))
            try:
                if not cap.isOpened():
                    raise PatrolStreamError("Could not open video")
                fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
                frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                duration = frame_count / fps if fps else 0.0
            finally:
                cap.release()

            state["state"] = STATE_LAUNCHING
            state["frame_index"] = 0
            state["mission_time"] = 0.0
            state["video_path"] = str(path)
            state["video_id"] = video_id
            state["sample_interval"] = interval
            state["speed"] = speed
            state["fps"] = fps
            state["duration"] = duration
            state["latest_frame_jpeg"] = None
            state["stop_flag"] = threading.Event()
            state["_clock_start"] = time.monotonic()
            state["_paused_total"] = 0.0
            state["_paused_at"] = None
            state["thread"] = threading.Thread(
                target=self._run_loop,
                args=(session_id, state),
                daemon=True,
                name=f"patrol-{session_id}",
            )
            state["thread"].start()
            return self.status(session_id)

    @staticmethod
    def _mission_elapsed(state: dict, now: float | None = None) -> float:
        """Return mission-media seconds, excluding every paused interval."""
        clock_start = state.get("_clock_start")
        if clock_start is None:
            return float(state.get("mission_time", 0.0))
        now = time.monotonic() if now is None else now
        paused_at = state.get("_paused_at")
        clock_end = paused_at if paused_at is not None else now
        elapsed = max(0.0, clock_end - clock_start - float(state.get("_paused_total", 0.0)))
        return elapsed * float(state.get("speed") or 1.0)

    def pause(self, session_id: str) -> dict:
        lock = self._lock(session_id)
        state = self._get_state(session_id)
        with lock:
            if state["state"] in (STATE_PATROL, STATE_LAUNCHING, STATE_RETURNING):
                now = time.monotonic()
                state["_paused_at"] = now
                state["mission_time"] = self._mission_elapsed(state, now)
                state["state"] = STATE_PAUSED
                return self.status(session_id)
            raise PatrolStreamError(f"Cannot pause from state '{state['state']}'")

    def resume(self, session_id: str) -> dict:
        lock = self._lock(session_id)
        state = self._get_state(session_id)
        with lock:
            if state["state"] == STATE_PAUSED:
                now = time.monotonic()
                paused_at = state.get("_paused_at")
                if paused_at is not None:
                    state["_paused_total"] = float(state.get("_paused_total", 0.0)) + max(0.0, now - paused_at)
                    state["_paused_at"] = None
                state["mission_time"] = self._mission_elapsed(state, now)
                # Resume from the appropriate point in the mission flow.
                if state["mission_time"] < (state.get("duration") or 0) * 0.5:
                    state["state"] = STATE_PATROL
                else:
                    state["state"] = STATE_RETURNING
                return self.status(session_id)
            raise PatrolStreamError(f"Cannot resume from state '{state['state']}'")

    def stop(self, session_id: str) -> dict:
        lock = self._lock(session_id)
        state = self._get_state(session_id)
        with lock:
            self._stop_locked(session_id, state)
            state["state"] = STATE_DOCKED
            return self.status(session_id)

    def reset(self, session_id: str) -> dict:
        """Reset a patrol to docked with frame_index/mission_time cleared.

        Stops any running thread, then returns the mission clock to zero
        so the next start begins from frame 0. Frames, telemetry, events,
        alerts and tracks already stored in the DB are preserved — only the
        in-memory playback cursor is reset.
        """
        lock = self._lock(session_id)
        state = self._get_state(session_id)
        with lock:
            self._stop_locked(session_id, state)
            state["state"] = STATE_DOCKED
            state["frame_index"] = 0
            state["mission_time"] = 0.0
            state["latest_frame_jpeg"] = None
            state["_clock_start"] = None
            state["_paused_total"] = 0.0
            return self.status(session_id)

    def _stop_locked(self, session_id: str, state: dict) -> None:
        state["stop_flag"].set()
        thread = state.get("thread")
        if thread and thread.is_alive():
            thread.join(timeout=10)
        if thread and thread.is_alive():
            raise PatrolStreamError("Patrol worker did not stop within 10 seconds")
        state["thread"] = None
        state["_paused_at"] = None

    def _transition(self, state: dict, new_state: str) -> None:
        current = state["state"]
        if current == new_state:
            return
        if new_state not in _VALID_TRANSITIONS.get(current, set()):
            # Reject invalid transitions (e.g. Docked -> Patrol). Allow the
            # forced stop/reset-to-docked transition, which is always valid.
            if new_state != STATE_DOCKED:
                logger.warning("Invalid patrol transition %s -> %s (rejected)", current, new_state)
                return
        state["state"] = new_state

    # ------------------------------------------------------------------ status
    def status(self, session_id: str) -> dict:
        state = self._get_state(session_id)
        return {
            "session_id": session_id,
            "state": state["state"],
            "frame_index": state["frame_index"],
            "mission_time_seconds": round(self._mission_elapsed(state), 2),
            "video_path": state.get("video_path"),
            "sample_interval": state.get("sample_interval"),
            "speed": state.get("speed"),
            "duration_seconds": round(state.get("duration", 0.0), 2),
            "running": state["thread"] is not None and state["thread"].is_alive(),
            "simulation_label": _simulated_label,
            "simulated": True,
        }

    # ------------------------------------------------------------- the loop
    def _run_loop(self, session_id: str, state: dict) -> None:
        """Background worker: advance the pause-aware mission clock and persist frames."""
        cap = None
        try:
            cap = cv2.VideoCapture(state["video_path"])
            if not cap.isOpened():
                state["state"] = STATE_FAILED
                return
            fps = state.get("fps") or cap.get(cv2.CAP_PROP_FPS) or 25.0
            interval = state["sample_interval"]
            correlator = EventCorrelator()
            analyzer = get_vision_analyzer()
            clock_db = SessionLocal()
            try:
                session = clock_db.get(MonitoringSession, session_id)
                mission_start = session.start_time if session is not None else None
            finally:
                clock_db.close()
            if mission_start is None:
                mission_start = datetime.now(timezone.utc)
            elif mission_start.tzinfo is None:
                mission_start = mission_start.replace(tzinfo=timezone.utc)
            else:
                mission_start = mission_start.astimezone(timezone.utc)

            self._transition(state, STATE_PATROL)
            frame_idx = 0
            next_sample = 0.0  # media time of next sample

            while not state["stop_flag"].is_set():
                if state["state"] == STATE_PAUSED:
                    time.sleep(0.1)
                    continue

                # The shared clock subtracts all paused intervals, so resuming
                # never skips ahead or completes a mission just because it was
                # left paused in another tab.
                media_time = self._mission_elapsed(state)
                duration = float(state.get("duration", 0.0) or 0.0)
                if duration and media_time >= duration:
                    state["mission_time"] = duration
                    self._transition(state, STATE_RETURNING)
                    self._transition(state, STATE_DOCKED_DONE)
                    break

                if media_time >= next_sample:
                    next_sample += interval
                    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(media_time * fps)))
                    ok, frame = cap.read()
                    if not ok:
                        logger.warning("Video ended or could not be read at %.2fs", media_time)
                        state["state"] = STATE_FAILED
                        break
                    frame_idx += 1
                    state["frame_index"] = frame_idx
                    state["mission_time"] = media_time
                    self._process_frame(
                        session_id,
                        frame,
                        frame_idx,
                        media_time,
                        mission_start,
                        analyzer,
                        correlator,
                        video_id=state["video_id"],
                    )
                time.sleep(0.05)
        except Exception as exc:
            logger.exception("Patrol loop error for %s: %s", session_id, exc)
            state["state"] = STATE_FAILED
        finally:
            if cap is not None:
                cap.release()
            state["thread"] = None
            if state["state"] not in (STATE_DOCKED_DONE, STATE_FAILED):
                state["state"] = STATE_DOCKED
            state["_clock_start"] = None
            state["_paused_at"] = None
            state["_paused_total"] = 0.0

    def _process_frame(
        self,
        session_id: str,
        frame,
        frame_idx: int,
        media_time: float,
        mission_start: datetime,
        analyzer,
        correlator: EventCorrelator,
        video_id: str,
    ) -> None:
        """Analyze and persist one frame, its image, objects and synchronized evidence."""
        image_path: Path | None = None
        try:
            ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            if not ok:
                logger.warning("JPEG encoding failed for patrol frame %d", frame_idx)
                return
            jpeg_bytes = buf.tobytes()
            image_path = settings.frame_dir / f"live_{session_id}_{frame_idx}_{uuid.uuid4().hex[:8]}.jpg"
            image_path.write_bytes(jpeg_bytes)
            self._get_state(session_id)["latest_frame_jpeg"] = jpeg_bytes
            result = analyzer.analyze(image_path)
        except Exception as exc:
            if image_path is not None:
                image_path.unlink(missing_ok=True)
            logger.warning("Vision analysis failed for frame %d: %s", frame_idx, exc)
            return

        db: Session = SessionLocal()
        try:
            mission_ts = mission_start + timedelta(seconds=media_time)
            location = self._location_for_time(media_time)
            frm = Frame(
                video_id=video_id,
                session_id=session_id,
                frame_number=frame_idx,
                timestamp=mission_ts,
                image_path=str(image_path.resolve()),
                caption=result.caption,
                location=location,
                altitude=None,
                drone_location={"lat": 17.39, "lon": 78.48, "simulated": True},
                meta_info={
                    "objects": result.objects,
                    "scene": result.scene_description,
                    "activity": result.activity,
                    "vision_provider": result.provider,
                    "simulated": True,
                    "confidence_available": result.confidence_available,
                    "media_time": media_time,
                    "mission_time": media_time,
                    "source_type": "prerecorded_video_replay",
                },
            )
            db.add(frm)
            db.flush()

            for obj in result.objects:
                db.add(
                    DetectedObject(
                        frame=frm,
                        category=obj.get("category", "unknown"),
                        description=obj.get("description", ""),
                        attributes=obj.get("attributes", {}),
                        confidence=obj.get("confidence"),
                        correlation_id=None,
                    )
                )
            db.flush()
            self._update_tracks(db, session_id, frm, result.objects, mission_ts, video_id)

            telem = self._telemetry_for_time(media_time)
            db.add(
                Telemetry(
                    session_id=session_id,
                    timestamp=mission_ts,
                    latitude=telem["lat"],
                    longitude=telem["lon"],
                    zone=telem["zone"],
                    altitude=telem["alt"],
                    speed=telem["speed"],
                    heading=telem["heading"],
                    battery=telem["battery"],
                    flight_status=telem["status"],
                    is_simulated=True,
                )
            )
            db.flush()

            try:
                created_events = correlator.correlate_frame(db, session_id, frm, result.objects)
                for event in created_events:
                    self._emit_alerts(db, session_id, event, frm)
            except Exception as exc:
                logger.warning("Event correlation failed: %s", exc)
            # Keep the Video record's frame count in sync with persisted frames.
            video_row = db.get(Video, video_id)
            if video_row is not None:
                video_row.frames_processed = db.execute(
                    select(func.count(Frame.id)).where(Frame.video_id == video_id)
                ).scalar_one()
            db.commit()
        except Exception:
            db.rollback()
            image_path.unlink(missing_ok=True)
            logger.exception("Could not persist patrol frame %d for %s", frame_idx, session_id)
            raise
        finally:
            db.close()

    def _location_for_time(self, media_time: float) -> str:
        """Deterministic location progression along the patrol route."""
        if media_time < 5:
            return "dock"
        elif media_time < 20:
            return "main_gate"
        elif media_time < 40:
            return "north_fence"
        elif media_time < 60:
            return "warehouse"
        elif media_time < 80:
            return "garage"
        return "parking"

    def _telemetry_for_time(self, media_time: float) -> dict:
        """Deterministic telemetry synchronized to the mission clock."""
        zone = self._location_for_time(media_time)
        # Move along a patrol route.
        lat = 17.3900 + (media_time % 60) * 0.0001
        lon = 78.4800 + (media_time % 60) * 0.0001
        alt = 40.0 + (10.0 if media_time > 5 else 0.0)
        speed = 5.0 if media_time > 3 else 0.0
        heading = (media_time * 5) % 360
        battery = max(85.0 - media_time * 0.1, 15.0)
        status = "flying" if 3 < media_time < 95 else "docked"
        return {"lat": lat, "lon": lon, "zone": zone, "alt": alt, "speed": speed, "heading": heading, "battery": battery, "status": status}

    def _update_tracks(self, db, session_id, frame, objects, ts, video_id: str) -> None:
        """Deterministically link same-session category/description observations."""
        for obj in objects:
            category = obj.get("category", "unknown")
            description = obj.get("description", "")
            existing = db.execute(
                select(ObjectTrack)
                .where(
                    ObjectTrack.session_id == session_id,
                    ObjectTrack.category == category,
                    ObjectTrack.description == description,
                    ObjectTrack.last_seen >= ts - timedelta(seconds=10),
                )
                .order_by(ObjectTrack.last_seen.desc())
                .limit(1)
            ).scalars().first()
            if existing:
                track_id = existing.track_id
                existing.last_seen = ts
                existing.last_frame_id = frame.id
                refs = existing.frame_refs or []
                if frame.id not in refs:
                    refs.append(frame.id)
                existing.frame_refs = refs[-20:]
            else:
                track_id = f"T-{category[:3]}-{uuid.uuid4().hex[:6].upper()}"
                db.add(
                    ObjectTrack(
                        session_id=session_id,
                        video_id=video_id,
                        track_id=track_id,
                        category=category,
                        description=description,
                        first_seen=ts,
                        last_seen=ts,
                        first_frame_id=frame.id,
                        last_frame_id=frame.id,
                        matching_method="deterministic",
                        movement_state="stationary",
                        frame_refs=[frame.id],
                    )
                )
            for detected in frame.objects:
                if detected.description == description and detected.category == category:
                    detected.correlation_id = track_id

    def _emit_alerts(self, db, session_id, event: Event, frame: Frame) -> None:
        """Create alerts for significant events."""
        if event.severity in ("high", "critical"):
            existing = db.execute(
                select(Alert).where(Alert.event_id == event.id)
            ).scalars().first()
            if existing is None:
                db.add(
                    Alert(
                        event_id=event.id,
                        session_id=session_id,
                        category=event.category,
                        severity=event.severity,
                        message=event.description,
                        evidence={"event_id": event.id, "frame_ids": [frame.id], "simulation_label": _simulated_label},
                    )
                )

    # ------------------------------------------------------------- MJPEG stream
    def mjpeg_stream(self, session_id: str) -> Iterator[bytes]:
        """Yield an uncapped MJPEG stream and release client state on disconnect."""
        state = self._get_state(session_id)
        state["stream_clients"] = int(state.get("stream_clients", 0)) + 1
        try:
            ok, placeholder = cv2.imencode(
                ".jpg", self._placeholder_frame(), [int(cv2.IMWRITE_JPEG_QUALITY), 70]
            )
            if not ok:
                raise RuntimeError("Could not encode simulated patrol placeholder")
            placeholder_bytes = placeholder.tobytes()

            while True:
                frame_bytes = state.get("latest_frame_jpeg") or placeholder_bytes
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    b"Content-Length: " + str(len(frame_bytes)).encode() + b"\r\n\r\n"
                    + frame_bytes
                    + b"\r\n"
                )
                thread = state.get("thread")
                active = (
                    (thread is not None and thread.is_alive())
                    or state.get("state") in (STATE_LAUNCHING, STATE_PATROL, STATE_RETURNING, STATE_PAUSED)
                )
                if not active:
                    break
                time.sleep(0.1)
        finally:
            state["stream_clients"] = max(0, int(state.get("stream_clients", 1)) - 1)

    def _placeholder_frame(self):
        import numpy as np

        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        cv2.putText(frame, "SIMULATED PATROL", (200, 180), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (80, 160, 240), 2)
        cv2.putText(frame, "waiting for feed...", (220, 220), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (150, 150, 150), 1)
        return frame


patrol_stream = PatrolStream()
