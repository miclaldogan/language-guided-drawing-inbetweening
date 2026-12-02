"""What every sign-in method shares: second factor, session, history and alerts."""

from __future__ import annotations

from uuid import UUID

from fastapi import BackgroundTasks, Request, Response
from psycopg import Connection

from . import queries
from .config import Settings
from .deps import client_ip, user_agent
from .errors import ApiError
from .mailer import deliver, send_mail
from .security import new_session_token
from .sms import send_sms
from .vault import Vault, new_code, totp_step

CHALLENGE_COOKIE = "cue_challenge"

# Events worth a message to the account's address.
_ALERTS = {
    "new_device": "Your Cue account was used on a new device",
    "password_changed": "Your Cue password was changed",
    "password_reset": "Your Cue password was reset",
    "email_changed": "Your Cue e-mail address was changed",
    "mfa_on": "Two-step verification was switched on",
    "mfa_off": "Two-step verification was switched off",
    "recovery_used": "A recovery code was used",
    "recovery_renewed": "New recovery codes were made",
    "identity_linked": "A sign-in method was added to your Cue account",
    "identity_unlinked": "A sign-in method was removed from your Cue account",
    "deletion_requested": "Your Cue account will be deleted",
}


def record(
    conn: Connection, request: Request, tasks: BackgroundTasks, user_id: UUID, email: str,
    kind: str, detail: str | None = None,
) -> None:  # fmt: skip
    ip, agent = client_ip(request), user_agent(request)
    conn.execute(
        "INSERT INTO security_event (user_id, kind, detail, ip, user_agent)"
        " VALUES (%s, %s, %s, %s, %s)",
        (user_id, kind, detail, ip, agent),
    )
    if kind in _ALERTS:
        settings: Settings = request.app.state.settings
        body = f"{_ALERTS[kind]}{f' ({detail})' if detail else ''}.\n\nFrom: {ip}\n\n"
        body += "If this was not you, reset your password and check your sessions:\n\n"
        body += f"{settings.web_base_url}/forgot-password\n"
        tasks.add_task(deliver, send_mail, settings, email, _ALERTS[kind], body)


def methods(conn: Connection, user_id: UUID) -> list[str]:
    rows = conn.execute(
        "SELECT kind FROM mfa_method WHERE user_id = %s AND confirmed_at IS NOT NULL"
        " ORDER BY array_position(ARRAY['totp','email','sms'], kind)",
        (user_id,),
    ).fetchall()
    return [r["kind"] for r in rows]


def set_cookie(response: Response, name: str, value: str, age: int, settings: Settings) -> None:
    response.set_cookie(
        name, value, max_age=age, httponly=True, secure=settings.cookie_secure,
        samesite=settings.cookie_samesite, path="/",  # type: ignore[arg-type]
    )  # fmt: skip


def open_session(
    conn: Connection, request: Request, response: Response, tasks: BackgroundTasks,
    user_id: UUID, email: str, method: str, fresh_account: bool = False,
) -> None:  # fmt: skip
    settings: Settings = request.app.state.settings
    token, digest = new_session_token()
    ip, agent = client_ip(request), user_agent(request)
    known = conn.execute(
        "SELECT EXISTS (SELECT 1 FROM security_event WHERE user_id = %s AND user_agent = %s"
        " AND kind IN ('sign_in', 'new_device', 'sign_up')) AS ok",
        (user_id, agent),
    ).fetchone()["ok"]
    with conn.transaction():
        conn.execute(
            queries.INSERT_SESSION, (user_id, digest, agent, ip, settings.session_ttl_hours)
        )
        kind = "sign_up" if fresh_account else "sign_in" if known else "new_device"
        record(conn, request, tasks, user_id, email, kind, method)
    set_cookie(response, settings.cookie_name, token, settings.session_ttl_hours * 3600, settings)
    response.delete_cookie(CHALLENGE_COOKIE, path="/")


def first_factor_passed(
    conn: Connection, request: Request, response: Response, tasks: BackgroundTasks,
    user_id: UUID, email: str, method: str,
) -> list[str]:  # fmt: skip
    """Open a session, or a challenge when the account has a second factor."""
    factors = methods(conn, user_id)
    if not factors:
        open_session(conn, request, response, tasks, user_id, email, method)
        return []
    settings: Settings = request.app.state.settings
    token, digest = new_session_token()
    conn.execute(
        "INSERT INTO login_challenge (token_hash, user_id, method, expires_at)"
        " VALUES (%s, %s, %s, clock_timestamp() + make_interval(mins => %s))",
        (digest, user_id, method, settings.code_ttl_minutes),
    )
    set_cookie(response, CHALLENGE_COOKIE, token, settings.code_ttl_minutes * 60, settings)
    return factors + ["recovery"]


