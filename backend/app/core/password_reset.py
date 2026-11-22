"""Password reset tokens.

A reset link carries a signed token, so no database table is needed:
- it expires after RESET_TOKEN_MINUTES;
- it is signed with a key derived from SECRET_KEY, so it can never be used as a
  login token (get_current_user cannot decode it), and a login token cannot be
  used to reset a password;
- it holds a fingerprint of the current password hash. Once the password has
  changed, the fingerprint no longer matches: each link works only once.
"""
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from jose import JWTError, jwt

from app.core.config import settings

RESET_TOKEN_MINUTES = 30
PURPOSE = "password_reset"


def _signing_key() -> str:
    return f"{settings.SECRET_KEY}:{PURPOSE}"


def password_fingerprint(password_hash: str) -> str:
    """Short, one-way fingerprint of the stored hash (the hash itself never leaves the server)."""
    return hashlib.sha256(password_hash.encode("utf-8")).hexdigest()[:32]


def create_reset_token(user_id: int, password_hash: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=RESET_TOKEN_MINUTES)
    claims = {
        "uid": user_id,  # not "sub": this token is not a login token
        "pwd": password_fingerprint(password_hash),
        "purpose": PURPOSE,
        "exp": expire,
    }
    return jwt.encode(claims, _signing_key(), algorithm=settings.JWT_ALGORITHM)


def read_reset_token(token: str) -> Optional[Tuple[int, str]]:
    """Return (user id, password fingerprint), or None if the token is invalid or expired."""
    try:
        claims = jwt.decode(token, _signing_key(), algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        return None
    if claims.get("purpose") != PURPOSE:
        return None
    try:
        return int(claims["uid"]), str(claims["pwd"])
    except (KeyError, TypeError, ValueError):
        return None
