"""Request dependencies: database connection, media store and the signed-in user."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from psycopg import Connection

from . import queries
from .config import Settings
from .errors import ApiError
from .media import MediaStore
from .security import token_digest


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_store(request: Request) -> MediaStore:
    return request.app.state.store


def get_conn(request: Request) -> Iterator[Connection]:
    with request.app.state.pool.connection() as conn:
        yield conn


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
StoreDep = Annotated[MediaStore, Depends(get_store)]
ConnDep = Annotated[Connection, Depends(get_conn)]


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    email: str
    display_name: str | None
    session_digest: bytes


def current_user(request: Request, conn: ConnDep, settings: SettingsDep) -> CurrentUser:
    token = request.cookies.get(settings.cookie_name)
    if not token:
        raise ApiError(401, "unauthenticated", "Sign in to continue.")
    row = conn.execute(
        queries.SESSION_USER, (settings.session_touch_seconds, token_digest(token))
    ).fetchone()
    if row is None:
        raise ApiError(401, "unauthenticated", "Sign in to continue.")
    if row["stale"]:  # at most one write per session per minute
        conn.execute(queries.TOUCH_SESSION, (row["session_id"],))
    return CurrentUser(row["id"], row["email"], row["display_name"], token_digest(token))


UserDep = Annotated[CurrentUser, Depends(current_user)]
