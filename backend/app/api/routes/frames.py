"""Frame listing, detail, search (FTS5) and image serving.

C1 fix: all queries scoped to the requesting user via their monitoring
sessions. H2 fix: the ``object_type`` filter is applied in SQL (EXISTS
subquery) *before* offset/limit. H5 fix: frame images are served with
short-lived, frame-bound image tokens instead of the long-lived auth token.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import bearer_scheme, get_current_user
from app.core.security import create_image_token, get_token_version, validate_image_token, validate_token
from app.database.db import get_db
from app.database.models import DetectedObject, Frame, MonitoringSession, User
from app.schemas.domain import FrameOut, FrameSearchResult
from app.agent.tools import search_frames as fts_search_frames

router = APIRouter(prefix="/api/frames", tags=["frames"])


def _scope(stmt, user_id: str):
    return stmt.join(MonitoringSession, Frame.session_id == MonitoringSession.id).where(
        MonitoringSession.user_id == user_id
    )


@router.get("", response_model=list[FrameOut])
def list_frames(
    session_id: str | None = None,
    video_id: str | None = None,
    location: str | None = None,
    object_type: str | None = None,
    limit: int = Query(default=50, le=200),
    offset: int = 0,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = _scope(select(Frame), user.id).order_by(Frame.timestamp.desc())
    # H2: apply object_type as a SQL EXISTS subquery *before* offset/limit.
    if object_type:
        stmt = stmt.where(Frame.objects.any(DetectedObject.category == object_type))
    if session_id:
        stmt = stmt.where(Frame.session_id == session_id)
    if video_id:
        stmt = stmt.where(Frame.video_id == video_id)
    if location:
        stmt = stmt.where(Frame.location == location)
    stmt = stmt.offset(offset).limit(limit)
    frames = db.execute(stmt).scalars().all()
    return [FrameOut.model_validate(f) for f in frames]


@router.get("/search", response_model=list[FrameSearchResult])
def search_frames(
    query: str = "",
    object_type: str | None = None,
    object_description: str | None = None,
    location: str | None = None,
    session_id: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    limit: int = Query(default=10, le=100),
    offset: int = 0,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = fts_search_frames(
        db,
        query=query,
        session_id=session_id,
        object_type=object_type,
        object_description=object_description,
        location=location,
        start_time=start_time,
        end_time=end_time,
        limit=limit,
        offset=offset,
        user_id=user.id,
    )
    return [
        FrameSearchResult(frame=FrameOut.model_validate(f), match_type=result["match_type"], score=result["score"])
        for f in _hydrate(db, result["results"])
    ]


def _hydrate(db: Session, summaries: list[dict]) -> list[Frame]:
    out = []
    for s in summaries:
        frame = db.get(Frame, s["frame_id"])
        if frame is not None:
            out.append(frame)
    return out


@router.get("/{frame_id}", response_model=FrameOut)
def get_frame(frame_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    frame = db.execute(
        _scope(select(Frame).where(Frame.id == frame_id), user.id)
    ).scalars().first()
    if frame is None:
        raise HTTPException(status_code=404, detail="Frame not found")
    return FrameOut.model_validate(frame)


@router.get("/{frame_id}/image-token")
def get_frame_image_token(
    frame_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Issue a short-lived (5 min), frame-bound image token (H5).

    Called by the frontend (with the Bearer header) before rendering an
    <img>, so the long-lived auth token never appears in a URL.
    """
    frame = db.execute(
        _scope(select(Frame).where(Frame.id == frame_id), user.id)
    ).scalars().first()
    if frame is None:
        raise HTTPException(status_code=404, detail="Frame not found")
    return {
        "token": create_image_token(frame_id, user.id, user.token_version),
        "url": f"/api/frames/{frame_id}/image?token=",
    }


def _resolve_user(
    token: str | None,
    credentials: HTTPAuthorizationCredentials | None,
    db: Session,
    frame_id: str,
) -> User:
    """Resolve a short-lived image token or a revocation-checked Bearer token."""
    if token:
        image_identity = validate_image_token(token, frame_id=frame_id)
        if image_identity is None:
            raise HTTPException(status_code=401, detail="Invalid or expired image token")
        user_id, token_version = image_identity
    elif credentials is not None:
        user_id = validate_token(credentials.credentials)
        token_version = get_token_version(credentials.credentials)
        if user_id is None or token_version is None:
            raise HTTPException(status_code=401, detail="Invalid or expired token")
    else:
        raise HTTPException(status_code=401, detail="Not authenticated")

    user = db.execute(select(User).where(User.id == user_id)).scalars().first()
    if user is None or user.token_version != token_version:
        raise HTTPException(status_code=401, detail="Token has been revoked")
    return user


@router.get("/{frame_id}/image")
def get_frame_image(
    frame_id: str,
    token: str | None = Query(None),
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    user = _resolve_user(token, credentials, db, frame_id)
    frame = db.execute(
        _scope(select(Frame).where(Frame.id == frame_id), user.id)
    ).scalars().first()
    if frame is None:
        raise HTTPException(status_code=404, detail="Frame not found")
    try:
        path = Path(frame.image_path).resolve(strict=True)
        root = settings.frame_dir.resolve(strict=True)
        path.relative_to(root)
    except (OSError, RuntimeError, ValueError):
        raise HTTPException(status_code=404, detail="Frame image not available") from None
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Frame image not available")
    return FileResponse(str(path), headers={"Cache-Control": "private, no-store"})
