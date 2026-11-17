"""Accounts and sessions (FR-01, NFR-01)."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from psycopg import errors as pg_errors

from .. import queries
from ..config import Settings
from ..deps import ConnDep, SettingsDep, UserDep
from ..errors import ApiError
from ..schemas import Credentials, UserOut
from ..security import (
    hash_password,
    new_session_token,
    normalize_email,
    token_digest,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        settings.cookie_name,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,  # type: ignore[arg-type]
        path="/",
    )


@router.post("/register", status_code=201, response_model=UserOut)
def register(body: Credentials, response: Response, conn: ConnDep, settings: SettingsDep):
    email = normalize_email(body.email)
    if email is None:
        raise ApiError(422, "invalid_email", "Enter a valid e-mail address.")
    low, high = settings.password_min_length, settings.password_max_length
    if not low <= len(body.password) <= high:
        raise ApiError(
            422, "invalid_password", f"The password must be {low} to {high} characters long."
        )

    token, digest = new_session_token()
    try:
        with conn.transaction():
            user = conn.execute(
                queries.INSERT_USER, (email, hash_password(body.password))
            ).fetchone()
            conn.execute(queries.INSERT_SESSION, (user["id"], digest, settings.session_ttl_hours))
    except pg_errors.UniqueViolation as exc:
        raise ApiError(409, "email_taken", "An account with this e-mail already exists.") from exc
    _set_cookie(response, token, settings)
    return user


@router.post("/login", response_model=UserOut)
def login(body: Credentials, response: Response, conn: ConnDep, settings: SettingsDep):
    email = normalize_email(body.email)
    user = conn.execute(queries.USER_BY_EMAIL, (email,)).fetchone() if email else None
    # Always run one Argon2 verification so unknown and known e-mails cost the same.
    if not verify_password(body.password, user["password_hash"] if user else None):
        raise ApiError(401, "invalid_credentials", "The e-mail or password is incorrect.")

    token, digest = new_session_token()  # a fresh token on every login, never reused
    conn.execute(queries.INSERT_SESSION, (user["id"], digest, settings.session_ttl_hours))
    _set_cookie(response, token, settings)
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, conn: ConnDep, settings: SettingsDep) -> None:
    token = request.cookies.get(settings.cookie_name)
    if token:
        conn.execute(queries.DELETE_SESSION, (token_digest(token),))
    response.delete_cookie(settings.cookie_name, path="/")


@router.get("/me", response_model=UserOut)
def me(user: UserDep):
    return user
