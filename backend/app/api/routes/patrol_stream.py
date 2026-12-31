"""Simulated live-patrol streaming endpoints.

The source is a prerecorded video replayed through OpenCV, with simulated
telemetry. Browser image requests use a short-lived, session-bound stream token
because native ``<img>`` requests cannot attach an Authorization header.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import bearer_scheme, get_current_user
from app.core.security import (
    STREAM_TOKEN_MAX_AGE_SECONDS,
    create_stream_token,
    get_token_version,
    validate_stream_token,
    validate_token,
)
from app.database.db import get_db
from app.database.models import MonitoringSession, User, Video
from app.services.patrol_stream import PatrolStreamError, patrol_stream

router = APIRouter(prefix="/api/patrol-stream", tags=["patrol-stream"])


class PatrolStartRequest(BaseModel):
    session_id: str
    video_path: str | None = None
    sample_interval: float | None = Field(default=None, gt=0, le=10)
    speed: float = Field(default=1.0, gt=0, le=16)


def _owned_session(db: Session, session_id: str, user_id: str) -> MonitoringSession:
    row = db.execute(
        select(MonitoringSession).where(
            MonitoringSession.id == session_id,
            MonitoringSession.user_id == user_id,
        )
    ).scalars().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Monitoring session not found")
    return row


def _allowed_video_roots() -> tuple[Path, ...]:
    """Roots that may contain an uploaded or bundled replay video."""
    roots = (
        settings.video_dir.resolve(),
        settings.demo_scenario_dir.resolve(),
        (settings.data_dir / "demo_videos").resolve(),
    )
    return tuple(dict.fromkeys(roots))


def _safe_video_path(candidate: str | Path) -> Path:
    """Resolve a video and require a regular supported file under app storage."""
    try:
        path = Path(candidate).expanduser().resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        raise HTTPException(status_code=400, detail="Video file is not available") from None
    if not path.is_file():
        raise HTTPException(status_code=400, detail="Video path must name a file")
    if path.suffix.lower() not in settings.allowed_video_extensions:
        raise HTTPException(status_code=400, detail="Unsupported video file type")
    if not any(path.is_relative_to(root) for root in _allowed_video_roots()):
        raise HTTPException(status_code=400, detail="Video path is outside approved storage")
    return path


def _resolve_video_path(db: Session, session_id: str, explicit: str | None) -> Path:
    """Choose an owned upload or bundled demo, never an arbitrary filesystem path."""
    if explicit:
        explicit_path = _safe_video_path(explicit)
        upload_root = settings.video_dir.resolve()
        if explicit_path.is_relative_to(upload_root):
            owned_videos = db.execute(
                select(Video).where(Video.session_id == session_id)
            ).scalars().all()
            for owned_video in owned_videos:
                try:
                    if owned_video.storage_path and _safe_video_path(owned_video.storage_path) == explicit_path:
                        return explicit_path
                except HTTPException:
                    continue
            raise HTTPException(status_code=404, detail="Uploaded video not found in this session")
        return explicit_path

    # Prefer the session's existing uploaded source.
    video = db.execute(
        select(Video)
        .where(Video.session_id == session_id)
        .order_by(Video.created_at)
        .limit(1)
    ).scalars().first()
    if video and video.storage_path:
        try:
            return _safe_video_path(video.storage_path)
        except HTTPException:
            if Path(video.storage_path).exists():
                raise

    # Only bundled demo assets may be shared across sessions. Never fall back
    # to an arbitrary file in video_dir, which contains other users' uploads.
    for root in (
        settings.data_dir / "demo_videos",
        settings.demo_scenario_dir,
    ):
        if not root.exists():
            continue
        for candidate in sorted(root.glob("*")):
            if candidate.suffix.lower() in settings.allowed_video_extensions:
                return _safe_video_path(candidate)
    raise HTTPException(status_code=400, detail="No bundled video available for simulated patrol")


def _video_id_for_patrol(db: Session, session_id: str, video_path: Path) -> str:
    """Return a same-session Video row so patrol frames retain a valid FK."""
    canonical = str(video_path)
    rows = db.execute(
        select(Video).where(Video.session_id == session_id).order_by(Video.created_at)
    ).scalars().all()
    for row in rows:
        try:
            if row.storage_path and _safe_video_path(row.storage_path) == video_path:
                return row.id
        except HTTPException:
            continue

    video = Video(
        session_id=session_id,
        # Patrol replay references a bundled demo asset, not a user upload.
        filename=f"simulated-patrol ({video_path.name})",
        storage_path=canonical,
        sample_interval=settings.default_sample_interval_seconds,
        processing_status="completed",
        frames_processed=0,
    )
    db.add(video)
    db.commit()
    db.refresh(video)
    return video.id


@router.post("/start")
def start_patrol(
    payload: PatrolStartRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = _owned_session(db, payload.session_id, user.id)
    video_path = _resolve_video_path(db, session.id, payload.video_path)
    video_id = _video_id_for_patrol(db, session.id, video_path)
    try:
        return patrol_stream.start(
            session.id,
            video_path=video_path,
            video_id=video_id,
            sample_interval=payload.sample_interval,
            speed=payload.speed,
        )
    except PatrolStreamError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{session_id}/pause")
def pause_patrol(session_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _owned_session(db, session_id, user.id)
    try:
        return patrol_stream.pause(session_id)
    except PatrolStreamError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{session_id}/resume")
def resume_patrol(session_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _owned_session(db, session_id, user.id)
    try:
        return patrol_stream.resume(session_id)
    except PatrolStreamError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{session_id}/stop")
def stop_patrol(session_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _owned_session(db, session_id, user.id)
    try:
        return patrol_stream.stop(session_id)
    except PatrolStreamError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{session_id}/reset")
def reset_patrol(session_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Reset playback to docked and zero the clock; keep persisted evidence."""
    _owned_session(db, session_id, user.id)
    try:
        return patrol_stream.reset(session_id)
    except PatrolStreamError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{session_id}/status")
