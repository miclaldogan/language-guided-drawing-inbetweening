"""Fixed-window request limits kept in the database, so a restart does not reset them (NFR-08)."""

from __future__ import annotations

import hashlib

from fastapi import Request
from psycopg import Connection

from .deps import client_ip
from .errors import ApiError

_HIT = """
INSERT INTO rate_limit AS r (key, window_start, hits) VALUES (%(key)s, clock_timestamp(), 1)
ON CONFLICT (key) DO UPDATE SET
    hits = CASE WHEN r.window_start < clock_timestamp() - make_interval(secs => %(window)s)
                THEN 1 ELSE r.hits + 1 END,
    window_start = CASE WHEN r.window_start < clock_timestamp() - make_interval(secs => %(window)s)
                        THEN clock_timestamp() ELSE r.window_start END
RETURNING hits, ceil(extract(epoch FROM window_start - clock_timestamp()) + %(window)s)::int AS wait
"""


def limit(conn: Connection, name: str, subject: object, allowed: int, window: int) -> None:
    digest = hashlib.sha256(f"{name}|{subject}".encode()).hexdigest()
    row = conn.execute(_HIT, {"key": digest, "window": window}).fetchone()
    if row["hits"] > allowed:
        minutes = max(1, -(-row["wait"] // 60))
        unit = "minute" if minutes == 1 else "minutes"
        raise ApiError(
            429, "too_many_attempts", f"Too many attempts. Try again in {minutes} {unit}."
        )


def limit_login(conn: Connection, request: Request, email: str) -> None:
    ip = client_ip(request)
    limit(conn, "login-ip", ip, 100, 900)
    # Counting account and address together keeps a stranger from locking the owner out.
    limit(conn, "login-pair", f"{email}|{ip}", 10, 900)
    limit(conn, "login-account", email, 60, 900)
