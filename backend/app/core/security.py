"""Authentication security helpers: password hashing and signed tokens.

Passwords are hashed with PBKDF2-HMAC-SHA256 and a per-user random salt.
Session tokens are signed, time-limited values (itsdangerous) carrying only
the user id - no sensitive payload is stored in the token itself.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.core.config import settings

_serializer = URLSafeTimedSerializer(settings.secret_key, salt="auth-token")
# H5: short-lived, single-purpose image tokens (frame-bound, 5-minute expiry).
_image_serializer = URLSafeTimedSerializer(settings.secret_key, salt="image-token")
_stream_serializer = URLSafeTimedSerializer(settings.secret_key, salt="patrol-stream-token")
IMAGE_TOKEN_MAX_AGE_SECONDS = 300
STREAM_TOKEN_MAX_AGE_SECONDS = 300


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    """Return (password_hash, salt) using PBKDF2-HMAC-SHA256."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), settings.pbkdf2_iterations
    )
    return digest.hex(), salt


def verify_password(password: str, password_hash: str, salt: str) -> bool:
    """Constant-time verification of a password against its stored hash."""
    candidate, _ = hash_password(password, salt)
    return hmac.compare_digest(candidate, password_hash)


def create_token(user_id: str, token_version: int = 0) -> str:
    """Issue a signed token embedding the user id and current token version.

    F-04 fix: the ``ver`` field is checked against the user's current
    ``token_version`` on every request. Bumping that value on logout
    invalidates all previously issued tokens (revocation).
    """
    return _serializer.dumps({"uid": user_id, "ver": token_version})


def validate_token(token: str) -> str | None:
    """Return the user id for a valid token, else None.

    Note: signature/expiry are checked here; the token *version* is verified
    against the live user record by ``get_current_user`` (it needs DB access),
    so revocation takes effect immediately after logout.
    """
    try:
        data = _serializer.loads(token, max_age=settings.token_max_age_seconds)
    except (BadSignature, SignatureExpired):
        return None
    uid = data.get("uid")
    return uid if isinstance(uid, str) else None


def get_token_version(token: str) -> int | None:
    """Return the embedded token version, or None if the token is invalid."""
    try:
        data = _serializer.loads(token, max_age=settings.token_max_age_seconds)
    except (BadSignature, SignatureExpired):
        return None
    ver = data.get("ver")
    return ver if isinstance(ver, int) else 0


def create_image_token(frame_id: str, user_id: str, token_version: int = 0) -> str:
    """Create a short-lived, frame- and user-bound image token (H5)."""
    return _image_serializer.dumps({"frame": frame_id, "uid": user_id, "ver": token_version})


def validate_image_token(token: str, frame_id: str | None = None) -> tuple[str, int] | None:
    """Return (user id, token version) for a valid short-lived image token.

    If ``frame_id`` is provided, the token's bound frame must match.
    """
    try:
        data = _image_serializer.loads(token, max_age=IMAGE_TOKEN_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired):
        return None
    if not isinstance(data, dict) or (frame_id is not None and data.get("frame") != frame_id):
        return None
    uid = data.get("uid")
    version = data.get("ver", 0)
    if not isinstance(uid, str) or not isinstance(version, int):
        return None
    return uid, version


def create_stream_token(session_id: str, user_id: str, token_version: int = 0) -> str:
    """Issue a short-lived, session-bound token for a browser MJPEG request."""
    return _stream_serializer.dumps({"sid": session_id, "uid": user_id, "ver": token_version})


def validate_stream_token(token: str, session_id: str) -> tuple[str, int] | None:
    """Return (user_id, token_version) if the token is valid for this session."""
    try:
        data = _stream_serializer.loads(token, max_age=STREAM_TOKEN_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired):
        return None
    if not isinstance(data, dict) or data.get("sid") != session_id:
        return None
    uid = data.get("uid")
    version = data.get("ver")
    if not isinstance(uid, str) or not isinstance(version, int):
        return None
    return uid, version
