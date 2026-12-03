"""Housekeeping (NFR-03, NFR-12): run it beside the API, with the maintenance login.

    python -m cue_api.maintenance run      # every minute
    python -m cue_api.maintenance once

Closes lost jobs, mails finished generations to people who asked for it, removes what has
expired, empties old trash and erases accounts whose grace period is over.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time

import psycopg
from psycopg.rows import dict_row

from .config import Settings, get_settings
from .mailer import send_mail
from .media import LocalMediaStore, MediaStore

log = logging.getLogger("cue.maintenance")

LOST = """
UPDATE animation_job SET status = 'failed', finished_at = clock_timestamp(),
       error_code = 'worker_lost', error_message = 'The worker stopped. Try again.'
WHERE  status = 'running' AND heartbeat_at < clock_timestamp() - interval '10 minutes'
"""
PENDING = """
SELECT n.id, n.kind, n.job_id, u.email, j.command_text
FROM   notification n JOIN app_user u ON u.id = n.user_id
LEFT   JOIN animation_job j ON j.id = n.job_id
WHERE  n.mailed_at IS NULL AND n.created_at > clock_timestamp() - interval '1 day'
  AND  u.email_verified_at IS NOT NULL
  AND  (u.preferences ->> ('mail_' || n.kind)) = 'true'
ORDER  BY n.created_at LIMIT 50
"""


def mail_notifications(conn, settings: Settings) -> int:
    sent = 0
    for row in conn.execute(PENDING).fetchall():
        name = row["command_text"] or "Your animation"
        done = row["kind"] == "job_done"
        subject = "Your Cue animation is ready" if done else "Your Cue animation failed"
        link = f"{settings.web_base_url}/app/animations/{row['job_id']}"
        # Marked first: a crash loses one message instead of repeating it every minute.
        conn.execute(
            "UPDATE notification SET mailed_at = clock_timestamp() WHERE id = %s", (row["id"],)
        )
        try:
            send_mail(settings, row["email"], subject, f"{name}\n\n{link}\n")
            sent += 1
        except Exception as exc:
            log.error("notification not delivered: %s", type(exc).__name__)
    return sent


def erase_account(conn, store: MediaStore, user: dict) -> None:
    """Rows first, files after: a crash leaves unreferenced files, never broken rows."""
    with conn.transaction():
        keys = conn.execute(
            "SELECT storage_key AS k FROM media_asset WHERE owner_id = %(u)s UNION ALL"
            " SELECT v.storage_key FROM drawing_version v JOIN drawing_project p"
            " ON p.id = v.project_id WHERE p.owner_id = %(u)s UNION ALL"
            " SELECT v.preview_key FROM drawing_version v JOIN drawing_project p"
            " ON p.id = v.project_id WHERE p.owner_id = %(u)s",
            {"u": user["id"]},
        ).fetchall()
        conn.execute("DELETE FROM animation_job WHERE owner_id = %s", (user["id"],))
        conn.execute("DELETE FROM media_asset WHERE owner_id = %s", (user["id"],))
        conn.execute("DELETE FROM app_user WHERE id = %s", (user["id"],))
    for key in [r["k"] for r in keys] + [user["avatar_key"]]:
        if key:
            store.delete(key)


def run_once(conn, store: MediaStore, settings: Settings) -> dict[str, int]:
    count = {"lost": conn.execute(LOST).rowcount, "mailed": mail_notifications(conn, settings)}
    for table in (
        "auth_session", "email_token", "one_time_code", "login_challenge", "oauth_state",
        "oauth_signup",
    ):  # fmt: skip
        count[table] = conn.execute(
            f"DELETE FROM {table} WHERE expires_at < clock_timestamp()"
        ).rowcount
    conn.execute("DELETE FROM password_reset WHERE expires_at < clock_timestamp()")
    conn.execute(
        "DELETE FROM rate_limit WHERE window_start < clock_timestamp() - interval '2 hours'"
    )
    conn.execute(
        "DELETE FROM security_event WHERE created_at < clock_timestamp() - interval '365 days'"
    )
    trash = conn.execute(
        "DELETE FROM media_asset a"
        " WHERE a.trashed_at < clock_timestamp() - make_interval(days => %s)"
        " AND NOT EXISTS (SELECT 1 FROM animation_job j"
        "  WHERE a.id IN (j.start_asset_id, j.end_asset_id)) RETURNING storage_key",
        (settings.trash_days,),
    ).fetchall()
    keys = [r["storage_key"] for r in trash]
    old = conn.execute(
        "SELECT v.storage_key, v.preview_key FROM drawing_version v JOIN drawing_project p"
        " ON p.id = v.project_id"
        " WHERE p.trashed_at < clock_timestamp() - make_interval(days => %s)",
        (settings.trash_days,),
    ).fetchall()
    conn.execute(
        "DELETE FROM drawing_project"
        " WHERE trashed_at < clock_timestamp() - make_interval(days => %s)",
        (settings.trash_days,),
    )
    for key in keys + [k for r in old for k in r.values()]:
        store.delete(key)
    count["trash"] = len(keys) + len(old)
    gone = conn.execute(
        "SELECT id, avatar_key FROM app_user"
        " WHERE deletion_requested_at < clock_timestamp() - make_interval(days => %s)",
        (settings.deletion_grace_days,),
    ).fetchall()
    for user in gone:
        erase_account(conn, store, user)
    count["accounts"] = len(gone)
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "once"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    url = os.environ.get("CUE_MAINTENANCE_DATABASE_URL")
    if not url:
        print("CUE_MAINTENANCE_DATABASE_URL is not set", file=sys.stderr)
        return 2
    settings = get_settings()
    store = LocalMediaStore(settings.media_root)
    with psycopg.connect(url, autocommit=True, row_factory=dict_row) as conn:
        while True:
            done = {k: v for k, v in run_once(conn, store, settings).items() if v}
            if done:
                log.info("cleaned %s", done)
            if args.command == "once":
                return 0
            time.sleep(60)


if __name__ == "__main__":
    sys.exit(main())
