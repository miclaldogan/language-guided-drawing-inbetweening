"""Google and GitHub against a fake provider: linking rules and attacks."""

from __future__ import annotations

import base64
import hashlib
import re
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from helpers import mails, sign_up, verify_email


class Fake:
    """Stands in for both providers and checks the PKCE verifier like they do."""

    def __init__(self):
        self.google = {"sub": "g1", "email": "Ada@Example.test", "email_verified": True,
                       "name": "Ada"}  # fmt: skip
        self.mails = [{"email": "ada@example.test", "primary": True, "verified": True}]
        self.challenge = ""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "token" in url:
            form = parse_qs(request.content.decode())
            digest = hashlib.sha256(form["code_verifier"][0].encode()).digest()
            ok = base64.urlsafe_b64encode(digest).rstrip(b"=").decode() == self.challenge
            assert form["client_secret"] == ["secret"]
            return httpx.Response(200 if ok else 400, json={"access_token": "t"})
        assert request.headers["authorization"] == "Bearer t"
        if "userinfo" in url:
            return httpx.Response(200, json=self.google)
        if url.endswith("/emails"):
            return httpx.Response(200, json=self.mails)
        return httpx.Response(200, json={"id": 7, "name": None})


@pytest.fixture()
def settings(settings):
    secrets = {"google_client_id": "id", "github_client_id": "id",
               "google_client_secret": "secret", "github_client_secret": "secret"}  # fmt: skip
    return type(settings)(_env_file=None, **settings.model_dump() | secrets)


@pytest.fixture()
def fake(app, client):
    f = Fake()
    app.state.http = httpx.Client(transport=httpx.MockTransport(f))
    return f


def go(browser, fake, provider="google", link=False, **change):
    """Walk the redirects; returns the final path and query."""
    if link:
        r = browser.post(f"/api/auth/oauth/{provider}/link")
        assert r.status_code == 200, r.text
        location = r.json()["url"]
    else:
        location = browser.get(f"/api/auth/oauth/{provider}/start", follow_redirects=False).headers[
            "location"
        ]
    q = {k: v[0] for k, v in parse_qs(urlsplit(location).query).items()}
    fake.challenge = q["code_challenge"]
    params = {"code": "c", "state": q["state"]} | change
    r = browser.get(f"/api/auth/oauth/{provider}/callback", params=params, follow_redirects=False)
    assert r.status_code == 303
    return re.sub(r"^https?://[^/]+", "", r.headers["location"])


def join(browser, fake, provider="google", **body):
    """First visit: confirm the new account."""
    assert go(browser, fake, provider) == "/finish-sign-up"
    r = browser.post("/api/auth/oauth/signup", json={"accept_terms": True} | body)
    assert r.status_code == 201, r.text
    return r.json()


def test_only_configured_providers_are_offered(client, fake):
    assert client.get("/api/auth/providers").json() == {"providers": ["google", "github"]}


def test_sign_up_then_sign_in(client, other, fake, settings):
    assert join(client, fake, display_name="Ada L")["display_name"] == "Ada L"
    me = client.get("/api/auth/me").json()
    assert me["email"] == "ada@example.test" and me["email_verified"] and not me["has_password"]
    assert any("Welcome" in m for m in mails(settings))
    assert go(other, fake) == "/app"
    assert other.get("/api/auth/me").json()["id"] == me["id"]
    bad = other.post("/api/auth/login", json={"email": me["email"], "password": "x"})
    assert bad.status_code == 401


def test_github(client, fake):
    join(client, fake, "github")
    assert client.get("/api/auth/me").json()["email"] == "ada@example.test"


def test_unverified_address_is_refused(client, fake):
    fake.google["email_verified"] = False
    assert go(client, fake).startswith("/login?problem=unverified")
    fake.mails[0]["verified"] = False
    assert go(client, fake, "github").startswith("/login?problem=unverified")


def test_existing_account_is_not_taken_over(client, other, fake, db):
    sign_up(client, "ada@example.test")
    assert go(other, fake).startswith("/login?problem=exists")
    assert other.get("/api/auth/me").status_code == 401
    assert db.scalar("SELECT count(*) FROM identity") == 0


