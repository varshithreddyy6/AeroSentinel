"""Video upload, processing, image analysis and scenario simulation.

C1 fix: every session-scoped operation verifies the session belongs to the
requesting user. H6 fix: video processing runs in the background (202
accepted) and the interval is clamped. M9 fix: uploads stream to disk in
chunks, and image uploads validate the session before writing files.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import numpy as np
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user
from app.database.db import SessionLocal, get_db
from app.database.models import MonitoringSession, User, Video
from app.models.telemetry_helpers import record_telemetry
from app.schemas.video import InjectFrameRequest, ImageUploadOut, ProcessRequest, ProcessStatusOut, SimulateRequest, VideoOut
from app.services.alert_engine import create_alert_for_event
from app.services.event_correlator import EventCorrelator
from app.services.telemetry_processor import evaluate_safety
from app.services.video_processor import (
    VideoProcessingError,
    analyze_single_image,
    process_video,
    save_uploaded_video,
)
from app.simulation.scenarios import SCENARIOS, scenario_base_near_anchor, scenario_frames

router = APIRouter(prefix="/api/videos", tags=["videos"])


def _owned_session(db: Session, session_id: str, user_id: str) -> MonitoringSession:
    """Fetch a session and assert it belongs to the user (C1)."""
    session = db.get(MonitoringSession, session_id)
    if session is None or session.user_id != user_id:
        raise HTTPException(status_code=404, detail="Monitoring session not found")
    return session


def _owned_video(db: Session, video_id: str, user_id: str) -> Video:
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    session = db.get(MonitoringSession, video.session_id)
    if session is None or session.user_id != user_id:
        raise HTTPException(status_code=404, detail="Video not found")
    return video


def _process_video_background(video_id: str, sample_interval: float | None) -> None:
    """Background task: run video processing with its own DB session (H6)."""
    db = SessionLocal()
    try:
        try:
            process_video(db, video_id, sample_interval, _skip_processing_guard=True)
        except VideoProcessingError as exc:
            video = db.get(Video, video_id)
            if video is not None:
                video.processing_status = "failed"
                video.error_message = str(exc)[:500]
                db.commit()
    finally:
        db.close()


@router.post("/upload", response_model=VideoOut, status_code=201)
async def upload_video(
    file: UploadFile = File(...),
    session_id: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in settings.allowed_video_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported video format '{ext}'. Allowed: {sorted(settings.allowed_video_extensions)}",
        )
    session = _owned_session(db, session_id, user.id)

    # M9: stream to disk in chunks instead of buffering the whole file in RAM.
    # F-07: enforce the size cap *during* streaming so an oversized upload is
    # aborted early rather than written to disk in full before being rejected.
    safe_name = f"{uuid.uuid4().hex}{ext}"
    dest = settings.video_dir / safe_name
    max_bytes = settings.max_upload_mb * 1024 * 1024
    size = 0
    try:
        with open(dest, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(status_code=413, detail="File exceeds the maximum upload size")
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise
    except Exception:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Failed to save uploaded file")
    if size == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    video = save_uploaded_video(db, session.id, file.filename, safe_name, dest)
    return VideoOut.model_validate(video)


@router.post("/upload-image", response_model=ImageUploadOut)
async def upload_image(
    file: UploadFile = File(...),
    session_id: str = Form(...),
    location: str | None = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in settings.allowed_image_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported image format '{ext}'. Allowed: {sorted(settings.allowed_image_extensions)}",
        )
    # M9: validate the session *before* writing the file to avoid orphans.
    session = _owned_session(db, session_id, user.id)
    # F-07: enforce an image size cap before buffering/writing the file.
    max_image_bytes = settings.max_upload_mb * 1024 * 1024
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if len(content) > max_image_bytes:
        raise HTTPException(status_code=413, detail="Image exceeds the maximum upload size")
    dest = settings.frame_dir / f"upload_{uuid.uuid4().hex}{ext}"
    dest.write_bytes(content)
    try:
        result = analyze_single_image(db, session.id, dest, location=location)
    except Exception as exc:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=f"Image analysis failed: {str(exc)[:200]}")
    return ImageUploadOut(
        frame_id=result["frame_id"],
        caption=result["caption"],
        location=result["location"],
        objects=result["objects"],
        provider=result["provider"],
        simulated=result["simulated"],
    )


@router.post("/inject-frame", status_code=201)
def inject_text_frame(
    payload: InjectFrameRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Inject a text-described frame for emergency testing.

    Creates a Frame with a typed description, processes it through the same
    event-correlation and alert pipeline as real image analysis. The frame is
    explicitly labelled as text-injected (not vision output) to keep heuristic,
    simulated, and real-model results distinct.
    """
    description = (payload.description or "").strip()
    if not description:
        raise HTTPException(status_code=400, detail="description is required")
    session_id = payload.session_id
    if not session_id:
        raise HTTPException(status_code=400, detail="session_id is required")
    session = _owned_session(db, session_id, user.id)

    # Determine objects from the description using simple keyword matching.
    desc_lower = description.lower()
    objects: list[dict] = []
    if "vehicle" in desc_lower or "car" in desc_lower or "truck" in desc_lower:
        objects.append({"category": "vehicle", "description": "Vehicle observed"})
    if "person" in desc_lower or "man" in desc_lower or "woman" in desc_lower:
        objects.append({"category": "person", "description": "Person observed"})
    if "drone" in desc_lower:
        objects.append({"category": "drone", "description": "Drone observed"})
    location = (payload.location or "Unspecified").strip() or "Unspecified"

    # Create a placeholder image so the frame is viewable in the explorer.
    from app.database.models import DetectedObject, Frame

    video_id = None
    if payload.video_id:
        video = _owned_video(db, payload.video_id, user.id)
        if video.session_id != session_id:
            raise HTTPException(status_code=400, detail="video_id must belong to session_id")
        video_id = video.id
    else:
        # Create a synthetic video record for the text-injected frame.
        video = Video(
            session_id=session_id,
            filename="text-injected",
            storage_path="",
            processing_status="completed",
            sample_interval=0,
        )
        db.add(video)
        db.commit()
        db.refresh(video)
        video_id = video.id

    frame_timestamp = payload.timestamp or datetime.now(timezone.utc)
    # Treat a naive timestamp as UTC; normalize offsets before persistence so
    # rule evaluation sees a consistent instant regardless of client locale.
    if frame_timestamp.tzinfo is None:
        frame_timestamp = frame_timestamp.replace(tzinfo=timezone.utc)
    else:
        frame_timestamp = frame_timestamp.astimezone(timezone.utc)

    out_dir = settings.frame_dir / f"inject_{uuid.uuid4().hex}"
    out_dir.mkdir(parents=True, exist_ok=True)
    image_path = out_dir / "frame.png"
    _make_placeholder_image(image_path, description)

    frame = Frame(
        video_id=video_id,
        session_id=session_id,
        frame_number=0,
        timestamp=frame_timestamp,
        image_path=str(image_path),
        caption=description,
        location=location,
        altitude=None,
        drone_location={"zone": location, "is_simulated": True},
        meta_info={
            "objects": objects,
            "scene": "Text-injected frame for emergency testing.",
            "activity": "scripted",
            "vision_provider": "text_injection",
            "simulated": True,
            "confidence_available": False,
            "injection_description": description,
        },
    )
    db.add(frame)
    db.commit()
    db.refresh(frame)
    for obj in objects:
        db.add(
            DetectedObject(
                frame_id=frame.id,
                category=obj["category"],
                description=obj["description"],
                attributes={},
                confidence=None,
            )
        )
    db.commit()

    # Process through the same event/alert pipeline.
    correlator = EventCorrelator()
    events = correlator.correlate_frame(db, session_id, frame, objects)
    for event in events:
        create_alert_for_event(db, event)

    return {
        "frame_id": frame.id,
        "session_id": session_id,
        "description": description,
        "location": location,
        "timestamp": frame.timestamp.isoformat(),
        "objects": objects,
        "events_generated": len(events),
        "label": "TEXT-INJECTED frame - typed description, not vision output",
    }


