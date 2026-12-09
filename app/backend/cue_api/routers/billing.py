"""Credits and the monthly plan.

No payment provider is connected yet (``billing_test_mode``): subscribing records a test
subscription and grants the plan's credits without charging anyone. The endpoints keep their
shape when a provider arrives; only ``subscribe`` will hand over to its checkout.
"""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter

from .. import credits
from ..deps import ConnDep, SettingsDep, UserDep
from ..errors import ApiError
from ..schemas import BillingOut, PriceOut

router = APIRouter(prefix="/billing", tags=["billing"])

SUBSCRIBE = """
INSERT INTO subscription (user_id, plan, status, provider, provider_ref, current_period_end)
VALUES (%s, 'monthly', 'active', 'test', NULL, clock_timestamp() + %s)
ON CONFLICT (user_id) DO UPDATE SET status = 'active', cancelled_at = NULL,
    current_period_end = clock_timestamp() + %s
WHERE subscription.status = 'cancelled' AND subscription.current_period_end <= clock_timestamp()
RETURNING user_id
"""
RESUME = """
UPDATE subscription SET status = 'active', cancelled_at = NULL
WHERE  user_id = %s AND status = 'cancelled' AND current_period_end > clock_timestamp()
"""
CANCEL = """
UPDATE subscription SET status = 'cancelled', cancelled_at = clock_timestamp()
WHERE  user_id = %s AND status = 'active'
"""


def prices(settings) -> PriceOut:
    return PriceOut(
        plan_price_usd=settings.plan_price_usd,
        plan_credits=settings.plan_credits,
        welcome_credits=settings.welcome_credits,
        picture_cost=settings.picture_cost,
        generation_cost=settings.generation_cost,
        test_mode=settings.billing_test_mode,
    )


@router.get("/prices", response_model=PriceOut)
def get_prices(settings: SettingsDep):
    return prices(settings)


@router.get("", response_model=BillingOut)
def get_billing(user: UserDep, conn: ConnDep, settings: SettingsDep):
    credits.renew_due(conn, user.id, settings)
    return {
        "balance": credits.balance(conn, user.id),
        "subscription": conn.execute(credits.SUBSCRIPTION, (user.id,)).fetchone(),
        "entries": conn.execute(credits.ENTRIES, (user.id, 50)).fetchall(),
        "prices": prices(settings),
    }


@router.post("/subscribe", response_model=BillingOut)
def subscribe(user: UserDep, conn: ConnDep, settings: SettingsDep):
    if not settings.billing_test_mode:
        raise ApiError(501, "payments_unavailable", "Payments are not connected yet.")
    period = timedelta(days=30)
    with conn.transaction():
        conn.execute(credits.LOCK, (user.id,))
        if conn.execute(RESUME, (user.id,)).rowcount:
            pass  # the paid period is still running; nothing new to grant
        elif conn.execute(SUBSCRIBE, (user.id, period, period)).fetchone():
            credits.grant(conn, user.id, settings.plan_credits, "subscription", "test-checkout")
        else:
            raise ApiError(409, "already_subscribed", "Your plan is already active.")
    return get_billing(user, conn, settings)


@router.post("/cancel", response_model=BillingOut)
def cancel(user: UserDep, conn: ConnDep, settings: SettingsDep):
    """The plan stays usable until the end of the paid period, then stops renewing."""
    if not conn.execute(CANCEL, (user.id,)).rowcount:
        raise ApiError(409, "not_subscribed", "There is no active plan to cancel.")
    return get_billing(user, conn, settings)
