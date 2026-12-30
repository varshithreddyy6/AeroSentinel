"""Video ingestion and frame processing.

Uses OpenCV to extract frames from uploaded videos at a configurable sampling
interval (default: one frame every 2 seconds), runs the configured vision
analyzer on each extracted frame, persists frame + object records (which the
FTS5 triggers index automatically), and feeds observations into the event
correlator / alert engine.

Original video timestamps are preserved relative to the processing start time
so that frame timestamps reflect video time, not wall-clock processing time.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.models import DetectedObject, Frame, MonitoringSession, Telemetry, Video
from app.services.alert_engine import create_alert_for_event
from app.services.event_correlator import EventCorrelator
from app.services.vision_analyzer import VisionProviderError, get_vision_analyzer

logger = logging.getLogger(__name__)


class VideoProcessingError(RuntimeError):
    """Raised when a video cannot be processed."""


def save_uploaded_video(db: Session, session_id: str, filename: str, safe_name: str, dest: Path) -> Video:
    """Persist an already-streamed uploaded video file and create the Video record.

    M9: the file is streamed to ``dest`` by the caller; this only records it.
    """
    video = Video(
        session_id=session_id,
        filename=filename,
        storage_path=str(dest),
        processing_status="pending",
    )
    db.add(video)
    db.commit()
    db.refresh(video)
    return video


def _session_clock_start(db: Session, session_id: str) -> datetime:
    """Return the session UTC clock origin, with a safe current-time fallback."""
    session = db.get(MonitoringSession, session_id)
    start = session.start_time if session is not None else None
    if start is None:
        return datetime.now(timezone.utc)
    if start.tzinfo is None:
        return start.replace(tzinfo=timezone.utc)
    return start.astimezone(timezone.utc)


def _latest_telemetry(db: Session, session_id: str) -> dict | None:
    stmt = (
        select(Telemetry)
        .where(Telemetry.session_id == session_id)
        .order_by(Telemetry.timestamp.desc())
        .limit(1)
    )
    row = db.execute(stmt).scalars().first()
    if row is None:
        return None
    return {
        "zone": row.zone,
        "latitude": row.latitude,
        "longitude": row.longitude,
        "altitude": row.altitude,
        "battery": row.battery,
        "timestamp": row.timestamp.isoformat(),
    }


def _persist_frame(
    db: Session,
    video: Video,
    frame_number: int,
    timestamp: datetime,
    image_path: Path,
    caption: str,
    location: str,
    altitude: float | None,
    drone_location: dict,
    vision_meta: dict,
) -> Frame:
    frame = Frame(
        video_id=video.id,
        session_id=video.session_id,
        frame_number=frame_number,
        timestamp=timestamp,
        image_path=str(image_path),
        caption=caption,
        location=location,
        altitude=altitude,
        drone_location=drone_location,
        meta_info=vision_meta,
    )
    db.add(frame)
    db.commit()
    db.refresh(frame)

    for obj in vision_meta.get("objects", []):
        db.add(
            DetectedObject(
                frame_id=frame.id,
                category=obj.get("category", "unknown"),
                description=obj.get("description", ""),
                attributes=obj.get("attributes", {}),
                confidence=obj.get("confidence"),
                correlation_id=obj.get("correlation_id"),
            )
        )
    db.commit()
    return frame


def _run_correlation(db: Session, session_id: str, frame: Frame, objects: list[dict]):
    correlator = EventCorrelator()
    events = correlator.correlate_frame(db, session_id, frame, objects)
    for event in events:
        create_alert_for_event(db, event)
    return events


def _clear_derived_rows(db: Session, video_id: str, out_dir: Path) -> None:
    """Remove previous frame/object rows and image files for a video.

    DATA-01 fix: clears derived data before rebuild so reprocessing is
    idempotent (no duplicate frames, objects or images).
    """
    from app.database.models import DetectedObject, Frame

    db.execute(DetectedObject.__table__.delete().where(DetectedObject.frame_id.in_(
        select(Frame.id).where(Frame.video_id == video_id)
    )))
    db.execute(Frame.__table__.delete().where(Frame.video_id == video_id))
    db.commit()
    # Remove old frame images (frame_*.jpg) from the output directory.
    if out_dir.exists():
        for p in out_dir.glob("frame_*.jpg"):
            try:
                p.unlink()
            except OSError:
                pass


def process_video(db: Session, video_id: str, sample_interval: float | None = None, _skip_processing_guard: bool = False) -> dict:
    """Extract, analyze and index frames for a video. Returns a summary.

    ``_skip_processing_guard`` is used by the background runner (H6), which
    re-invokes this after the route has already claimed the "processing"
    status — so the guard doesn't reject the legitimate background run.
    """
    video = db.get(Video, video_id)
    if video is None:
        raise VideoProcessingError("Video not found")
    if not _skip_processing_guard and video.processing_status == "processing":
        raise VideoProcessingError("Video is already processing")

    interval = sample_interval or video.sample_interval or settings.default_sample_interval_seconds
    analyzer = get_vision_analyzer()
    video.processing_status = "processing"
    db.commit()

    out_dir = settings.frame_dir / video.id
    cap = None
    try:
        cap = cv2.VideoCapture(video.storage_path)
        if not cap.isOpened():
            raise VideoProcessingError("Could not open video file (corrupt or unsupported)")
        fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if fps <= 0:
            raise VideoProcessingError("Could not determine video frame rate")
        duration = total / fps if total > 0 else 0.0
        video.duration_seconds = round(duration, 2)
        video.sample_interval = interval

        # DATA-01 fix: clear previous derived rows + images before rebuilding.
        _clear_derived_rows(db, video.id, out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        # Preserve one coherent session clock across stored frames, telemetry,
        # and events. For historical demo fixtures this is also deterministic.
        base_time = _session_clock_start(db, video.session_id)

        frame_number = 0
        step = max(1, int(round(fps * interval)))
        idx = 0
        while True:
            ok, frame_img = cap.read()
            if not ok:
                break
            if idx % step == 0:
                ts = base_time + timedelta(seconds=idx / fps)
                image_path = out_dir / f"frame_{frame_number + 1:05d}.jpg"
                ok2 = cv2.imwrite(str(image_path), frame_img)
                if not ok2:
                    raise VideoProcessingError(f"Could not write frame image {image_path}")

                drone_loc = _latest_telemetry(db, video.session_id) or {}
                location = drone_loc.get("zone", "unknown_zone")
                altitude = drone_loc.get("altitude")

                try:
                    result = analyzer.analyze(image_path)
                except VisionProviderError as exc:
                    video.processing_status = "failed"
                    video.error_message = f"Vision analysis failed at frame {frame_number + 1}: {exc}"
                    db.commit()
                    raise

                meta = {
                    "objects": result.objects,
                    "scene": result.scene_description,
                    "activity": result.activity,
                    "vision_provider": result.provider,
                    "simulated": result.simulated,
                    "confidence_available": result.confidence_available,
                }
                frame_row = _persist_frame(
                    db, video, frame_number + 1, ts, image_path, result.caption,
                    location, altitude, drone_loc, meta,
                )
                _run_correlation(db, video.session_id, frame_row, result.objects)
                frame_number += 1
                video.frames_processed = frame_number
                db.commit()
            idx += 1

        if frame_number == 0:
            raise VideoProcessingError("No frames could be extracted from the video")

        video.processing_status = "completed"
        video.error_message = None
        db.commit()
        return {
            "video_id": video.id,
            "frames_processed": frame_number,
            "duration_seconds": video.duration_seconds,
            "sample_interval": interval,
            "vision_provider": analyzer.provider,
        }
    except VideoProcessingError as exc:
        # FUNC-03 fix: ensure every failure ends in a persisted failed state.
        video.processing_status = "failed"
        video.error_message = str(exc)[:500]
        db.commit()
        raise
    except Exception as exc:  # unexpected failure -> record and re-raise
        video.processing_status = "failed"
        video.error_message = str(exc)[:500]
        db.commit()
        logger.exception("Video processing failed for %s", video_id)
        raise VideoProcessingError(str(exc)) from exc
    finally:
        # FUNC-03 fix: always release the OpenCV capture.
        if cap is not None:
            cap.release()


def analyze_single_image(
    db: Session,
    session_id: str,
    image_path: Path,
    location: str | None = None,
    timestamp: datetime | None = None,
    altitude: float | None = None,
    drone_location: dict | None = None,
) -> dict:
    """Analyze one uploaded image: store frame + objects, correlate events."""
    analyzer = get_vision_analyzer()
    result = analyzer.analyze(image_path)

    drone_loc = drone_location or _latest_telemetry(db, session_id) or {}
    location = location or drone_loc.get("zone", "unknown_zone")
    ts = timestamp or _session_clock_start(db, session_id)

    meta = {
        "objects": result.objects,
        "scene": result.scene_description,
        "activity": result.activity,
        "vision_provider": result.provider,
        "simulated": result.simulated,
        "confidence_available": result.confidence_available,
    }
    frame_row = _persist_frame(
        db,
        _make_virtual_video(db, session_id),
        1,
        ts,
        image_path,
        result.caption,
        location,
        altitude if altitude is not None else drone_loc.get("altitude"),
        drone_loc,
        meta,
    )
    events = _run_correlation(db, session_id, frame_row, result.objects)
    return {
        "frame_id": frame_row.id,
        "caption": result.caption,
        "location": location,
        "objects": result.objects,
        "provider": result.provider,
        "simulated": result.simulated,
        "events": [e.id for e in events],
    }


def _make_virtual_video(db: Session, session_id: str) -> Video:
    """Images uploaded without a video get a lightweight Video record.

    DATA-02 fix: a distinct 'image_upload' Video is always created for
    still-image analysis so the frame is not attached to an unrelated video
    (the previous behaviour reused the newest Video in the session).
    """
    video = Video(
        session_id=session_id,
        filename="image_upload",
        storage_path="",
        processing_status="completed",
        sample_interval=0,
    )
    db.add(video)
    db.commit()
    db.refresh(video)
    return video
