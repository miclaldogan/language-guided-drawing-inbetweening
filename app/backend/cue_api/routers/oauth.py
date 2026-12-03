"""Sign in with Google and GitHub (FR-14, FR-15): authorization code with PKCE.

``state`` is one-time and tied to the browser by a cookie. Only an address the provider has
verified is used. An existing account with the same address is never joined silently: its owner
signs in first and links the provider from the account page. A new person gets no account before
confirming the details and accepting the terms.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
from typing import Literal
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, BackgroundTasks, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from psycopg import errors as pg_errors

from ..config import Settings
from ..deps import ConnDep, SettingsDep, UserDep, VerifiedUserDep
from ..errors import ApiError
from ..limits import limit
from ..mailer import deliver, send_mail
from ..schemas import OAuthSignup, OAuthSignupOut, UserOut
from ..security import new_session_token, normalize_email, token_digest
from ..signin import first_factor_passed, open_session, record, set_cookie
from .auth import user_out

router = APIRouter(prefix="/auth", tags=["auth"])
Provider = Literal["google", "github"]
NONCE_COOKIE = "cue_oauth"
SIGNUP_COOKIE = "cue_signup"
SIGNUP_MINUTES = 15

AUTHORIZE = {
    "google": "https://accounts.google.com/o/oauth2/v2/auth",
    "github": "https://github.com/login/oauth/authorize",
}
TOKEN = {
    "google": "https://oauth2.googleapis.com/token",
    "github": "https://github.com/login/oauth/access_token",
}
SCOPE = {"google": "openid email profile", "github": "read:user user:email"}


def _client(provider: str, settings: Settings) -> tuple[str, str]:
    client_id = getattr(settings, f"{provider}_client_id")
    if not client_id:
        raise ApiError(404, "not_found", "This sign-in method is not available.")
    return client_id, getattr(settings, f"{provider}_client_secret").get_secret_value()


def _callback(provider: str, settings: Settings) -> str:
    return f"{settings.web_base_url}{settings.api_prefix}/auth/oauth/{provider}/callback"


@router.get("/providers")
def providers(settings: SettingsDep) -> dict[str, list[str]]:
    """Which sign-in methods are configured on this server."""
    return {"providers": [p for p in AUTHORIZE if getattr(settings, f"{p}_client_id")]}


def _start(provider, conn, settings, link_user=None) -> RedirectResponse:
    client_id, _ = _client(provider, settings)
    state, state_hash = new_session_token()
    nonce, nonce_hash = new_session_token()
    verifier = secrets.token_urlsafe(48)
    conn.execute(
        "INSERT INTO oauth_state (state_hash, nonce_hash, provider, verifier, link_user,"
        " expires_at) VALUES (%s, %s, %s, %s, %s, clock_timestamp() + interval '10 minutes')",
        (state_hash, nonce_hash, provider, verifier, link_user),
    )
    digest = hashlib.sha256(verifier.encode()).digest()
    query = {
        "client_id": client_id,
        "redirect_uri": _callback(provider, settings),
        "response_type": "code",
        "scope": SCOPE[provider],
        "state": state,
        "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
        "code_challenge_method": "S256",
    }
    if provider == "google":
        query["prompt"] = "select_account"
    url = f"{AUTHORIZE[provider]}?{urlencode(query)}"
    response = RedirectResponse(url, 303)
    set_cookie(response, NONCE_COOKIE, nonce, 600, settings)
    return response


@router.get("/oauth/{provider}/start")
def start(provider: Provider, request: Request, conn: ConnDep, settings: SettingsDep):
    limit(conn, "oauth", request.client.host if request.client else "", 120, 3600)
    return _start(provider, conn, settings)


@router.post("/oauth/{provider}/link")
def start_link(provider: Provider, user: VerifiedUserDep, conn: ConnDep, settings: SettingsDep):
    """Returns the provider's page; a POST, so another site cannot start a link."""
    redirect = _start(provider, conn, settings, user.id)
    response = JSONResponse({"url": redirect.headers["location"]})
    response.headers["set-cookie"] = redirect.headers["set-cookie"]
    return response


