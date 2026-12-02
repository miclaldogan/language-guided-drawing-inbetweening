"""Security settings (FR-15, FR-17 to FR-21)."""

from __future__ import annotations

import base64
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.parse import quote
from uuid import UUID

import segno
from fastapi import APIRouter, BackgroundTasks, Request

from ..deps import ConnDep, RecentUserDep, SettingsDep, UserDep, VerifiedUserDep
from ..errors import ApiError, not_found
from ..limits import limit
from ..schemas import (
    CodeBody,
    NewPassword,
    PhoneBody,
    RecoveryCodes,
    SecurityEventOut,
    SecurityOut,
    SessionOut,
    TotpSetup,
)
from ..signin import methods, record, send_code, use_code, use_totp
from ..vault import new_recovery_code
from .auth import set_password

router = APIRouter(prefix="/security", tags=["security"])


@router.get("", response_model=SecurityOut)
def overview(user: UserDep, conn: ConnDep, settings: SettingsDep):
    identities = conn.execute(
        "SELECT provider, email, created_at FROM identity WHERE user_id = %s ORDER BY provider",
        (user.id,),
    ).fetchall()
    left = conn.execute(
        "SELECT count(*) AS n FROM recovery_code WHERE user_id = %s AND used_at IS NULL",
        (user.id,),
    ).fetchone()["n"]
    age = datetime.now(UTC) - user.authenticated_at
    return {
        "has_password": user.has_password,
        "identities": identities,
        "mfa": methods(conn, user.id),
        "recovery_codes_left": left,
        "phone": user.phone,
        "recent": age < timedelta(minutes=settings.reauth_minutes),
    }


@router.post("/password", status_code=204)
def add_password(
    body: NewPassword, request: Request, tasks: BackgroundTasks, user: VerifiedUserDep,
    conn: ConnDep, settings: SettingsDep,
) -> None:  # fmt: skip
    """For an account that so far signs in with a provider only."""
    if user.has_password:
        raise ApiError(409, "has_password", "Change your password instead.")
    set_password(body.new_password, request, tasks, user, conn, settings)


@router.get("/sessions", response_model=list[SessionOut])
def sessions(user: UserDep, conn: ConnDep):
    return conn.execute(
        "SELECT id, user_agent, ip, created_at, last_seen_at, id = %s AS current"
        " FROM auth_session WHERE user_id = %s AND expires_at > clock_timestamp()"
        " ORDER BY id = %s DESC, last_seen_at DESC",
        (user.session_id, user.id, user.session_id),
    ).fetchall()


@router.delete("/sessions/{session_id}", status_code=204)
def end_session(session_id: UUID, user: UserDep, conn: ConnDep) -> None:
    done = conn.execute(
        "DELETE FROM auth_session WHERE id = %s AND user_id = %s", (session_id, user.id)
    )
    if done.rowcount != 1:
        raise not_found("Session")


@router.delete("/sessions", status_code=204)
def end_other_sessions(user: UserDep, conn: ConnDep) -> None:
    conn.execute(
        "DELETE FROM auth_session WHERE user_id = %s AND id <> %s", (user.id, user.session_id)
    )


@router.get("/events", response_model=list[SecurityEventOut])
def events(user: UserDep, conn: ConnDep):
    return conn.execute(
        "SELECT kind, detail, ip, user_agent, created_at FROM security_event"
        " WHERE user_id = %s ORDER BY created_at DESC LIMIT 100",
        (user.id,),
    ).fetchall()


@router.post("/totp", response_model=TotpSetup)
def begin_totp(request: Request, user: VerifiedUserDep, conn: ConnDep):
    """A new secret; it does nothing until a code from it is confirmed."""
    secret = secrets.token_bytes(20)
    row = conn.execute(
        "INSERT INTO mfa_method AS m (user_id, kind, secret) VALUES (%s, 'totp', %s)"
        " ON CONFLICT (user_id, kind) DO UPDATE SET secret = EXCLUDED.secret, last_step = 0"
        " WHERE m.confirmed_at IS NULL RETURNING 1 AS ok",
        (user.id, request.app.state.vault.seal(secret)),
    ).fetchone()
    if row is None:
        raise ApiError(409, "already_on", "The authenticator app is already set up.")
    text = base64.b32encode(secret).decode()
    uri = f"otpauth://totp/Cue:{quote(user.email)}?secret={text}&issuer=Cue"
    svg = segno.make(uri, error="m").svg_inline(scale=5, border=2)
    return {"secret": text, "uri": uri, "qr_svg": svg}


