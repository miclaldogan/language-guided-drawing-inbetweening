"""Credit ledger: the balance is the sum of the entries (migration 0006).

Every spend takes a per-user advisory lock, reads the balance and writes a negative entry in the
same transaction, so two requests at once cannot both spend the last credits.
"""

from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from psycopg import Connection

from .config import Settings
from .errors import ApiError

LOCK = "SELECT pg_advisory_xact_lock(hashtextextended('credit:' || %s::text, 0))"
BALANCE = "SELECT coalesce(sum(delta), 0)::int AS n FROM credit_entry WHERE user_id = %s"
INSERT = """
INSERT INTO credit_entry (user_id, delta, reason, job_id, reference)
VALUES (%s, %s, %s, %s, %s) RETURNING id
"""
ENTRIES = """
SELECT id, delta, reason, job_id, created_at FROM credit_entry
WHERE  user_id = %s ORDER BY created_at DESC, id DESC LIMIT %s
"""
SUBSCRIPTION = """
SELECT plan, status, provider, current_period_end, cancelled_at FROM subscription WHERE user_id = %s
"""
# Test mode renews in the read path; a real provider will renew from its webhook instead.
DUE = """
SELECT current_period_end FROM subscription
WHERE  user_id = %s AND status = 'active' AND current_period_end <= clock_timestamp()
"""
EXTEND = "UPDATE subscription SET current_period_end = %s WHERE user_id = %s"
PERIOD = timedelta(days=30)


def balance(conn: Connection, user_id: UUID) -> int:
    return conn.execute(BALANCE, (user_id,)).fetchone()["n"]


def spend(
    conn: Connection, user_id: UUID, cost: int, reason: str, job_id: UUID | None = None
) -> None:
    """Take ``cost`` credits inside the caller's transaction, or refuse with 402."""
    if cost <= 0:
        return
    conn.execute(LOCK, (user_id,))
    have = balance(conn, user_id)
    if have < cost:
        raise ApiError(
            402,
            "not_enough_credits",
            f"This needs {cost} credits and you have {have}.",
        )
    conn.execute(INSERT, (user_id, -cost, reason, job_id, None))


def grant(
    conn: Connection, user_id: UUID, amount: int, reason: str, reference: str | None = None
) -> None:
    conn.execute(INSERT, (user_id, amount, reason, None, reference))


def renew_due(conn: Connection, user_id: UUID, settings: Settings) -> None:
    """Grant each monthly period that has ended since the last visit (test mode only)."""
    if not settings.billing_test_mode:
        return
    with conn.transaction():
        conn.execute(LOCK, (user_id,))
        row = conn.execute(DUE, (user_id,)).fetchone()
        if row is None:
            return
        end = row["current_period_end"]
        now = conn.execute("SELECT clock_timestamp() AS t").fetchone()["t"]
        while end <= now:
            grant(conn, user_id, settings.plan_credits, "subscription", "test-renewal")
            end += PERIOD
        conn.execute(EXTEND, (end, user_id))