def _fetch(http: httpx.Client, provider: str, code: str, verifier: str, settings: Settings):
    """Subject, verified address and name of the person who just signed in at the provider."""
    client_id, client_secret = _client(provider, settings)
    token = http.post(
        TOKEN[provider],
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "code": code,
            "code_verifier": verifier,
            "redirect_uri": _callback(provider, settings),
            "grant_type": "authorization_code",
        },
        headers={"Accept": "application/json"},
    )
    token.raise_for_status()
    access = token.json()["access_token"]
    headers = {"Authorization": f"Bearer {access}", "Accept": "application/json"}
    if provider == "google":
        info = http.get("https://openidconnect.googleapis.com/v1/userinfo", headers=headers)
        info.raise_for_status()
        data = info.json()
        email = data["email"] if data.get("email_verified") is True else None
        return str(data["sub"]), normalize_email(email or ""), data.get("name")
    info = http.get("https://api.github.com/user", headers=headers)
    info.raise_for_status()
    mails = http.get("https://api.github.com/user/emails", headers=headers)
    mails.raise_for_status()
    primary = next((m for m in mails.json() if m["primary"] and m["verified"]), None)
    email = normalize_email(primary["email"]) if primary else None
    return str(info.json()["id"]), email, info.json().get("name")


@router.get("/oauth/{provider}/callback")
def callback(
    provider: Provider, request: Request, tasks: BackgroundTasks, conn: ConnDep,
    settings: SettingsDep, code: str = "", state: str = "",
):  # fmt: skip
    web = settings.web_base_url
    nonce = request.cookies.get(NONCE_COOKIE, "")
    row = conn.execute(
        "DELETE FROM oauth_state WHERE state_hash = %s AND provider = %s"
        " RETURNING nonce_hash, verifier, link_user, expires_at > clock_timestamp() AS fresh",
        (token_digest(state), provider),
    ).fetchone()
    link_user = row["link_user"] if row else None

    def back(problem: str | None = None) -> RedirectResponse:
        page = "/app/account/methods" if link_user else "/login"
        target = f"{web}{page}" + (f"?problem={problem}&provider={provider}" if problem else "")
        response = RedirectResponse(target, 303)
        response.delete_cookie(NONCE_COOKIE, path="/")
        return response

    if row is None or not row["fresh"] or bytes(row["nonce_hash"]) != token_digest(nonce):
        return back("expired")
    if not code:
        return back("cancelled")
    if link_user:  # the same person must still be signed in here
        session = request.cookies.get(settings.cookie_name, "")
        owner = conn.execute(
            "SELECT user_id FROM auth_session WHERE token_hash = %s"
            " AND expires_at > clock_timestamp()",
            (token_digest(session),),
        ).fetchone()
        if owner is None or owner["user_id"] != link_user:
            return back("expired")
    try:
        subject, email, name = _fetch(
            request.app.state.http, provider, code, row["verifier"], settings
        )
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        return back("provider")
    if email is None:
        return back("unverified")

    known = conn.execute(
        "SELECT i.user_id, u.email FROM identity i JOIN app_user u ON u.id = i.user_id"
        " WHERE i.provider = %s AND i.subject = %s",
        (provider, subject),
    ).fetchone()
    insert = "INSERT INTO identity (user_id, provider, subject, email) VALUES (%s, %s, %s, %s)"
    if link_user:
        if known:
            return back(None if known["user_id"] == link_user else "taken")
        try:
            with conn.transaction():
                conn.execute(insert, (link_user, provider, subject, email))
                own = conn.execute(
                    "SELECT email FROM app_user WHERE id = %s", (link_user,)
                ).fetchone()["email"]
                record(conn, request, tasks, link_user, own, "identity_linked", provider)
        except pg_errors.UniqueViolation:
            return back("taken")
        response = back()
    elif known:
        response = RedirectResponse(f"{web}/app", 303)
        user_id, address = known["user_id"], known["email"]
        if first_factor_passed(conn, request, response, tasks, user_id, address, provider):
            response.headers["location"] = f"{web}/two-step"
    else:
        if conn.execute("SELECT 1 FROM app_user WHERE email = %s", (email,)).fetchone():
            return back("exists")
        token, digest = new_session_token()
        conn.execute(
            "INSERT INTO oauth_signup (token_hash, provider, subject, email, name, expires_at)"
            " VALUES (%s, %s, %s, %s, %s, clock_timestamp() + make_interval(mins => %s))",
            (digest, provider, subject, email, (name or "").strip()[:80] or None, SIGNUP_MINUTES),
        )
        response = RedirectResponse(f"{web}/finish-sign-up", 303)
        set_cookie(response, SIGNUP_COOKIE, token, SIGNUP_MINUTES * 60, settings)
    response.delete_cookie(NONCE_COOKIE, path="/")
    return response


