"""The worker, through its own least-privileged role."""

from __future__ import annotations

import io
import secrets

import psycopg
import pytest
from PIL import Image
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from cue_api import worker
from cue_api.media import LocalMediaStore

from helpers import sign_up, submit


@pytest.fixture()
def queue(db, admin_url):
    password = secrets.token_hex(12)
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute("DROP ROLE IF EXISTS cue_worker_test_login")
        conn.execute(
            sql.SQL(
                "CREATE ROLE cue_worker_test_login LOGIN PASSWORD {} IN ROLE cue_worker"
            ).format(sql.Literal(password))
        )
    worker.register(db.su)
    url = make_conninfo(db.api_url, user="cue_worker_test_login", password=password)
    conn = psycopg.connect(url, autocommit=True, row_factory=dict_row)
    yield conn
    conn.close()


def test_a_job_becomes_a_video_with_the_input_drawings_at_both_ends(client, settings, queue):
    sign_up(client)
    job = submit(client)
    store = LocalMediaStore(settings.media_root)
    assert worker.run_once(queue, store, "w1") is True
    assert worker.run_once(queue, store, "w1") is False
    body = client.get(f"/api/jobs/{job}").json()
    assert (body["status"], body["frame_count"], body["model_name"]) == (
        "done",
        16,
        "flow-baseline",
    )
    assert client.get(f"/api/jobs/{job}/video").headers["content-type"] == "video/mp4"
    ends = []
    for n in (1, 16):
        data = client.get(f"/api/jobs/{job}/frames/{n}").content
        image = Image.open(io.BytesIO(data))
        assert image.size == worker.SIZE
        ends.append(image.convert("L").getpixel((10, 10)))
    assert ends == [255, 0]


def test_a_cancelled_job_is_not_overwritten(client, settings, queue, monkeypatch):
    sign_up(client)
    job = submit(client)
    real = worker.generate

    def cancel_meanwhile(*pages):
        assert client.post(f"/api/jobs/{job}/cancel").status_code == 200
        return real(*pages)

    monkeypatch.setattr(worker, "generate", cancel_meanwhile)
    store = LocalMediaStore(settings.media_root)
    worker.run_once(queue, store, "w1")
    assert client.get(f"/api/jobs/{job}").json()["status"] == "cancelled"
    assert not list((settings.media_root / "assets").rglob("*.mp4"))


def test_a_missing_file_fails_the_job_with_a_message(client, settings, queue):
    sign_up(client)
    job = submit(client)
    for path in (settings.media_root / "assets").rglob("*.png"):
        path.unlink()
    worker.run_once(queue, LocalMediaStore(settings.media_root), "w1")
    body = client.get(f"/api/jobs/{job}").json()
    assert body["status"] == "failed" and body["error_message"]


def test_transparent_drawings_land_on_white():
    buffer = io.BytesIO()
    Image.new("RGBA", (400, 400), (0, 0, 0, 0)).save(buffer, "PNG")
    page = worker.fit(buffer.getvalue())
    assert page.shape == (320, 512, 3) and page.min() == 255
