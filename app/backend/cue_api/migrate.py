"""Plain-SQL migration runner (decision D-12).

    python -m cue_api.migrate up                 # apply pending migrations
    python -m cue_api.migrate status             # list applied and pending versions

Run it with the schema owner account (``CUE_MIGRATION_DATABASE_URL``), never with the API
login. The group roles ``cue_api``, ``cue_worker`` and ``cue_maintenance`` must exist before
``0002`` runs unless the owner account may create roles (finding F-08).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import psycopg

from .config import DEFAULT_MIGRATIONS_DIR

_LEDGER = """
CREATE TABLE IF NOT EXISTS schema_migration (
    version    text        PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT clock_timestamp()
)
"""


def available(directory: Path) -> list[tuple[str, Path]]:
    return sorted((p.name.removesuffix(".up.sql"), p) for p in directory.glob("*.up.sql"))


def applied(conn: psycopg.Connection) -> list[str]:
    conn.execute(_LEDGER)
    return [row[0] for row in conn.execute("SELECT version FROM schema_migration ORDER BY 1")]


def migrate(conn: psycopg.Connection, directory: Path = DEFAULT_MIGRATIONS_DIR) -> list[str]:
    """Apply pending migrations in order, one transaction each. Returns the applied versions."""
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('cue_schema_migration', 0))")
        done = set(applied(conn))
    newly: list[str] = []
    for version, path in available(directory):
        if version in done:
            continue
        with conn.transaction():
            conn.execute(path.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migration (version) VALUES (%s)", (version,))
        newly.append(version)
    return newly


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("up", "status"))
    parser.add_argument("--dir", type=Path, default=DEFAULT_MIGRATIONS_DIR)
    args = parser.parse_args()

    url = os.environ.get("CUE_MIGRATION_DATABASE_URL")
    if not url:
        print("CUE_MIGRATION_DATABASE_URL is not set", file=sys.stderr)
        return 2
    with psycopg.connect(url, autocommit=True) as conn:
        if args.command == "up":
            for version in migrate(conn, args.dir):
                print(f"applied {version}")
        else:
            done = set(applied(conn))
            for version, _ in available(args.dir):
                print(f"{'applied' if version in done else 'pending'}  {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
