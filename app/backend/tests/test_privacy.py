"""Export, deletion, notifications, trash, projects and housekeeping."""

from __future__ import annotations

import io
import json
import secrets
import zipfile
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from cue_api.maintenance import run_once
from cue_api.media import LocalMediaStore

from helpers import mails, png, sign_up, submit, upload, verify_email


@pytest.fixture()
def keeper(db, admin_url):
    """A connection with the maintenance role's rights only."""
    name, password = "cue_keeper_test", secrets.token_hex(12)
    db.su.execute(f"DROP ROLE IF EXISTS {name}")
    db.su.execute(f"CREATE ROLE {name} LOGIN PASSWORD '{password}' IN ROLE cue_maintenance")
    url = make_conninfo(db.api_url, user=name, password=password)
    with psycopg.connect(url, autocommit=True, row_factory=dict_row) as conn:
        yield conn


def archive(**extra) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, data in ({"project.json": b"{}", "layers/a.png": png()} | extra).items():
            # A fixed time stamp: two archives made in different seconds must still be equal.
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), data)
    return buffer.getvalue()


def save(client, project, base, data=None):
    return client.put(
        f"/api/projects/{project}/content",
        data={"base_version": base, "width": 512, "height": 320},
        files={"file": ("p.zip", data or archive()), "preview": ("p.png", png())},
    )


def new_project(client) -> str:
    body = {"title": "Pose", "width": 512, "height": 320}
    return client.post("/api/projects", json=body).json()["id"]


def test_project_versions_and_conflict(client, other):
    sign_up(client)
    p = new_project(client)
    assert client.get(f"/api/projects/{p}/content").status_code == 404
    assert save(client, p, 0).json()["version"] == 1
    assert save(client, p, 1).json()["version"] == 2
    stale = save(client, p, 1)
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "version_conflict"
    assert [v["number"] for v in client.get(f"/api/projects/{p}/versions").json()] == [2, 1]
    assert client.get(f"/api/projects/{p}/content?version=1").content == archive()
    sign_up(other)
    for path in ("", "/content", "/preview", "/versions"):
        assert other.get(f"/api/projects/{p}{path}").status_code == 404
    assert save(other, p, 2).status_code == 404
    assert other.delete(f"/api/projects/{p}").status_code == 404


def test_old_versions_are_dropped_with_their_files(client, settings):
    settings.project_versions = 2
    sign_up(client)
    p = new_project(client)
    for n in range(4):
        assert save(client, p, n).status_code == 200
    assert [v["number"] for v in client.get(f"/api/projects/{p}/versions").json()] == [4, 3]
    assert len(list((settings.media_root / "assets").rglob("*.zip"))) == 2


@pytest.mark.parametrize(
    "data",
    [b"not a zip", archive(**{"../evil.sh": b"x"}), archive(**{"layers/b.png": b"nope"})],
)
def test_bad_project_files_are_refused(client, data):
    sign_up(client)
    r = save(client, new_project(client), 0, data)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_project"


def test_trash_restore_and_purge(client, db, keeper, settings):
    sign_up(client)
    drawing, project = upload(client, "start_drawing"), new_project(client)
    save(client, project, 0)
    assert client.delete(f"/api/projects/{project}").status_code == 409
    for path in (f"assets/{drawing}", f"projects/{project}"):
        assert client.patch(f"/api/{path}", json={"trashed": True}).status_code == 200
    assert client.get("/api/assets").json() == [] == client.get("/api/projects").json()
    assert len(client.get("/api/assets?trashed=true").json()) == 1
    assert client.patch(f"/api/assets/{drawing}", json={"trashed": False}).status_code == 200
    assert len(client.get("/api/assets").json()) == 1
    db.su.execute("UPDATE drawing_project SET trashed_at = now() - interval '31 days'")
    run_once(keeper, LocalMediaStore(settings.media_root), settings)
    assert client.get(f"/api/projects/{project}").status_code == 404
    assert len(list((settings.media_root / "assets").rglob("*.*"))) == 1


def test_favourites_and_collections(client):
    sign_up(client)
    d = upload(client, "start_drawing")
    r = client.patch(f"/api/assets/{d}", json={"favourite": True, "collection": "Bows"}).json()
    assert r["favourite"] and r["collection"] == "Bows"
    r = client.patch(f"/api/assets/{d}", json={"collection": None}).json()
    assert r["collection"] is None and r["favourite"]


