"""My drawings: list, rename, reuse; and the counts on the dashboard."""

from __future__ import annotations

from helpers import sign_up, submit, upload


def test_list_shows_use_and_is_private(client, other):
    sign_up(client)
    loose = upload(client, "start_drawing")
    job = submit(client)
    rows = {r["id"]: r for r in client.get("/api/assets").json()}
    assert len(rows) == 3
    assert rows[loose]["job_id"] is None
    assert sum(r["job_id"] == job for r in rows.values()) == 2
    sign_up(other)
    assert other.get("/api/assets").json() == []
    assert other.patch(f"/api/assets/{loose}", json={"title": "x"}).status_code == 404
    copy = other.post(f"/api/assets/{loose}/copy", json={"kind": "end_drawing"})
    assert copy.status_code == 404


def test_rename_and_reuse(client):
    sign_up(client)
    job = submit(client)
    source = next(r for r in client.get("/api/assets").json() if r["job_id"] == job)
    renamed = client.patch(f"/api/assets/{source['id']}", json={"title": "Standing"})
    assert renamed.json()["title"] == "Standing"
    copy = client.post(f"/api/assets/{source['id']}/copy", json={"kind": "end_drawing"}).json()
    assert copy["id"] != source["id"] and copy["title"] == "Standing"
    assert copy["kind"] == "end_drawing" and copy["job_id"] is None
    a = client.get(f"/api/assets/{source['id']}/content").content
    assert a == client.get(f"/api/assets/{copy['id']}/content").content
    assert client.delete(f"/api/assets/{copy['id']}").status_code == 204


def test_stats(client, db):
    sign_up(client)
    zero = client.get("/api/jobs/stats").json()
    assert zero == dict(queued=0, running=0, done=0, failed=0, cancelled=0, drawings=0)
    submit(client)
    stats = client.get("/api/jobs/stats").json()
    assert stats["queued"] == 1 and stats["drawings"] == 2
