"""Accounts, sign-in and the second step (FR-01, FR-13, FR-16 to FR-18, NFR-01)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Request, Response
from psycopg import Connection
from psycopg import errors as pg_errors

from .. import queries
from ..config import Settings
from ..deps import ConnDep, RecentUserDep, SettingsDep, UserDep
from ..errors import ApiError
from ..limits import limit, limit_login
from ..mailer import deliver, send_mail
from ..schemas import (
    ChangePassword,
    Credentials,
    EmailBody,
    ForgotPassword,
    LoginOut,
    MfaBody,
    MfaSend,
    ProfileUpdate,
    Reauth,
    Registration,
    ResetPassword,
    TokenBody,
    UserOut,
)
from ..security import (
    hash_password,
    new_session_token,
    normalize_email,
    token_digest,
    verify_password,
)
from ..signin import (
    CHALLENGE_COOKIE,
    first_factor_passed,
    methods,
    open_session,
    record,
    send_code,
    use_code,
    use_recovery,
    use_totp,
)

router = APIRouter(prefix="/auth", tags=["auth"])

USER = """
SELECT id, email, display_name, username, bio, email_verified_at IS NOT NULL AS email_verified,
       phone, preferences, avatar_key IS NOT NULL AS has_avatar,
       password_hash IS NOT NULL AS has_password, deletion_requested_at
