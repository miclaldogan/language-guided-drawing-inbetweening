"""Keyed secrets: encryption of authenticator seeds and hashing of short codes (NFR-13)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time

from cryptography.fernet import Fernet

from .config import Settings


class Vault:
    def __init__(self, settings: Settings) -> None:
        key = settings.secret_key.get_secret_value()
        if len(key) < 32:
            if settings.cookie_secure:
                raise RuntimeError("CUE_SECRET_KEY must have at least 32 characters")
            key = key or "local-development-only-not-a-secret"
        root = key.encode()
        derive = lambda label: hmac.new(root, label, hashlib.sha256).digest()  # noqa: E731
        self._mac = derive(b"codes")
        self._fernet = Fernet(base64.urlsafe_b64encode(derive(b"fernet")))

    def seal(self, data: bytes) -> bytes:
        return self._fernet.encrypt(data)

    def open(self, data: bytes) -> bytes:
        return self._fernet.decrypt(data)

    def code_hash(self, purpose: str, owner: object, code: str) -> bytes:
        message = f"{purpose}|{owner}|{code}".encode()
        return hmac.new(self._mac, message, hashlib.sha256).digest()


def new_code() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def new_recovery_code() -> str:
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"  # no look-alikes
    text = "".join(secrets.choice(alphabet) for _ in range(12))
    return f"{text[:4]}-{text[4:8]}-{text[8:]}"


def totp(secret: bytes, step: int) -> str:
    """RFC 6238 with SHA-1, 30 seconds and six digits: what authenticator apps expect."""
    digest = hmac.new(secret, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 15
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 10**6:06d}"


def totp_step(secret: bytes, code: str, after: int, now: float | None = None) -> int | None:
    """The matching time step (one step of clock drift either way) that is newer than ``after``."""
    current = int((time.time() if now is None else now) // 30)
    for step in (current, current - 1, current + 1):
        if step > after and hmac.compare_digest(totp(secret, step), code):
            return step
    return None
