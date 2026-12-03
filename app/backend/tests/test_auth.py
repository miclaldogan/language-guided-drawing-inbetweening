"""FR-01 and NFR-01: accounts, sessions and the cookie contract."""

from __future__ import annotations

from helpers import ORIGIN, sign_up


def test_register_sets_httponly_cookie_and_signs_in(client, db):
    user = sign_up(client, "  Artist@Example.TEST ")
    assert user["email"] == "artist@example.test"
    cookie = client.cookies.get("cue_session")
    assert cookie
    assert client.get("/api/auth/me").json() == user

    stored = db.scalar("SELECT password_hash FROM app_user")
    assert stored.startswith("$argon2id$")
    # Only the digest of the session token is stored.
    assert db.scalar("SELECT octet_length(token_hash) FROM auth_session") == 32
    assert cookie.encode() != bytes(db.scalar("SELECT token_hash FROM auth_session"))


def test_cookie_attributes(client):
    response = client.post(
        "/api/auth/register",
        json={"email": "a@example.test", "password": "correct horse", "accept_terms": True},
    )
    header = response.headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header and "path=/" in header


def test_register_rejects_bad_input(client):
    def post(email, password):
        return client.post(
            "/api/auth/register", json={"email": email, "password": password, "accept_terms": True}
        )

    assert post("not-an-email", "correct horse").json()["error"]["code"] == "invalid_email"
    assert post("a@example.test", "short").json()["error"]["code"] == "invalid_password"
    assert post("a@example.test", "correct horse").status_code == 201
    duplicate = post("A@example.test", "another password")
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "email_taken"


def test_login_logout_cycle(client, db):
    sign_up(client, "a@example.test", "correct horse")
    first_token = client.cookies.get("cue_session")
    assert client.post("/api/auth/logout").status_code == 204
    assert db.scalar("SELECT count(*) FROM auth_session") == 0
    assert client.get("/api/auth/me").status_code == 401

    response = client.post(
        "/api/auth/login", json={"email": "A@example.test", "password": "correct horse"}
    )
    assert response.status_code == 200
    assert client.cookies.get("cue_session") != first_token
    assert client.get("/api/auth/me").status_code == 200


def test_login_failures_are_indistinguishable(client):
    sign_up(client, "a@example.test", "correct horse")
    client.post("/api/auth/logout")
    wrong_password = client.post(
        "/api/auth/login", json={"email": "a@example.test", "password": "wrong password"}
    )
    unknown_user = client.post(
        "/api/auth/login", json={"email": "nobody@example.test", "password": "wrong password"}
    )
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()


def test_expired_or_forged_session_is_rejected(client, db):
    sign_up(client)
    db.su.execute(
        "UPDATE auth_session SET created_at = clock_timestamp() - interval '2 days',"
        " expires_at = clock_timestamp() - interval '1 day'"
    )
    assert client.get("/api/auth/me").status_code == 401
    client.cookies.set("cue_session", "forged-token")
    assert client.get("/api/auth/me").status_code == 401


def test_session_touch_is_rate_limited(client, db):
    sign_up(client)
    before = db.scalar("SELECT last_seen_at FROM auth_session")
    client.get("/api/auth/me")
    assert db.scalar("SELECT last_seen_at FROM auth_session") == before
    db.su.execute("UPDATE auth_session SET last_seen_at = last_seen_at - interval '5 minutes'")
    stale = db.scalar("SELECT last_seen_at FROM auth_session")
    client.get("/api/auth/me")
    assert db.scalar("SELECT last_seen_at FROM auth_session") > stale


def test_cross_site_writes_are_refused(client):
    sign_up(client)
    foreign = client.post("/api/auth/logout", headers={"Origin": "https://evil.example"})
    assert foreign.status_code == 403
    assert foreign.json()["error"]["code"] == "forbidden_origin"
    assert client.get("/api/auth/me").status_code == 200  # still signed in
    assert client.post("/api/auth/logout", headers={"Origin": ORIGIN}).status_code == 204


def test_terms_must_be_accepted_and_the_time_is_kept(client, db):
    body = {"email": "a@example.test", "password": "correct horse"}
    for extra in ({}, {"accept_terms": False}):
        assert client.post("/api/auth/register", json=body | extra).status_code == 422
    sign_up(client, "a@example.test")
    assert db.scalar("SELECT count(*) FROM app_user WHERE terms_accepted_at IS NOT NULL") == 1


def test_validation_errors_use_the_common_shape(client):
    response = client.post("/api/auth/register", json={"email": "a@example.test"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert error["details"][0]["field"] == "password"


def test_health_reports_database_and_media_store(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["database"] and body["media_store"]