FROM   app_user WHERE id = %s
"""


def user_out(conn: Connection, user_id: UUID) -> dict:
    return conn.execute(USER, (user_id,)).fetchone()


def check_password(password: str, settings: Settings) -> None:
    low, high = settings.password_min_length, settings.password_max_length
    if not low <= len(password) <= high:
        raise ApiError(
            422, "invalid_password", f"The password must be {low} to {high} characters long."
        )


def valid_email(raw: str) -> str:
    email = normalize_email(raw)
    if email is None:
        raise ApiError(422, "invalid_email", "Enter a valid e-mail address.")
    return email


def send_email_link(
    conn: Connection, tasks: BackgroundTasks, settings: Settings, user_id: UUID, email: str,
    purpose: str,
) -> None:  # fmt: skip
    token, digest = new_session_token()
    with conn.transaction():
        conn.execute(
            "DELETE FROM email_token WHERE user_id = %s AND purpose = %s", (user_id, purpose)
        )
        conn.execute(
            "INSERT INTO email_token (token_hash, user_id, purpose, email, expires_at)"
            " VALUES (%s, %s, %s, %s, clock_timestamp() + make_interval(hours => %s))",
            (digest, user_id, purpose, email, settings.email_token_hours),
        )
    link = f"{settings.web_base_url}/verify-email#token={token}"
    body = f"Open this link within {settings.email_token_hours} hours to confirm that this is"
    body += f" your e-mail address:\n\n{link}\n\nIf you did not ask for this, ignore it.\n"
    tasks.add_task(deliver, send_mail, settings, email, "Confirm your e-mail for Cue", body)


@router.post("/register", status_code=201, response_model=UserOut)
def register(
    body: Registration, request: Request, response: Response, tasks: BackgroundTasks,
    conn: ConnDep, settings: SettingsDep,
):  # fmt: skip
    email = valid_email(body.email)
    check_password(body.password, settings)
    limit(conn, "register", request.client.host if request.client else "", 60, 3600)
    try:
        user = conn.execute(
            queries.INSERT_USER, (email, hash_password(body.password), body.display_name)
        ).fetchone()
    except pg_errors.UniqueViolation as exc:
        raise ApiError(409, "email_taken", "An account with this e-mail already exists.") from exc
    open_session(conn, request, response, tasks, user["id"], email, "password", True)
    send_email_link(conn, tasks, settings, user["id"], email, "verify")
    return user_out(conn, user["id"])


@router.post("/login", response_model=LoginOut)
def login(
    body: Credentials, request: Request, response: Response, tasks: BackgroundTasks, conn: ConnDep
):
    """Opens a session, or asks for the second step (``mfa`` lists the ways)."""
    email = normalize_email(body.email)
    limit_login(conn, request, email or "")
    user = conn.execute(queries.USER_BY_EMAIL, (email,)).fetchone() if email else None
    # Always run one Argon2 verification so unknown and known e-mails cost the same.
    if not verify_password(body.password, user["password_hash"] if user else None):
        raise ApiError(401, "invalid_credentials", "The e-mail or password is incorrect.")
    factors = first_factor_passed(conn, request, response, tasks, user["id"], email, "password")
    return {"mfa": factors} if factors else {"user": user_out(conn, user["id"])}


def _challenge(conn: Connection, request: Request) -> dict:
    token = request.cookies.get(CHALLENGE_COOKIE, "")
    row = conn.execute(
        "SELECT c.token_hash, c.user_id, c.method, u.email, u.phone FROM login_challenge c"
        " JOIN app_user u ON u.id = c.user_id"
        " WHERE c.token_hash = %s AND c.expires_at > clock_timestamp() AND c.attempts < %s",
        (token_digest(token), request.app.state.settings.code_attempts),
    ).fetchone()
    if row is None:
        raise ApiError(401, "challenge_expired", "The sign-in took too long. Start again.")
    return row


@router.get("/2fa", response_model=LoginOut)
def second_step_options(request: Request, conn: ConnDep):
    """The waiting sign-in, for example after returning from Google."""
    return {"mfa": methods(conn, _challenge(conn, request)["user_id"]) + ["recovery"]}


@router.post("/2fa/send", status_code=202)
def send_second_step(
    body: MfaSend, request: Request, tasks: BackgroundTasks, conn: ConnDep
) -> dict[str, str]:
    c = _challenge(conn, request)
    if body.method not in methods(conn, c["user_id"]):
        raise ApiError(422, "invalid_method", "This method is not set up.")
    by_sms = body.method == "sms"
    target = c["phone"] if by_sms else c["email"]
    limit(conn, "code-send", c["user_id"], 10, 3600)
    send_code(conn, request, tasks, c["user_id"], f"mfa_{body.method}", target, by_sms)
    return {"status": "sent"}


@router.post("/2fa", response_model=LoginOut)
def second_step(
    body: MfaBody, request: Request, response: Response, tasks: BackgroundTasks, conn: ConnDep
):
    c = _challenge(conn, request)
    user_id = c["user_id"]
    limit(conn, "second-step", user_id, 20, 900)
    used = conn.execute(
        "UPDATE login_challenge SET attempts = attempts + 1"
        " WHERE token_hash = %s AND attempts < %s",
        (c["token_hash"], request.app.state.settings.code_attempts),
    )
    if used.rowcount != 1:
        raise ApiError(401, "challenge_expired", "Too many attempts. Start again.")
    active = methods(conn, user_id)
    if body.method == "recovery":
        ok = bool(active) and use_recovery(conn, request, user_id, body.code)
    elif body.method not in active:
        ok = False
    elif body.method == "totp":
        ok = use_totp(conn, request, user_id, body.code)
    else:
        ok = use_code(conn, request, user_id, f"mfa_{body.method}", body.code) is not None
    if not ok:
        raise ApiError(422, "wrong_code", "The code is incorrect or has expired.")
    conn.execute("DELETE FROM login_challenge WHERE user_id = %s", (user_id,))
    if body.method == "recovery":
        record(conn, request, tasks, user_id, c["email"], "recovery_used")
    open_session(conn, request, response, tasks, user_id, c["email"], c["method"])
    return {"user": user_out(conn, user_id)}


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
    """Only the fields that were sent change."""
    sent = body.model_dump(include=body.model_fields_set)
    columns = [c for c in ("display_name", "username", "bio") if c in sent]
    sets, values = [f"{c} = %s" for c in columns], [sent[c] or None for c in columns]
    if body.preferences is not None:
        sets.append("preferences = preferences || %s::jsonb")
        values.append(body.preferences.model_dump_json(exclude_unset=True))
    if sets:
        try:
            conn.execute(f"UPDATE app_user SET {', '.join(sets)} WHERE id = %s", (*values, user.id))
        except pg_errors.UniqueViolation as exc:
            raise ApiError(409, "username_taken", "This username is taken.") from exc
    return user_out(conn, user.id)


@router.post("/reauth", status_code=204)
def reauthenticate(body: Reauth, request: Request, user: UserDep, conn: ConnDep) -> None:
    """Confirm with the password, or a code: from the authenticator, or sent by e-mail."""
    limit(conn, "reauth", user.id, 10, 900)
    ok = False
    if body.password is not None and user.has_password:
        stored = conn.execute(queries.PASSWORD_HASH, (user.id,)).fetchone()["password_hash"]
        ok = verify_password(body.password, stored)
    elif body.code:
        ok = use_totp(conn, request, user.id, body.code)
        if not ok and not user.has_password:
            ok = use_code(conn, request, user.id, "reauth", body.code) is not None
    if not ok:
        raise ApiError(422, "wrong_code", "That is not correct.")
    conn.execute(
        "UPDATE auth_session SET authenticated_at = clock_timestamp() WHERE id = %s",
        (user.session_id,),
    )


@router.post("/reauth/send", status_code=202)
def send_reauth_code(
    request: Request, tasks: BackgroundTasks, user: UserDep, conn: ConnDep
) -> dict[str, str]:
    if user.has_password:
        raise ApiError(422, "invalid_method", "Use your password.")
    limit(conn, "code-send", user.id, 10, 3600)
    send_code(conn, request, tasks, user.id, "reauth", user.email, False)
    return {"status": "sent"}


@router.post("/email/resend", status_code=202)
def resend_verification(
    tasks: BackgroundTasks, user: UserDep, conn: ConnDep, settings: SettingsDep
) -> dict[str, str]:
    if not user.email_verified:
        limit(conn, "verify-mail", user.id, 5, 3600)
        send_email_link(conn, tasks, settings, user.id, user.email, "verify")
    return {"status": "accepted"}


@router.post("/email/change", status_code=202)
def change_email(
    body: EmailBody, tasks: BackgroundTasks, user: RecentUserDep, conn: ConnDep,
    settings: SettingsDep,
) -> dict[str, str]:  # fmt: skip
    """Nothing changes until the link sent to the new address is opened."""
    email = valid_email(body.email)
    limit(conn, "verify-mail", user.id, 5, 3600)
    # The same answer whether or not the address is taken; a taken one just gets no mail.
    if not conn.execute(queries.USER_BY_EMAIL, (email,)).fetchone():
        send_email_link(conn, tasks, settings, user.id, email, "change")
    return {"status": "accepted"}


@router.post("/email/verify", status_code=204)
def verify_email(body: TokenBody, request: Request, tasks: BackgroundTasks, conn: ConnDep) -> None:
    try:
        with conn.transaction():
            row = conn.execute(
                "DELETE FROM email_token WHERE token_hash = %s AND expires_at > clock_timestamp()"
                " RETURNING user_id, purpose, email",
                (token_digest(body.token),),
            ).fetchone()
            if row is None:
                raise ApiError(422, "invalid_token", "This link is invalid or has expired.")
            old = conn.execute(
                "SELECT email FROM app_user WHERE id = %s", (row["user_id"],)
            ).fetchone()["email"]
            if row["purpose"] == "verify" and row["email"] != old:
                raise ApiError(422, "invalid_token", "This link is invalid or has expired.")
            conn.execute(
                "UPDATE app_user SET email = %s, email_verified_at = clock_timestamp()"
                " WHERE id = %s",
                (row["email"], row["user_id"]),
            )
            if row["purpose"] == "change":
                # Links already mailed to the old address must stop working.
                conn.execute(queries.DELETE_UNUSED_RESETS, (row["user_id"],))
                conn.execute("DELETE FROM email_token WHERE user_id = %s", (row["user_id"],))
                conn.execute("DELETE FROM one_time_code WHERE user_id = %s", (row["user_id"],))
                record(conn, request, tasks, row["user_id"], old, "email_changed", row["email"])
    except pg_errors.UniqueViolation as exc:
        raise ApiError(409, "email_taken", "This address already has an account.") from exc


@router.post("/password/change", status_code=204)
def change_password(
    body: ChangePassword, request: Request, tasks: BackgroundTasks, user: UserDep, conn: ConnDep,
    settings: SettingsDep,
) -> None:  # fmt: skip
    """Needs the current password; signs every other session out."""
    limit(conn, "reauth", user.id, 10, 900)
    stored = conn.execute(queries.PASSWORD_HASH, (user.id,)).fetchone()["password_hash"]
    if not verify_password(body.current_password, stored):
        raise ApiError(422, "wrong_password", "The current password is incorrect.")
    set_password(body.new_password, request, tasks, user, conn, settings)


def set_password(new, request, tasks, user, conn, settings) -> None:
    check_password(new, settings)
    with conn.transaction():
        conn.execute(queries.SET_PASSWORD, (hash_password(new), user.id))
        conn.execute(queries.DELETE_UNUSED_RESETS, (user.id,))
        conn.execute(queries.DELETE_USER_SESSIONS, (user.id, user.session_digest))
        record(conn, request, tasks, user.id, user.email, "password_changed")


@router.post("/password/forgot", status_code=202)
def forgot_password(
    body: ForgotPassword, request: Request, tasks: BackgroundTasks, conn: ConnDep,
    settings: SettingsDep,
) -> dict[str, str]:  # fmt: skip
    """Send a reset link. The answer is the same whether or not the account exists."""
    email = valid_email(body.email)
    limit(conn, "forgot", request.client.host if request.client else "", 60, 3600)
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
            text = f"Open this link within {settings.reset_ttl_minutes} minutes to choose a new"
            text += f" password:\n\n{link}\n\nIf you did not ask for this, ignore this message.\n"
            tasks.add_task(deliver, send_mail, settings, email, "Reset your Cue password", text)
    return {"status": "accepted"}


@router.post("/password/reset", status_code=204)
def reset_password(
    body: ResetPassword, request: Request, tasks: BackgroundTasks, conn: ConnDep,
    settings: SettingsDep,
) -> None:  # fmt: skip
    """Set a new password with a one-time token; signs every session out.

    The link proves the address, so it also verifies it. The second step stays on.
    """
    check_password(body.password, settings)
    with conn.transaction():
        row = conn.execute(queries.USE_RESET, (token_digest(body.token),)).fetchone()
        if row is None:
            raise ApiError(422, "invalid_token", "This reset link is invalid or has expired.")
        user_id = row["user_id"]
        conn.execute(queries.SET_PASSWORD, (hash_password(body.password), user_id))
        conn.execute(queries.DELETE_USER_SESSIONS, (user_id, None))
        conn.execute("DELETE FROM login_challenge WHERE user_id = %s", (user_id,))
        email = conn.execute(
            "UPDATE app_user SET email_verified_at = coalesce(email_verified_at,"
            " clock_timestamp()) WHERE id = %s RETURNING email",
            (user_id,),
        ).fetchone()["email"]
        record(conn, request, tasks, user_id, email, "password_reset")
