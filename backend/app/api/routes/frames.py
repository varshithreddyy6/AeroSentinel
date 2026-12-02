"""Frame listing, detail, search (FTS5) and image serving."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import bearer_scheme, get_current_user
from app.database.db import get_db
from app.database.models import DetectedObject, Frame, User
from app.schemas.domain import FrameOut, FrameSearchResult
from app.agent.tools import search_frames as fts_search_frames

router = APIRouter(prefix="/api/frames", tags=["frames"])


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
    stmt = select(Frame).order_by(Frame.timestamp.desc()).offset(offset).limit(limit)
    if session_id:
        stmt = stmt.where(Frame.session_id == session_id)
    if video_id:
        stmt = stmt.where(Frame.video_id == video_id)
    if location:
        stmt = stmt.where(Frame.location == location)
    frames = db.execute(stmt).scalars().all()
    if object_type:
        frames = [
            f for f in frames
            if any(o.category == object_type for o in f.objects)
        ]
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
    frame = db.get(Frame, frame_id)
    if frame is None:
        raise HTTPException(status_code=404, detail="Frame not found")
    return FrameOut.model_validate(frame)


def _optional_user(
    token: str | None,
    credentials: HTTPAuthorizationCredentials | None,
    db: Session,
) -> User:
    """Resolve the caller from either an Authorization header or a token
    query parameter (browsers cannot attach headers to <img src>)."""
    from app.core.security import validate_token

    if credentials is not None:
        uid = validate_token(credentials.credentials)
        if uid is None:
            raise HTTPException(status_code=401, detail="Invalid or expired token")
        user = db.execute(select(User).where(User.id == uid)).scalars().first()
        if user is None:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    if token:
        uid = validate_token(token)
        if uid is None:
            raise HTTPException(status_code=401, detail="Invalid or expired token")
        user = db.execute(select(User).where(User.id == uid)).scalars().first()
        if user is None:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    raise HTTPException(status_code=401, detail="Not authenticated")


@router.get("/{frame_id}/image")
def get_frame_image(
    frame_id: str,
    token: str | None = Query(None),
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    user = _optional_user(token, credentials, db)
    frame = db.get(Frame, frame_id)
    if frame is None:
        raise HTTPException(status_code=404, detail="Frame not found")
    path = Path(frame.image_path).resolve()
    root = settings.frame_dir.resolve()
    if not str(path).startswith(str(root)) or not path.is_file():
        raise HTTPException(status_code=404, detail="Frame image not available")
    return FileResponse(str(path))