def test_state_is_one_time_and_bound_to_the_browser(client, other, fake):
    assert go(client, fake, state="forged-state-value").startswith("/login?problem=expired")
    location = client.get("/api/auth/oauth/google/start", follow_redirects=False).headers[
        "location"
    ]
    q = {k: v[0] for k, v in parse_qs(urlsplit(location).query).items()}
    fake.challenge = q["code_challenge"]
    for _ in range(2):  # a victim's browser, then the state is spent
        r = other.get(
            "/api/auth/oauth/google/callback",
            params={"code": "c", "state": q["state"]},
            follow_redirects=False,
        )
        assert "problem=expired" in r.headers["location"]


def test_cancel_and_provider_failure(client, fake):
    assert "problem=cancelled" in go(client, fake, code="")
    fake.google.pop("sub")
    assert "problem=provider" in go(client, fake)


def test_link_and_unlink(client, other, fake, settings):
    sign_up(client, "owner@example.test")
    verify_email(client, settings)
    assert go(client, fake, link=True) == "/app/account/methods"
    assert client.get("/api/security").json()["identities"][0]["email"] == "ada@example.test"
    assert go(other, fake) == "/app"  # the linked identity signs in to the same account
    assert other.get("/api/auth/me").json()["email"] == "owner@example.test"
    assert client.delete("/api/auth/identities/google").status_code == 204
    assert client.delete("/api/auth/identities/google").status_code == 404


def test_an_identity_belongs_to_one_account(client, other, fake, settings):
    join(client, fake)
    sign_up(other, "second@example.test")
    verify_email(other, settings)
    assert "problem=taken" in go(other, fake, link=True)


def test_last_method_stays_until_a_password_exists(client, fake):
    join(client, fake)
    r = client.delete("/api/auth/identities/google")
    assert r.status_code == 409 and r.json()["error"]["code"] == "last_method"
    body = {"new_password": "a good long one"}
    assert client.post("/api/security/password", json=body).status_code == 204
    assert client.post("/api/security/password", json=body).status_code == 409
    assert client.delete("/api/auth/identities/google").status_code == 204


def test_provider_sign_in_still_needs_the_second_step(client, other, fake):
    join(client, fake)
    client.post("/api/security/mfa/email")
    assert go(other, fake) == "/two-step"
    assert other.get("/api/auth/me").status_code == 401
    assert other.get("/api/auth/2fa").json()["mfa"] == ["email", "recovery"]


@pytest.mark.parametrize("provider", ["google", "github"])
def test_no_account_before_the_terms_are_accepted(client, other, fake, db, provider):
    assert go(client, fake, provider) == "/finish-sign-up"
    waiting = client.get("/api/auth/oauth/signup").json()
    assert waiting["provider"] == provider and waiting["email"] == "ada@example.test"
    assert client.get("/api/auth/me").status_code == 401
    for body in ({}, {"accept_terms": False}, {"accept_terms": True, "email": "x@example.test"}):
        assert client.post("/api/auth/oauth/signup", json=body).status_code == 422
    assert other.get("/api/auth/oauth/signup").status_code == 401  # another browser
    assert other.post("/api/auth/oauth/signup", json={"accept_terms": True}).status_code == 401
    assert db.scalar("SELECT count(*) FROM app_user") == 0
    assert client.post("/api/auth/oauth/signup", json={"accept_terms": True}).status_code == 201
    assert db.scalar("SELECT count(*) FROM app_user WHERE terms_accepted_at IS NOT NULL") == 1
    assert client.post("/api/auth/oauth/signup", json={"accept_terms": True}).status_code == 401


def test_cancelled_sign_up_leaves_nothing(client, fake, db):
    go(client, fake)
    assert client.delete("/api/auth/oauth/signup").status_code == 204
    assert client.get("/api/auth/oauth/signup").status_code == 401
    assert db.scalar("SELECT count(*) FROM oauth_signup") == 0
    assert db.scalar("SELECT count(*) FROM app_user") == 0


def test_late_sign_up_is_refused(client, fake, db):
    go(client, fake)
    db.su.execute("UPDATE oauth_signup SET expires_at = clock_timestamp() - interval '1 second'")
    assert client.post("/api/auth/oauth/signup", json={"accept_terms": True}).status_code == 401


def test_address_taken_while_confirming(client, other, fake, db):
    go(client, fake)
    sign_up(other, "ada@example.test")
    r = client.post("/api/auth/oauth/signup", json={"accept_terms": True})
    assert r.status_code == 409 and r.json()["error"]["code"] == "email_taken"
    assert db.scalar("SELECT count(*) FROM identity") == 0
