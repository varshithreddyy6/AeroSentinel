"""Video upload, processing, image analysis and scenario simulation."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user
from app.database.db import get_db
from app.database.models import MonitoringSession, Telemetry, User, Video
from app.models.telemetry_helpers import record_telemetry
from app.schemas.video import ImageUploadOut, ProcessRequest, ProcessStatusOut, SimulateRequest, VideoOut
from app.services.alert_engine import create_alert_for_event
from app.services.event_correlator import EventCorrelator
from app.services.telemetry_processor import evaluate_safety
from app.services.video_processor import (
    VideoProcessingError,
    analyze_single_image,
    process_video,
    save_uploaded_video,
)
from app.simulation.scenarios import SCENARIOS, scenario_frames

router = APIRouter(prefix="/api/videos", tags=["videos"])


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
    content = await file.read()
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File exceeds the maximum upload size")
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    session = db.get(MonitoringSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Monitoring session not found")
    video = save_uploaded_video(db, session_id, file.filename, content)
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
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    dest = settings.frame_dir / f"upload_{uuid.uuid4().hex}{ext}"
    dest.write_bytes(content)
    if session_id and db.get(MonitoringSession, session_id) is None:
        raise HTTPException(status_code=404, detail="Monitoring session not found")
    try:
        result = analyze_single_image(db, session_id, dest, location=location)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Image analysis failed: {str(exc)[:200]}")
    return ImageUploadOut(
        frame_id=result["frame_id"],
        caption=result["caption"],
        location=result["location"],
        objects=result["objects"],
        provider=result["provider"],
        simulated=result["simulated"],
    )


@router.post("/{video_id}/process")
def process_video_route(
    video_id: str,
    payload: ProcessRequest | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        summary = process_video(db, video_id, payload.sample_interval_seconds if payload else None)
    except VideoProcessingError as exc:
        video = db.get(Video, video_id)
        if video is None:
            raise HTTPException(status_code=404, detail="Video not found")
        raise HTTPException(status_code=422, detail=str(exc))
    return summary


@router.get("", response_model=list[VideoOut])
def list_videos(
    session_id: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Video).order_by(Video.created_at.desc())
    if session_id:
        stmt = stmt.where(Video.session_id == session_id)
    return [VideoOut.model_validate(v) for v in db.execute(stmt).scalars().all()]


@router.get("/{video_id}", response_model=VideoOut)
def get_video(video_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    return VideoOut.model_validate(video)


@router.get("/{video_id}/status", response_model=ProcessStatusOut)
def video_status(video_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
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
    if payload.session_id:
        session = db.get(MonitoringSession, payload.session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Monitoring session not found")
        session_id = session.id
    else:
        session = MonitoringSession(
            name=f"{scenario['name']} (simulated)",
            drone_id="DRN-SIM-001",
            status="stopped",
            start_time=datetime.now(timezone.utc),
            end_time=datetime.now(timezone.utc),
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

    for f in scenario_frames(payload.scenario):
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
            "timestamp": datetime.now(timezone.utc),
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
