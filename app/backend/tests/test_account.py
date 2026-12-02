"""Profile, password change and password reset."""

from __future__ import annotations

import re

from helpers import mails, sign_up

NEW = "a brand new secret"


def _link_token(settings) -> str:
    latest = [m for m in mails(settings) if "reset-password#" in m][-1]
    return re.search(r"reset-password#token=([\w-]+)", latest).group(1)


def test_display_name_is_kept(client):
    user = sign_up(client)
    assert user["display_name"] is None
    assert client.patch("/api/auth/me", json={"display_name": "İclal"}).status_code == 200
    assert client.get("/api/auth/me").json()["display_name"] == "İclal"


def test_reset_flow_signs_out_everywhere_and_works_once(client, other, settings):
    email = sign_up(client)["email"]
    assert other.post("/api/auth/password/forgot", json={"email": email}).status_code == 202
    token = _link_token(settings)
    body = {"token": token, "password": NEW}
    assert other.post("/api/auth/password/reset", json=body).status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    again = other.post("/api/auth/password/reset", json=body)
    assert again.status_code == 422 and again.json()["error"]["code"] == "invalid_token"
    old = other.post("/api/auth/login", json={"email": email, "password": "correct horse"})
    assert old.status_code == 401
    good = other.post("/api/auth/login", json={"email": email, "password": NEW})
    assert good.status_code == 200 and "password_hash" not in good.json()


def test_unknown_address_gets_the_same_answer_and_no_mail(client, settings):
    sign_up(client)
    known = client.post("/api/auth/password/forgot", json={"email": "nobody@example.test"})
    assert known.status_code == 202 and known.json() == {"status": "accepted"}
    assert not any("reset-password" in m for m in mails(settings))


def test_requests_are_throttled_and_tokens_expire(client, db, settings):
    email = sign_up(client)["email"]
    for _ in range(3):
        client.post("/api/auth/password/forgot", json={"email": email})
    assert sum("reset-password#" in m for m in mails(settings)) == 1
    db.su.execute(
        "UPDATE password_reset SET created_at = now() - interval '2 hours',"
        " expires_at = now() - interval '1 hour'"
    )
    body = {"token": _link_token(settings), "password": NEW}
    assert client.post("/api/auth/password/reset", json=body).status_code == 422


def test_a_weak_password_does_not_use_up_the_link(client, settings):
    email = sign_up(client)["email"]
    client.post("/api/auth/password/forgot", json={"email": email})
    token = _link_token(settings)
    weak = client.post("/api/auth/password/reset", json={"token": token, "password": "short"})
    assert weak.json()["error"]["code"] == "invalid_password"
    good = client.post("/api/auth/password/reset", json={"token": token, "password": NEW})
    assert good.status_code == 204


def test_change_password_needs_the_current_one_and_keeps_this_session(client, other):
    email = sign_up(client)["email"]
    other.post("/api/auth/login", json={"email": email, "password": "correct horse"})
    bad = client.post(
        "/api/auth/password/change", json={"current_password": "no", "new_password": NEW}
    )
    assert bad.json()["error"]["code"] == "wrong_password"
    ok = client.post(
        "/api/auth/password/change",
        json={"current_password": "correct horse", "new_password": NEW},
    )
    assert ok.status_code == 204
    assert client.get("/api/auth/me").status_code == 200
    assert other.get("/api/auth/me").status_code == 401