def _turned_on(conn, request, tasks, user, kind) -> list[str]:
    """Record it; the first method also yields recovery codes."""
    record(conn, request, tasks, user.id, user.email, "mfa_on", kind)
    have = conn.execute(
        "SELECT 1 FROM recovery_code WHERE user_id = %s AND used_at IS NULL", (user.id,)
    ).fetchone()
    return [] if have else _new_codes(conn, request, user.id)


def _new_codes(conn, request, user_id) -> list[str]:
    codes = [new_recovery_code() for _ in range(10)]
    vault = request.app.state.vault
    with conn.transaction():
        conn.execute("DELETE FROM recovery_code WHERE user_id = %s", (user_id,))
        for code in codes:
            conn.execute(
                "INSERT INTO recovery_code (code_hash, user_id) VALUES (%s, %s)",
                (vault.code_hash("recovery", user_id, code), user_id),
            )
    return codes


@router.post("/totp/confirm", response_model=RecoveryCodes)
def confirm_totp(
    body: CodeBody, request: Request, tasks: BackgroundTasks, user: VerifiedUserDep, conn: ConnDep
):
    limit(conn, "confirm", user.id, 20, 900)
    if not use_totp(conn, request, user.id, body.code, confirmed=False):
        raise ApiError(422, "wrong_code", "The code is incorrect. Check the time on your phone.")
    return {"codes": _turned_on(conn, request, tasks, user, "totp")}


@router.post("/mfa/email", response_model=RecoveryCodes)
def enable_email(request: Request, tasks: BackgroundTasks, user: VerifiedUserDep, conn: ConnDep):
    row = conn.execute(
        "INSERT INTO mfa_method (user_id, kind, confirmed_at)"
        " VALUES (%s, 'email', clock_timestamp()) ON CONFLICT DO NOTHING RETURNING 1 AS ok",
        (user.id,),
    ).fetchone()
    return {"codes": _turned_on(conn, request, tasks, user, "email") if row else []}


@router.post("/phone", status_code=202)
def send_phone_code(
    body: PhoneBody, request: Request, tasks: BackgroundTasks, user: VerifiedUserDep, conn: ConnDep
) -> dict[str, str]:
    limit(conn, "code-send", user.id, 10, 3600)
    limit(conn, "sms-number", body.phone, 5, 3600)  # nobody's phone can be flooded
    send_code(conn, request, tasks, user.id, "phone", body.phone, True)
    return {"status": "sent"}


@router.post("/phone/confirm", response_model=RecoveryCodes)
def confirm_phone(
    body: CodeBody, request: Request, tasks: BackgroundTasks, user: VerifiedUserDep, conn: ConnDep
):
    """Proves the number and uses it for sign-in codes."""
    limit(conn, "confirm", user.id, 20, 900)
    phone = use_code(conn, request, user.id, "phone", body.code)
    if phone is None:
        raise ApiError(422, "wrong_code", "The code is incorrect or has expired.")
    with conn.transaction():
        conn.execute("UPDATE app_user SET phone = %s WHERE id = %s", (phone, user.id))
        conn.execute(
            "INSERT INTO mfa_method (user_id, kind, confirmed_at)"
            " VALUES (%s, 'sms', clock_timestamp()) ON CONFLICT DO NOTHING",
            (user.id,),
        )
    return {"codes": _turned_on(conn, request, tasks, user, "sms")}


@router.delete("/mfa/{kind}", status_code=204)
def disable(
    kind: Literal["totp", "email", "sms"], request: Request, tasks: BackgroundTasks,
    user: RecentUserDep, conn: ConnDep,
) -> None:  # fmt: skip
    with conn.transaction():
        done = conn.execute(
            "DELETE FROM mfa_method WHERE user_id = %s AND kind = %s", (user.id, kind)
        )
        if done.rowcount != 1:
            raise not_found("Method")
        if kind == "sms":
            conn.execute("UPDATE app_user SET phone = NULL WHERE id = %s", (user.id,))
        if not methods(conn, user.id):
            conn.execute("DELETE FROM recovery_code WHERE user_id = %s", (user.id,))
        record(conn, request, tasks, user.id, user.email, "mfa_off", kind)


@router.post("/recovery-codes", response_model=RecoveryCodes)
def renew_codes(request: Request, tasks: BackgroundTasks, user: RecentUserDep, conn: ConnDep):
    if not methods(conn, user.id):
        raise ApiError(409, "mfa_off", "Switch on two-step verification first.")
    codes = _new_codes(conn, request, user.id)
    record(conn, request, tasks, user.id, user.email, "recovery_renewed")
    return {"codes": codes}
