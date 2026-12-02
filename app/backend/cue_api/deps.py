"""Request dependencies: database connection, media store and the signed-in user."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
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
    username: str | None
    bio: str | None
    email_verified_at: datetime | None
    phone: str | None
    preferences: dict
    avatar_key: str | None
    deletion_requested_at: datetime | None
    has_password: bool
    session_id: UUID
    authenticated_at: datetime
    session_digest: bytes

    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None

    @property
    def has_avatar(self) -> bool:
        return self.avatar_key is not None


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
    row.pop("stale")
    return CurrentUser(**row, session_digest=token_digest(token))


UserDep = Annotated[CurrentUser, Depends(current_user)]


def recent_user(user: UserDep, settings: SettingsDep) -> CurrentUser:
    """Sensitive changes need a password or code entered in the last few minutes."""
    if datetime.now(UTC) - user.authenticated_at > timedelta(minutes=settings.reauth_minutes):
        raise ApiError(403, "reauth_required", "Confirm that it is you to continue.")
    return user


def verified_user(user: Annotated[CurrentUser, Depends(recent_user)]) -> CurrentUser:
    """Nothing that grants lasting access may be added before the address is proven."""
    if not user.email_verified:
        raise ApiError(403, "email_unverified", "Verify your e-mail address first.")
    return user


RecentUserDep = Annotated[CurrentUser, Depends(recent_user)]
VerifiedUserDep = Annotated[CurrentUser, Depends(verified_user)]


def client_ip(request: Request) -> str:
    settings: Settings = request.app.state.settings
    if settings.trust_proxy:
        # The last entry was written by our own proxy; earlier ones can be forged.
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
        if forwarded:
            return forwarded[:64]
    return request.client.host if request.client else "unknown"


def user_agent(request: Request) -> str:
    return request.headers.get("user-agent", "")[:300]