def test_export_holds_the_files_and_no_secrets(client):
    email = sign_up(client)["email"]
    submit(client)
    save(client, new_project(client), 0)
    with zipfile.ZipFile(io.BytesIO(client.get("/api/account/export").content)) as z:
        document = z.read("account.json").decode()
        assert json.loads(document)["profile"][0]["email"] == email
        assert "argon2" not in document and "storage_key" not in document
        names = z.namelist()
    assert sum(n.startswith("files/") for n in names) == 2
    assert sum(n.startswith("projects/") for n in names) == 1


def test_account_is_erased_after_the_grace_period(client, db, keeper, settings):
    sign_up(client)
    store = LocalMediaStore(settings.media_root)
    submit(client)
    save(client, new_project(client), 0)
    client.put("/api/account/avatar", files={"file": ("a.png", png())})
    assert client.post("/api/account/delete").status_code == 204
    run_once(keeper, store, settings)
    assert client.get("/api/auth/me").json()["deletion_requested_at"]
    client.post("/api/account/restore")
    assert client.get("/api/auth/me").json()["deletion_requested_at"] is None
    client.post("/api/account/delete")
    db.su.execute("UPDATE app_user SET deletion_requested_at = now() - interval '8 days'")
    assert run_once(keeper, store, settings)["accounts"] == 1
    assert client.get("/api/auth/me").status_code == 401
    assert db.scalar("SELECT count(*) FROM app_user") == 0
    assert list((settings.media_root / "assets").rglob("*.*")) == []


def test_avatar_is_reencoded_and_private(client, other):
    sign_up(client)
    r = client.put("/api/account/avatar", files={"file": ("a.jpg", png(900, 300, fmt="JPEG"))})
    assert r.status_code == 204 and client.get("/api/auth/me").json()["has_avatar"]
    assert client.get("/api/account/avatar").headers["content-type"] == "image/png"
    sign_up(other)
    assert other.get("/api/account/avatar").status_code == 404
    bad = client.put("/api/account/avatar", files={"file": ("a.png", b"GIF89a")})
    assert bad.status_code == 422


def test_notifications_and_mail_by_choice(client, db, keeper, settings):
    db.model()
    sign_up(client)
    verify_email(client, settings)
    store = LocalMediaStore(settings.media_root)
    job = submit(client)
    db.claim(job)
    db.fail(job)
    rows = client.get("/api/account/notifications").json()
    assert [(r["kind"], r["job_id"], r["read_at"]) for r in rows] == [("job_failed", job, None)]
    assert run_once(keeper, store, settings)["mailed"] == 0
    client.patch("/api/auth/me", json={"preferences": {"mail_job_failed": True}})
    assert run_once(keeper, store, settings)["mailed"] == 1
    assert run_once(keeper, store, settings)["mailed"] == 0
    assert "animation failed" in mails(settings)[-1]
    client.post("/api/account/notifications/read")
    assert client.get("/api/account/notifications").json()[0]["read_at"]


def test_lost_job_is_closed(client, db, keeper, settings):
    db.model()
    sign_up(client)
    job = submit(client)
    db.claim(job)
    db.su.execute(
        "UPDATE animation_job SET created_at = now() - interval '1 hour',"
        " started_at = now() - interval '1 hour', heartbeat_at = now() - interval '20 minutes'"
    )
    assert run_once(keeper, LocalMediaStore(settings.media_root), settings)["lost"] == 1
    assert client.get(f"/api/jobs/{job}").json()["error_code"] == "worker_lost"


def test_migration_0004_can_be_undone_and_redone(db):
    folder = (
        Path(__file__).parents[3] / "docs/architecture/database-and-diagrams-v2/database/migrations"
    )
    with db.su.transaction(force_rollback=True):
        db.su.execute("TRUNCATE app_user CASCADE")
        for direction in ("down", "up"):
            db.su.execute(
                (folder / f"0004_identity_and_security.{direction}.sql").read_text("utf-8")
            )
        assert db.scalar("SELECT count(*) FROM identity") == 0
