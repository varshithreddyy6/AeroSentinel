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


def create_token(user_id: str) -> str:
    return _serializer.dumps({"uid": user_id})


def validate_token(token: str) -> str | None:
    """Return the user id for a valid token, else None."""
    try:
        data = _serializer.loads(token, max_age=settings.token_max_age_seconds)
    except (BadSignature, SignatureExpired):
        return None
    uid = data.get("uid")
    return uid if isinstance(uid, str) else None
