"""Migration runner: ordered, recorded and repeatable."""

from __future__ import annotations

import psycopg

from cue_api.config import DEFAULT_MIGRATIONS_DIR
from cue_api.migrate import applied, available, migrate


def test_migrations_are_recorded_and_not_reapplied(db):
    versions = [version for version, _ in available(DEFAULT_MIGRATIONS_DIR)]
    assert versions == sorted(versions) and versions[0] == "0001_initial"
    assert applied(db.su) == versions
    assert migrate(db.su) == []


def test_api_role_cannot_touch_the_schema_or_other_tables(db):
    with psycopg.connect(db.api_url, autocommit=True) as conn:
        for statement in (
            "DROP TABLE animation_job",
            "DELETE FROM app_user",
            "UPDATE animation_job SET seed = 1",
            "INSERT INTO model_version (name, version_label, weights_sha256, supports_plan)"
            " VALUES ('x', 'y', repeat('a', 64), false)",
        ):
            try:
                conn.execute(statement)
            except psycopg.errors.InsufficientPrivilege:
                continue
            raise AssertionError(f"API role was allowed to run: {statement}")