def send_code(
    conn: Connection, request: Request, tasks: BackgroundTasks, user_id: UUID, purpose: str,
    target: str, by_sms: bool,
) -> None:  # fmt: skip
    """A fresh code replaces the previous one; not more often than the cooldown."""
    settings: Settings = request.app.state.settings
    vault: Vault = request.app.state.vault
    code = new_code()
    row = conn.execute(
        "INSERT INTO one_time_code AS o (user_id, purpose, target, code_hash, created_at,"
        " expires_at) VALUES (%(u)s, %(p)s, %(t)s, %(h)s, clock_timestamp(),"
        " clock_timestamp() + make_interval(mins => %(ttl)s))"
        " ON CONFLICT (user_id, purpose) DO UPDATE SET target = EXCLUDED.target,"
        " code_hash = EXCLUDED.code_hash, attempts = 0, created_at = EXCLUDED.created_at,"
        " expires_at = EXCLUDED.expires_at"
        " WHERE o.created_at < clock_timestamp() - make_interval(secs => %(cool)s)"
        " RETURNING 1 AS ok",
        {"u": user_id, "p": purpose, "t": target, "ttl": settings.code_ttl_minutes,
         "h": vault.code_hash(purpose, user_id, code), "cool": settings.code_cooldown_seconds},
    ).fetchone()  # fmt: skip
    if row is None:
        raise ApiError(429, "too_many_attempts", "A code was just sent. Wait a moment.")
    minutes = settings.code_ttl_minutes
    if by_sms:
        text = f"{code} is your Cue code. It works for {minutes} minutes."
        tasks.add_task(deliver, send_sms, settings, target, text)
    else:
        body = f"Your Cue code is\n\n{code}\n\nIt works for {minutes} minutes. Never share it.\n"
        tasks.add_task(deliver, send_mail, settings, target, "Your Cue code", body)


def use_code(conn: Connection, request: Request, user_id: UUID, purpose: str, code: str):
    """The target the code was sent to, or ``None``. A code works once; attempts are counted."""
    settings: Settings = request.app.state.settings
    vault: Vault = request.app.state.vault
    digest = vault.code_hash(purpose, user_id, code.strip())
    row = conn.execute(
        "DELETE FROM one_time_code WHERE user_id = %s AND purpose = %s AND code_hash = %s"
        " AND attempts < %s AND expires_at > clock_timestamp() RETURNING target",
        (user_id, purpose, digest, settings.code_attempts),
    ).fetchone()
    if row:
        return row["target"]
    conn.execute(
        "UPDATE one_time_code SET attempts = least(attempts + 1, 100)"
        " WHERE user_id = %s AND purpose = %s",
        (user_id, purpose),
    )
    return None


def use_totp(conn: Connection, request: Request, user_id: UUID, code: str, confirmed=True) -> bool:
    vault: Vault = request.app.state.vault
    row = conn.execute(
        "SELECT secret, last_step FROM mfa_method WHERE user_id = %s AND kind = 'totp'"
        " AND (confirmed_at IS NOT NULL) = %s",
        (user_id, confirmed),
    ).fetchone()
    if row is None:
        return False
    step = totp_step(vault.open(row["secret"]), code.replace(" ", ""), row["last_step"])
    if step is None:
        return False
    # Conditional, so two simultaneous requests cannot both use the same code.
    used = conn.execute(
        "UPDATE mfa_method SET last_step = %s, confirmed_at = coalesce(confirmed_at,"
        " clock_timestamp()) WHERE user_id = %s AND kind = 'totp' AND last_step < %s",
        (step, user_id, step),
    )
    return used.rowcount == 1


def use_recovery(conn: Connection, request: Request, user_id: UUID, code: str) -> bool:
    vault: Vault = request.app.state.vault
    digest = vault.code_hash("recovery", user_id, code.strip().lower())
    used = conn.execute(
        "UPDATE recovery_code SET used_at = clock_timestamp()"
        " WHERE code_hash = %s AND user_id = %s AND used_at IS NULL",
        (digest, user_id),
    )
    return used.rowcount == 1
