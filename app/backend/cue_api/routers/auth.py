"""Accounts and sessions (FR-01, NFR-01)."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Request, Response
from psycopg import errors as pg_errors

from .. import queries
from ..config import Settings
from ..deps import ConnDep, SettingsDep, UserDep
from ..errors import ApiError
from ..mailer import send_mail
from ..schemas import (
    ChangePassword,
    Credentials,
    ForgotPassword,
    ProfileUpdate,
    Registration,
    ResetPassword,
    UserOut,
)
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


def _check_password(password: str, settings: Settings) -> None:
    low, high = settings.password_min_length, settings.password_max_length
    if not low <= len(password) <= high:
        raise ApiError(
            422, "invalid_password", f"The password must be {low} to {high} characters long."
        )


@router.post("/register", status_code=201, response_model=UserOut)
def register(body: Registration, response: Response, conn: ConnDep, settings: SettingsDep):
    email = normalize_email(body.email)
    if email is None:
        raise ApiError(422, "invalid_email", "Enter a valid e-mail address.")
    _check_password(body.password, settings)

    token, digest = new_session_token()
    try:
        with conn.transaction():
            user = conn.execute(
                queries.INSERT_USER, (email, hash_password(body.password), body.display_name)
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


@router.patch("/me", response_model=UserOut)
def update_profile(body: ProfileUpdate, user: UserDep, conn: ConnDep):
    return conn.execute(queries.SET_DISPLAY_NAME, (body.display_name, user.id)).fetchone()


@router.post("/password/change", status_code=204)
def change_password(
    body: ChangePassword, user: UserDep, conn: ConnDep, settings: SettingsDep
) -> None:
    """Needs the current password; signs every other session out."""
    stored = conn.execute(queries.PASSWORD_HASH, (user.id,)).fetchone()["password_hash"]
    if not verify_password(body.current_password, stored):
        raise ApiError(422, "wrong_password", "The current password is incorrect.")
    _check_password(body.new_password, settings)
    with conn.transaction():
        conn.execute(queries.SET_PASSWORD, (hash_password(body.new_password), user.id))
        conn.execute(queries.DELETE_UNUSED_RESETS, (user.id,))
        conn.execute(queries.DELETE_USER_SESSIONS, (user.id, user.session_digest))


@router.post("/password/forgot", status_code=202)
def forgot_password(
    body: ForgotPassword, tasks: BackgroundTasks, conn: ConnDep, settings: SettingsDep
) -> dict[str, str]:
    """Send a reset link. The answer is the same whether or not the account exists."""
    email = normalize_email(body.email)
    if email is None:
        raise ApiError(422, "invalid_email", "Enter a valid e-mail address.")
    user = conn.execute(queries.USER_BY_EMAIL, (email,)).fetchone()
    if user:
        cooldown = settings.reset_cooldown_seconds
        if not conn.execute(queries.RECENT_RESET, (user["id"], cooldown)).fetchone():
            token, digest = new_session_token()
            with conn.transaction():
                conn.execute(queries.DELETE_UNUSED_RESETS, (user["id"],))
                conn.execute(queries.INSERT_RESET, (user["id"], digest, settings.reset_ttl_minutes))
            # The token travels in the fragment, so it never reaches a server log.
            link = f"{settings.web_base_url}/reset-password#token={token}"
            tasks.add_task(
                send_mail,
                settings,
                email,
                "Reset your Cue password",
                f"Open this link within {settings.reset_ttl_minutes} minutes to choose a new"
                f" password:\n\n{link}\n\nIf you did not ask for this, ignore this message.\n",
            )
    return {"status": "accepted"}


@router.post("/password/reset", status_code=204)
def reset_password(body: ResetPassword, conn: ConnDep, settings: SettingsDep) -> None:
    """Set a new password with a one-time token; signs every session out."""
    _check_password(body.password, settings)
    with conn.transaction():
        row = conn.execute(queries.USE_RESET, (token_digest(body.token),)).fetchone()
        if row is None:
            raise ApiError(422, "invalid_token", "This reset link is invalid or has expired.")
        conn.execute(queries.SET_PASSWORD, (hash_password(body.password), row["user_id"]))
        conn.execute(queries.DELETE_USER_SESSIONS, (row["user_id"], None))
