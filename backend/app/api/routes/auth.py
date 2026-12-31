"""Authentication endpoints: register, login, logout, current user.

H1 fix: emails are normalized to lowercase at the boundary, so the same
email cannot be registered with different casing and login is
case-insensitive.

H4 fix: app-side rate limiting on register/login, password strength rules,
and timing equalization for unknown users (a dummy PBKDF2 hash is run so
response time doesn't reveal whether an email exists).
"""
from __future__ import annotations

import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.rate_limit import check_ip_rate, check_login_rate, check_register_rate, rate_limit_headers
from app.core.security import create_token, get_token_version, hash_password, verify_password
from app.database.db import get_db
from app.database.models import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = logging.getLogger(__name__)

# Minimal password strength: at least one letter and one digit.
_PASSWORD_RULE = re.compile(r"(?=.*[A-Za-z])(?=.*\d).+")


def _client_key(request: Request, fallback: str) -> str:
    """Rate-limit key: prefer the client IP, fall back to the email."""
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else fallback


def _strength_error(password: str) -> str | None:
    if not _PASSWORD_RULE.match(password):
        return "Password must contain at least one letter and one digit"
    return None


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower()
    client_ip = _client_key(request, email)
    if not check_ip_rate(client_ip) or not check_register_rate(f"{client_ip}|{email}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests - please wait a minute and try again",
            headers=rate_limit_headers(),
        )
    # H1: case-insensitive duplicate check first (409) so a taken email is
    # reported regardless of password strength.
    existing = db.execute(
        select(User).where(func.lower(User.email) == email)
    ).scalars().first()
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    strength_err = _strength_error(payload.password)
    if strength_err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=strength_err)
    password_hash, salt = hash_password(payload.password)
    user = User(email=email, password_hash=password_hash, salt=salt, token_version=0)
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenResponse(access_token=create_token(user.id, user.token_version), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower()
    client_ip = _client_key(request, email)
    if not check_ip_rate(client_ip) or not check_login_rate(f"{client_ip}|{email}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests - please wait a minute and try again",
            headers=rate_limit_headers(),
        )
    user = db.execute(select(User).where(func.lower(User.email) == email)).scalars().first()
    # H4-5: equalize timing for unknown users by running a dummy hash.
    if user is None:
        hash_password(payload.password, "00" * 16)
        # Generic message to avoid user enumeration.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password"
        )
    if not verify_password(payload.password, user.password_hash, user.salt):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password"
        )
    return TokenResponse(access_token=create_token(user.id, user.token_version), user=UserOut.model_validate(user))


@router.post("/logout")
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # F-04 fix: revoke all outstanding tokens for this user by bumping the
    # token version. Any token embedding the old version fails validation on
    # the next request (see deps.get_current_user), so a stolen token cannot
    # be reused after logout.
    user.token_version = (user.token_version or 0) + 1
    db.commit()
    return {"message": "Logged out successfully. All sessions have been revoked."}


@router.delete("/account", status_code=204)
def delete_account(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Delete an account, dependent records, and files owned by its sessions."""
    from pathlib import Path

    from app.core.config import settings
    from app.database.models import (
        AgentConversation,
        AgentMessage,
        Alert,
        DetectedObject,
        Event,
        Frame,
        MonitoringSession,
        ObjectTrack,
        Telemetry,
        Video,
    )
    from app.services.patrol_stream import PatrolStreamError, patrol_stream
    from app.simulation.telemetry_simulator import simulator

    session_ids = [
        row[0]
        for row in db.execute(
            select(MonitoringSession.id).where(MonitoringSession.user_id == user.id)
        ).all()
    ]

    # Stop active workers before removing their session/frames. If one cannot
    # stop, leave the account and its data intact rather than race a deletion.
    for session_id in session_ids:
        try:
            patrol_stream.stop(session_id)
            simulator.stop(session_id)
            if simulator.is_running(session_id):
                raise HTTPException(status_code=409, detail="Could not stop active telemetry")
        except PatrolStreamError as exc:
            raise HTTPException(status_code=409, detail="Could not stop an active patrol") from exc

    paths_to_remove: set[str] = set()
    if session_ids:
        paths_to_remove.update(
            row[0]
            for row in db.execute(
                select(Video.storage_path).where(Video.session_id.in_(session_ids))
            ).all()
            if row[0]
        )
        paths_to_remove.update(
            row[0]
            for row in db.execute(
                select(Frame.image_path).where(Frame.session_id.in_(session_ids))
            ).all()
            if row[0]
        )

    # AgentConversation.session_id has a foreign key to monitoring_sessions,
    # so conversations and messages must be removed before their sessions.
    conversation_ids = select(AgentConversation.id).where(AgentConversation.user_id == user.id)
    db.query(AgentMessage).filter(AgentMessage.conversation_id.in_(conversation_ids)).delete(
        synchronize_session=False
    )
    db.query(AgentConversation).filter(AgentConversation.user_id == user.id).delete(
        synchronize_session=False
    )

    if session_ids:
        db.query(Alert).filter(Alert.session_id.in_(session_ids)).delete(
            synchronize_session=False
        )
        db.query(Event).filter(Event.session_id.in_(session_ids)).delete(
            synchronize_session=False
        )
        db.query(DetectedObject).filter(
            DetectedObject.frame_id.in_(select(Frame.id).where(Frame.session_id.in_(session_ids)))
        ).delete(synchronize_session=False)
        db.query(ObjectTrack).filter(ObjectTrack.session_id.in_(session_ids)).delete(
            synchronize_session=False
        )
        db.query(Frame).filter(Frame.session_id.in_(session_ids)).delete(
            synchronize_session=False
        )
        db.query(Telemetry).filter(Telemetry.session_id.in_(session_ids)).delete(
            synchronize_session=False
        )
        db.query(Video).filter(Video.session_id.in_(session_ids)).delete(
            synchronize_session=False
        )
        db.query(MonitoringSession).filter(
            MonitoringSession.user_id == user.id
        ).delete(synchronize_session=False)

    db.delete(user)
    db.commit()

    # Filesystem cleanup occurs only after the DB commit, and only under the
    # application-owned upload/frame roots. Bundled demo videos are retained.
    allowed_roots = (settings.video_dir.resolve(), settings.frame_dir.resolve())
    for raw_path in paths_to_remove:
        try:
            path = Path(raw_path).expanduser().resolve()
            if path.is_file() and any(path.is_relative_to(root) for root in allowed_roots):
                path.unlink(missing_ok=True)
        except (OSError, RuntimeError, ValueError) as exc:
            logger.warning("Could not remove owned account file %r: %s", raw_path, exc)
    return None


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
