"""E-mail verification and change, second factors, sessions, limits."""

from __future__ import annotations

import base64
import time

from cue_api.vault import totp

from helpers import last_code, mails, sign_up, verify_email

PW = "correct horse"


def totp_now(secret: str, shift: int = 0) -> str:
    return totp(base64.b32decode(secret), int(time.time() // 30) + shift)


def enable_totp(client, settings) -> tuple[str, list[str]]:
    verify_email(client, settings)
    secret = client.post("/api/security/totp").json()["secret"]
    r = client.post("/api/security/totp/confirm", json={"code": totp_now(secret, -1)})
    assert r.status_code == 200, r.text
    return secret, r.json()["codes"]


def error(response) -> str:
    return response.json()["error"]["code"]


def test_rfc6238_vector():
    assert totp(b"12345678901234567890", 59 // 30) == "287082"


def test_verification_link_works_once(client, settings):
    user = sign_up(client)
    assert user["email_verified"] is False
    verify_email(client, settings)
    assert client.get("/api/auth/me").json()["email_verified"] is True
    token = [m for m in mails(settings) if "verify-email#" in m][-1].split("#token=")[1].split()[0]
    assert error(client.post("/api/auth/email/verify", json={"token": token})) == "invalid_token"


def test_nothing_lasting_before_verification(client):
    sign_up(client)
    assert error(client.post("/api/security/totp")) == "email_unverified"
    assert error(client.post("/api/security/mfa/email")) == "email_unverified"
    assert error(client.post("/api/auth/oauth/google/link")) == "email_unverified"


def test_change_email(client, other, settings):
    old = sign_up(client)["email"]
    verify_email(client, settings)
    r = client.post("/api/auth/email/change", json={"email": "New@Example.test"})
    assert r.status_code == 202
    assert client.get("/api/auth/me").json()["email"] == old  # nothing yet
    verify_email(client, settings)
    assert client.get("/api/auth/me").json()["email"] == "new@example.test"
    assert any(m.startswith(f"To: {old}") and "address was changed" in m for m in mails(settings))
    login = {"email": "new@example.test", "password": PW}
    assert other.post("/api/auth/login", json=login).status_code == 200


def test_change_to_a_taken_address_tells_nothing(client, other, settings):
    taken = sign_up(other)["email"]
    sign_up(client)
    before = len(mails(settings))
    assert client.post("/api/auth/email/change", json={"email": taken}).status_code == 202
    assert len(mails(settings)) == before


def test_sensitive_changes_need_recent_authentication(client, db, settings):
    sign_up(client)
    verify_email(client, settings)
    db.su.execute("UPDATE auth_session SET authenticated_at = now() - interval '1 hour'")
    assert error(client.post("/api/security/totp")) == "reauth_required"
    assert error(client.get("/api/account/export")) == "reauth_required"
    assert error(client.post("/api/auth/reauth", json={"password": "no"})) == "wrong_code"
    assert client.post("/api/auth/reauth", json={"password": PW}).status_code == 204
    assert client.post("/api/security/totp").status_code == 200


def test_totp_sign_in_and_replay(client, other, settings, db):
    email = sign_up(client)["email"]
    secret, codes = enable_totp(client, settings)
    assert len(codes) == 10
    row = db.su.execute("SELECT secret FROM mfa_method").fetchone()[0]
    assert base64.b32decode(secret) not in bytes(row)
    r = other.post("/api/auth/login", json={"email": email, "password": PW}).json()
    assert r["user"] is None and r["mfa"] == ["totp", "recovery"]
    assert other.get("/api/auth/me").status_code == 401  # no session yet
    code = totp_now(secret)
    ok = other.post("/api/auth/2fa", json={"method": "totp", "code": code})
    assert ok.json()["user"]["email"] == email
    other.post("/api/auth/logout")
    other.post("/api/auth/login", json={"email": email, "password": PW})
    again = other.post("/api/auth/2fa", json={"method": "totp", "code": code})
    assert error(again) == "wrong_code"


def test_challenge_dies_after_five_wrong_codes(client, other, settings):
    email = sign_up(client)["email"]
    secret, _ = enable_totp(client, settings)
    other.post("/api/auth/login", json={"email": email, "password": PW})
    for _ in range(5):
        wrong = other.post("/api/auth/2fa", json={"method": "totp", "code": "000000"})
        assert wrong.status_code == 422
    right = other.post("/api/auth/2fa", json={"method": "totp", "code": totp_now(secret)})
    assert error(right) == "challenge_expired"


def test_recovery_code_works_once(client, other, settings):
    email = sign_up(client)["email"]
    _, codes = enable_totp(client, settings)
    for expected in (200, 422):
        other.post("/api/auth/login", json={"email": email, "password": PW})
        body = {"method": "recovery", "code": codes[0].upper()}
        assert other.post("/api/auth/2fa", json=body).status_code == expected
        other.post("/api/auth/logout")
    assert client.get("/api/security").json()["recovery_codes_left"] == 9
    assert any("recovery code was used" in m for m in mails(settings))


def test_password_reset_keeps_the_second_step(client, other, settings):
    email = sign_up(client)["email"]
    enable_totp(client, settings)
    other.post("/api/auth/password/forgot", json={"email": email})
    token = (
        [m for m in mails(settings) if "reset-password#" in m][-1].split("#token=")[1].split()[0]
    )
    other.post("/api/auth/password/reset", json={"token": token, "password": "another one"})
    r = other.post("/api/auth/login", json={"email": email, "password": "another one"}).json()
    assert r["user"] is None and "totp" in r["mfa"]


def test_email_code_sign_in(client, other, settings):
    email = sign_up(client)["email"]
    verify_email(client, settings)
    assert len(client.post("/api/security/mfa/email").json()["codes"]) == 10
    other.post("/api/auth/login", json={"email": email, "password": PW})
    assert other.post("/api/auth/2fa/send", json={"method": "email"}).status_code == 202
    assert other.post("/api/auth/2fa/send", json={"method": "email"}).status_code == 429
    sms = other.post("/api/auth/2fa/send", json={"method": "sms"})
    assert error(sms) == "invalid_method"
    body = {"method": "email", "code": last_code(settings)}
    assert other.post("/api/auth/2fa", json=body).status_code == 200


def test_phone_must_be_proven_then_receives_codes(client, other, settings):
    email = sign_up(client)["email"]
    verify_email(client, settings)
    assert client.post("/api/security/phone", json={"phone": "0532"}).status_code == 422
    assert client.post("/api/security/phone", json={"phone": "+905320000000"}).status_code == 202
    assert client.get("/api/security").json()["mfa"] == []
    wrong = client.post("/api/security/phone/confirm", json={"code": "abcdef"})
    assert error(wrong) == "wrong_code"
    r = client.post("/api/security/phone/confirm", json={"code": last_code(settings)})
    assert len(r.json()["codes"]) == 10
    other.post("/api/auth/login", json={"email": email, "password": PW})
    other.post("/api/auth/2fa/send", json={"method": "sms"})
    assert mails(settings)[-1].startswith("SMS to: +905320000000")
    body = {"method": "sms", "code": last_code(settings)}
    assert other.post("/api/auth/2fa", json=body).status_code == 200
    assert client.delete("/api/security/mfa/sms").status_code == 204
    overview = client.get("/api/security").json()
    assert overview["phone"] is None and overview["recovery_codes_left"] == 0


def test_sessions_can_be_ended(client, other):
    email = sign_up(client)["email"]
    other.post("/api/auth/login", json={"email": email, "password": PW})
    rows = client.get("/api/security/sessions").json()
    assert [r["current"] for r in rows] == [True, False]
    assert client.delete(f"/api/security/sessions/{rows[1]['id']}").status_code == 204
    assert other.get("/api/auth/me").status_code == 401
    sign_up(other)
    foreign = other.get("/api/security/sessions").json()[0]["id"]
    assert client.delete(f"/api/security/sessions/{foreign}").status_code == 404


def test_new_device_is_reported(client, other, settings):
    email = sign_up(client)["email"]
    other.post(
        "/api/auth/login", json={"email": email, "password": PW}, headers={"User-Agent": "Other/1"}
    )
    assert any("new device" in m for m in mails(settings))
    kinds = [e["kind"] for e in client.get("/api/security/events").json()]
    assert kinds == ["new_device", "sign_up"]


def test_login_is_limited_per_account_and_address(client, other):
    email = sign_up(client)["email"]
    for _ in range(10):
        r = other.post("/api/auth/login", json={"email": email, "password": "x"})
        assert r.status_code == 401
    r = other.post("/api/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 429 and "minutes" in r.json()["error"]["message"]
    fresh = sign_up(client)["email"]
    assert other.post("/api/auth/login", json={"email": fresh, "password": PW}).status_code == 200


def test_profile_and_preferences(client, other):
    sign_up(client)
    r = client.patch("/api/auth/me", json={"username": "iclal_d", "bio": "Draws."}).json()
    assert r["username"] == "iclal_d" and r["bio"] == "Draws."
    client.patch("/api/auth/me", json={"preferences": {"mail_job_done": True}})
    r = client.patch("/api/auth/me", json={"preferences": {"time_zone": "Europe/Istanbul"}}).json()
    assert r["preferences"] == {"mail_job_done": True, "time_zone": "Europe/Istanbul"}
    assert r["username"] == "iclal_d"
    sign_up(other)
    assert error(other.patch("/api/auth/me", json={"username": "iclal_d"})) == "username_taken"
    assert other.patch("/api/auth/me", json={"username": "No Spaces"}).status_code == 422


def test_start_is_refused_without_a_key_outside_development(settings):
    import pytest

    from cue_api.vault import Vault

    with pytest.raises(RuntimeError):
        Vault(settings.model_copy(update={"cookie_secure": True}))