@router.post("/{video_id}/process", status_code=202)
def process_video_route(
    video_id: str,
    background_tasks: BackgroundTasks,
    payload: ProcessRequest | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # H6: dispatch processing in the background and return 202 immediately.
    video = _owned_video(db, video_id, user.id)
    if video.processing_status == "processing":
        raise HTTPException(status_code=409, detail="Video is already processing")
    video.processing_status = "processing"
    video.error_message = None
    db.commit()
    interval = payload.sample_interval_seconds if payload else None
    background_tasks.add_task(_process_video_background, video_id, interval)
    return {
        "video_id": video.id,
        "status": "processing",
        "message": "Processing started. Poll /api/videos/{video_id}/status for completion.",
    }


@router.get("", response_model=list[VideoOut])
def list_videos(
    session_id: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = (
        select(Video)
        .join(MonitoringSession, MonitoringSession.id == Video.session_id)
        .where(MonitoringSession.user_id == user.id)
        .order_by(Video.created_at.desc())
    )
    if session_id:
        stmt = stmt.where(Video.session_id == session_id)
    return [VideoOut.model_validate(v) for v in db.execute(stmt).scalars().all()]


@router.get("/{video_id}", response_model=VideoOut)
def get_video(video_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    video = _owned_video(db, video_id, user.id)
    return VideoOut.model_validate(video)


@router.get("/{video_id}/status", response_model=ProcessStatusOut)
def video_status(video_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    video = _owned_video(db, video_id, user.id)
    return ProcessStatusOut(
        video_id=video.id,
        processing_status=video.processing_status,
        frames_processed=video.frames_processed,
        error_message=video.error_message,
    )


# --------------------------------------------------------------------------
# Simulated scenarios
# --------------------------------------------------------------------------
def _make_placeholder_image(path: Path, text: str) -> None:
    """Render a simple labelled placeholder frame for simulated scenarios."""
    img = np.full((480, 640, 3), 24, dtype=np.uint8)
    # faux scene: gradient sky + ground line
    sky = np.linspace(20, 60, 480, dtype=np.uint8)
    img[:, :, 1] = sky[:, None]
    img[320:, :, 0] = 70
    cv2.rectangle(img, (40, 240), (600, 420), (140, 160, 180), -1)
    cv2.putText(
        img,
        "SIMULATED FRAME",
        (40, 60),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.9,
        (120, 200, 255),
        2,
    )
    cv2.putText(
        img,
        text[:90],
        (40, 460),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (220, 220, 220),
        1,
    )
    cv2.imwrite(str(path), img)


@router.post("/simulate", status_code=201)
def simulate_scenario(
    payload: SimulateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Load a deterministic demo scenario (simulated observations, labelled)."""
    if payload.scenario not in SCENARIOS:
        raise HTTPException(status_code=404, detail="Unknown scenario")

    scenario = SCENARIOS[payload.scenario]
    now = datetime.now(timezone.utc)
    if payload.session_id:
        session = _owned_session(db, payload.session_id, user.id)
        session_id = session.id
        anchor = session.start_time or session.created_at or now
        # Time-of-day-sensitive fixtures preserve their named rule window.
        # Other scenarios start on the selected session clock so event, alert,
        # video and telemetry timestamps stay in one coherent mission window.
        if payload.scenario in {"normal_activity", "midnight_loitering"}:
            scenario_base = scenario_base_near_anchor(payload.scenario, anchor)
        else:
            scenario_base = anchor
            if scenario_base.tzinfo is None:
                scenario_base = scenario_base.replace(tzinfo=timezone.utc)
            else:
                scenario_base = scenario_base.astimezone(timezone.utc)
    else:
        scenario_base = scenario_base_near_anchor(payload.scenario, now)
        session = MonitoringSession(
            user_id=user.id,
            name=f"{scenario['name']} (simulated)",
            drone_id="DRN-SIM-001",
            status="stopped",
            start_time=scenario_base,
            end_time=scenario_base,
            created_at=scenario_base,
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        session_id = session.id

    video = Video(
        session_id=session_id,
        filename=f"simulated::{payload.scenario}",
        storage_path="",
        processing_status="completed",
        sample_interval=0,
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    correlator = EventCorrelator()
    frames_created = 0
    out_dir = settings.frame_dir / video.id
    out_dir.mkdir(parents=True, exist_ok=True)

    for f in scenario_frames(payload.scenario, base=scenario_base):
        image_path = out_dir / f"sim_frame_{f['frame_number']:03d}.png"
        _make_placeholder_image(image_path, f["caption"])

        # Persist the frame with simulated observations (labelled).
        from app.database.models import DetectedObject, Frame

        frame = Frame(
            video_id=video.id,
            session_id=session_id,
            frame_number=f["frame_number"],
            timestamp=f["timestamp"],
            image_path=str(image_path),
            caption=f["caption"],
            location=f["location"],
            altitude=scenario["altitude"],
            drone_location={"zone": f["location"], "is_simulated": True},
            meta_info={
                "objects": f["objects"],
                "scene": "Scripted scenario observation.",
                "activity": "scripted",
                "vision_provider": "simulated",
                "simulated": True,
                "confidence_available": False,
            },
        )
        db.add(frame)
        db.commit()
        db.refresh(frame)
        for obj in f["objects"]:
            db.add(
                DetectedObject(
                    frame_id=frame.id,
                    category=obj["category"],
                    description=obj["description"],
                    attributes=obj.get("attributes", {}),
                    confidence=None,
                )
            )
        db.commit()

        events = correlator.correlate_frame(db, session_id, frame, f["objects"])
        for event in events:
            create_alert_for_event(db, event)
        frames_created += 1

    # Scenario D: inject a low-battery telemetry record -> safety event + alert.
    if payload.scenario == "drone_safety":
        record = {
            "id": uuid.uuid4().hex,
            "session_id": session_id,
            "timestamp": scenario_base + timedelta(minutes=1),
            "latitude": 17.4048,
            "longitude": 78.4765,
            "zone": scenario["zone"],
            "altitude": scenario["altitude"],
            "speed": 3.2,
            "heading": 180.0,
            "battery": settings.low_battery_threshold_pct - 5.0,
            "flight_status": "flying",
            "is_simulated": True,
        }
        telemetry_row = record_telemetry(db, record)
        for event in evaluate_safety(db, telemetry_row):
            create_alert_for_event(db, event)

    return {
        "session_id": session_id,
        "video_id": video.id,
        "scenario": payload.scenario,
        "frames_created": frames_created,
        "label": "SIMULATED observations - not genuine VLM output",
    }
