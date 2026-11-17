"""Password hashing and session tokens (NFR-01).

Passwords are stored as Argon2id PHC strings. A session is a random 256-bit token handed to the
browser in an HttpOnly cookie; only its SHA-256 digest is stored, so a database leak does not
reveal usable sessions.
"""

from __future__ import annotations

import hashlib
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()  # Argon2id with the library's current recommended parameters
# Verified when the e-mail is unknown, so that both login failures take the same time.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(raw: str) -> str | None:
    """Lower-cased, trimmed address, or ``None`` when it cannot be an e-mail address."""
    email = raw.strip().lower()
    if not 3 <= len(email) <= 254 or not _EMAIL.match(email):
        return None
    return email


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, stored_hash: str | None) -> bool:
    try:
        return _hasher.verify(stored_hash or _DUMMY_HASH, password) and stored_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def new_session_token() -> tuple[str, bytes]:
    """Return the raw token for the cookie and the digest for ``auth_session.token_hash``."""
    token = secrets.token_urlsafe(32)
    return token, token_digest(token)


def token_digest(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()
