"""Credits and the monthly plan (migration 0006, test mode)."""

from __future__ import annotations

from helpers import png, sign_up, submit, upload


def _balance(client) -> int:
    return client.get("/api/billing").json()["balance"]


def test_new_account_gets_welcome_credits(client, settings):
    sign_up(client)
    billing = client.get("/api/billing").json()
    assert billing["balance"] == settings.welcome_credits == 20
    assert billing["subscription"] is None
    assert [e["reason"] for e in billing["entries"]] == ["welcome"]


def test_prices_are_public(client):
    prices = client.get("/api/billing/prices").json()
    assert prices["plan_price_usd"] == 4.0 and prices["test_mode"] is True


def test_generation_spends_credits_and_refuses_when_short(client, settings):
    settings.generation_cost = 15
    sign_up(client)
    submit(client)
    assert _balance(client) == 5
    response = client.post(
        "/api/jobs",
        json={"start_asset_id": upload(client, "start_drawing"),
              "end_asset_id": upload(client, "end_drawing", png(color=0))},
        headers={"Idempotency-Key": "00000000-0000-4000-8000-000000000001"},
    )  # fmt: skip
    assert response.status_code == 402
    assert response.json()["error"]["code"] == "not_enough_credits"
    assert _balance(client) == 5  # the refused job was not created and cost nothing


def test_replayed_submission_is_charged_once(client, settings):
    settings.generation_cost = 10
    sign_up(client)
    key = "00000000-0000-4000-8000-000000000002"
    submit(client, key=key)
    start, end = upload(client, "start_drawing"), upload(client, "end_drawing", png(color=0))
    client.post("/api/jobs", json={"start_asset_id": start, "end_asset_id": end},
                headers={"Idempotency-Key": key})  # fmt: skip
    assert _balance(client) == 10


def test_cancelled_and_failed_jobs_are_refunded_once(client, db, settings):
    settings.generation_cost = 10
    sign_up(client)
    db.model()
    cancelled, failed = submit(client), submit(client)
    assert _balance(client) == 0
    assert client.post(f"/api/jobs/{cancelled}/cancel").status_code == 200
    db.claim(failed)
    db.fail(failed)
    assert _balance(client) == 20
    reasons = [e["reason"] for e in client.get("/api/billing").json()["entries"]]
    assert reasons.count("refund") == 2


def test_test_subscription_grants_the_plan_once(client, settings):
    sign_up(client)
    billing = client.post("/api/billing/subscribe").json()
    assert billing["subscription"]["status"] == "active"
    assert billing["balance"] == 20 + settings.plan_credits
    assert client.post("/api/billing/subscribe").status_code == 409
    cancelled = client.post("/api/billing/cancel").json()
    assert cancelled["subscription"]["status"] == "cancelled"
    # Resuming inside the paid period grants nothing new.
    assert client.post("/api/billing/subscribe").json()["balance"] == 20 + settings.plan_credits


def test_period_end_renews_an_active_plan(client, db, settings):
    sign_up(client)
    client.post("/api/billing/subscribe")
    db.scalar(
        "UPDATE subscription SET started_at = now() - interval '61 days',"
        " current_period_end = now() - interval '31 days' RETURNING 1"
    )
    assert _balance(client) == 20 + 3 * settings.plan_credits  # two missed periods granted


def test_billing_needs_an_account(client):
    assert client.get("/api/billing").status_code == 401
    assert client.post("/api/billing/subscribe").status_code == 401