def patrol_status(session_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _owned_session(db, session_id, user.id)
    return patrol_stream.status(session_id)


@router.get("/{session_id}/stream-token")
def create_patrol_stream_token(
    session_id: str,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Issue a short-lived token for a native browser ``<img>`` request."""
    _owned_session(db, session_id, user.id)
    token = create_stream_token(session_id, user.id, user.token_version)
    response.headers["Cache-Control"] = "no-store"
    return {
        "url": f"/api/patrol-stream/{session_id}/stream?token={token}",
        "expires_in_seconds": STREAM_TOKEN_MAX_AGE_SECONDS,
    }


def _stream_user(
    session_id: str,
    db: Session,
    token: str | None,
    credentials: HTTPAuthorizationCredentials | None,
) -> User:
    """Resolve and revoke-check a browser token or a normal Bearer token."""
    if token:
        token_data = validate_stream_token(token, session_id)
        if token_data is None:
            raise HTTPException(status_code=401, detail="Invalid or expired stream token")
        user_id, token_version = token_data
    elif credentials is not None:
        user_id = validate_token(credentials.credentials)
        token_version = get_token_version(credentials.credentials)
        if user_id is None or token_version is None:
            raise HTTPException(status_code=401, detail="Invalid or expired token")
    else:
        raise HTTPException(status_code=401, detail="Authentication required")

    user = db.execute(select(User).where(User.id == user_id)).scalars().first()
    if user is None or user.token_version != token_version:
        raise HTTPException(status_code=401, detail="Token has been revoked")
    _owned_session(db, session_id, user.id)
    return user


@router.get("/{session_id}/stream")
def patrol_mjpeg(
    session_id: str,
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    """Stream prerecorded frames with browser-compatible short-lived auth."""
    _stream_user(session_id, db, token, credentials)
    db.close()
    return StreamingResponse(
        patrol_stream.mjpeg_stream(session_id),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={
            "Cache-Control": "no-cache, no-store",
            "X-Simulation-Label": "SIMULATED PATROL - PRERECORDED VIDEO",
            "Pragma": "no-cache",
            "Referrer-Policy": "no-referrer",
            "Cross-Origin-Resource-Policy": "same-origin",
        },
    )
