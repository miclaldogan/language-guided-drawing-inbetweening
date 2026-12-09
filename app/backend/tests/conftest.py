"""Disposable PostgreSQL 18 database per test, reached through the real least-privileged role.

Uses ``CUE_TEST_ADMIN_URL`` (a superuser connection string) when it is set, otherwise starts a
throw-away container. Only synthetic data is used.
"""

from __future__ import annotations

import os
import secrets
import shutil
import subprocess
import time
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from cue_api.config import Settings
from cue_api.main import create_app
from cue_api.migrate import migrate

from helpers import ORIGIN

IMAGE = "postgres:18@sha256:edb0c08dc33befd0262ab3b5cf1c4f3f8cfd8b09e88c05b45adee29d6761ddb6"
API_LOGIN = "cue_api_test_login"


def _wait(url: str) -> None:
    for _ in range(100):
        try:
            psycopg.connect(url, connect_timeout=2).close()
            return
        except psycopg.OperationalError:
            time.sleep(0.3)
    raise RuntimeError("PostgreSQL did not start")


@pytest.fixture(scope="session")
def admin_url():
    url = os.environ.get("CUE_TEST_ADMIN_URL")
    if url:
        _wait(url)
        yield url
        return
    if shutil.which("docker") is None:
        pytest.skip("needs CUE_TEST_ADMIN_URL or Docker")
    password = secrets.token_hex(16)
    name = f"cue-api-test-{os.getpid()}"
    subprocess.run(
        ["docker", "run", "-d", "--rm", "--name", name, "-e", f"POSTGRES_PASSWORD={password}",
         "-p", "127.0.0.1::5432", "--tmpfs", "/var/lib/postgresql:rw", IMAGE],
        check=True, capture_output=True,
    )  # fmt: skip
    try:
        out = subprocess.run(
            ["docker", "port", name, "5432/tcp"], check=True, capture_output=True, text=True
        ).stdout
        port = out.strip().splitlines()[0].rsplit(":", 1)[1]
        url = f"postgresql://postgres:{password}@127.0.0.1:{port}/postgres"
        _wait(url)
        yield url
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)


@pytest.fixture(scope="session")
def api_password(admin_url):
    """Cluster-wide roles: the group roles first (finding F-08), then one API login."""
    password = secrets.token_hex(16)
    with psycopg.connect(admin_url, autocommit=True) as conn:
        for role in ("cue_api", "cue_worker", "cue_maintenance"):
            if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone():
                conn.execute(f"CREATE ROLE {role} NOLOGIN")
        conn.execute(f"DROP ROLE IF EXISTS {API_LOGIN}")
        conn.execute(
            psycopg.sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} IN ROLE cue_api").format(
                psycopg.sql.Identifier(API_LOGIN), psycopg.sql.Literal(password)
            )
        )
    return password


class Database:
    """Superuser handle for arranging state the API role is not allowed to create."""

    def __init__(self, url: str) -> None:
        self.su = psycopg.connect(url, autocommit=True)

    def model(self, defaults: str = "{}") -> uuid.UUID:
        return self.su.execute(
            "INSERT INTO model_version (name, version_label, weights_sha256, supports_plan,"
            " inference_defaults, is_active) VALUES ('cue-m3', 'v1', %s, true, %s, true)"
            " RETURNING id",
            ("b" * 64, defaults),
        ).fetchone()[0]

    def claim(self, job_id: str, worker: str = "w1") -> None:
        self.su.execute(
            "UPDATE animation_job SET status='running', started_at=clock_timestamp(),"
            " heartbeat_at=clock_timestamp(), locked_by=%s,"
            " model_version_id=(SELECT id FROM model_version WHERE is_active) WHERE id=%s",
            (worker, job_id),
        )

    def fail(self, job_id: str) -> None:
        self.su.execute(
            "UPDATE animation_job SET status='failed', finished_at=clock_timestamp(),"
            " error_code='generation_failed', error_message='The generation failed.'"
            " WHERE id=%s",
            (job_id,),
        )

    def complete(self, job_id: str, video_key: str, frames_key: str, frames: int = 16) -> None:
        owner = self.su.execute(
            "SELECT owner_id FROM animation_job WHERE id=%s", (job_id,)
        ).fetchone()[0]
        ids = []
        for kind, key, ctype in (
            ("result_video", video_key, "video/mp4"),
            ("frames_archive", frames_key, "application/zip"),
        ):
            ids.append(
                self.su.execute(
                    "INSERT INTO media_asset (owner_id, kind, storage_key, content_type,"
                    " byte_size, width, height, sha256) VALUES (%s,%s,%s,%s,1000,512,320,%s)"
                    " RETURNING id",
                    (owner, kind, key, ctype, "c" * 64),
                ).fetchone()[0]
            )
        self.su.execute(
            "UPDATE animation_job SET status='done', finished_at=clock_timestamp(),"
            " video_asset_id=%s, frames_asset_id=%s, frame_count=%s WHERE id=%s",
            (ids[0], ids[1], frames, job_id),
        )

    def scalar(self, sql: str, *params):
        return self.su.execute(sql, params).fetchone()[0]


@pytest.fixture()
def db(admin_url, api_password):
    name = "t_" + uuid.uuid4().hex[:10]
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(f"CREATE DATABASE {name}")
    url = make_conninfo(admin_url, dbname=name)
    database = Database(url)
    migrate(database.su)
    database.api_url = make_conninfo(url, user=API_LOGIN, password=api_password)
    yield database
    database.su.close()
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE {name} WITH (FORCE)")


@pytest.fixture()
def settings(db, tmp_path):
    assert conninfo_to_dict(db.api_url)["user"] == API_LOGIN
    return Settings(
        _env_file=None,
        database_url=db.api_url,
        media_root=tmp_path / "media",
        mail_outbox=tmp_path / "outbox",
        cookie_secure=False,
        allowed_origins=(ORIGIN,),
        db_pool_max=4,
        # Free generation keeps the job tests about jobs; test_billing.py sets its own prices.
        generation_cost=0,
        picture_cost=0,
    )


@pytest.fixture()
def app(settings):
    return create_app(settings)


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def other(app):
    """A second browser, for ownership tests."""
    with TestClient(app) as test_client:
        yield test_client