def _signup_hash(request: Request) -> bytes:
    return token_digest(request.cookies.get(SIGNUP_COOKIE, ""))


def _signup_over() -> ApiError:
    return ApiError(401, "signup_expired", "That took too long. Start again.")


@router.get("/oauth/signup", response_model=OAuthSignupOut)
def waiting_signup(request: Request, conn: ConnDep):
    """The new person who came back from a provider and has not confirmed yet."""
    row = conn.execute(
        "SELECT provider, email, name FROM oauth_signup"
        " WHERE token_hash = %s AND expires_at > clock_timestamp()",
        (_signup_hash(request),),
    ).fetchone()
    if row is None:
        raise _signup_over()
    return row


@router.post("/oauth/signup", status_code=201, response_model=UserOut)
def finish_signup(
    body: OAuthSignup, request: Request, response: Response, tasks: BackgroundTasks,
    conn: ConnDep, settings: SettingsDep,
):  # fmt: skip
    """Creates the account. The address is the provider's, never one sent by the browser."""
    try:
        with conn.transaction():
            row = conn.execute(
                "DELETE FROM oauth_signup WHERE token_hash = %s"
                " AND expires_at > clock_timestamp() RETURNING provider, subject, email",
                (_signup_hash(request),),
            ).fetchone()
            if row is None:
                raise _signup_over()
            user_id = conn.execute(
                "INSERT INTO app_user (email, display_name, email_verified_at, terms_accepted_at)"
                " VALUES (%s, %s, clock_timestamp(), clock_timestamp()) RETURNING id",
                (row["email"], (body.display_name or "").strip() or None),
            ).fetchone()["id"]
            conn.execute(
                "INSERT INTO identity (user_id, provider, subject, email) VALUES (%s, %s, %s, %s)",
                (user_id, row["provider"], row["subject"], row["email"]),
            )
    except pg_errors.UniqueViolation as exc:
        raise ApiError(409, "email_taken", "An account with this e-mail already exists.") from exc
    open_session(conn, request, response, tasks, user_id, row["email"], row["provider"], True)
    response.delete_cookie(SIGNUP_COOKIE, path="/")
    name = {"google": "Google", "github": "GitHub"}[row["provider"]]
    text = f"Your Cue account is ready. You sign in with {name}."
    tasks.add_task(deliver, send_mail, settings, row["email"], "Welcome to Cue", text)
    return user_out(conn, user_id)


@router.delete("/oauth/signup", status_code=204)
def cancel_signup(request: Request, response: Response, conn: ConnDep) -> None:
    """Forgets what the provider sent."""
    conn.execute("DELETE FROM oauth_signup WHERE token_hash = %s", (_signup_hash(request),))
    response.delete_cookie(SIGNUP_COOKIE, path="/")


@router.delete("/identities/{provider}", status_code=204)
def unlink(
    provider: Provider, request: Request, tasks: BackgroundTasks, user: UserDep, conn: ConnDep,
    recent: VerifiedUserDep,
) -> None:  # fmt: skip
    with conn.transaction():
        # Lock the account so two parallel removals cannot take away the last method.
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s::text, 1))", (user.id,))
        rows = conn.execute(
            "SELECT provider FROM identity WHERE user_id = %s", (user.id,)
        ).fetchall()
        if provider not in [r["provider"] for r in rows]:
            raise ApiError(404, "not_found", "This sign-in method is not linked.")
        if not user.has_password and len(rows) == 1:
            raise ApiError(409, "last_method", "Set a password first: this is your only way in.")
        conn.execute(
            "DELETE FROM identity WHERE user_id = %s AND provider = %s", (user.id, provider)
        )
        record(conn, request, tasks, user.id, user.email, "identity_unlinked", provider)
