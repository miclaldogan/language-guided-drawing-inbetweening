"""FR-03 and FR-02: keyframe upload validation and ownership."""

from __future__ import annotations

import hashlib
import uuid

import pytest

from helpers import png, sign_up, submit, upload


def _post(client, data: bytes, kind: str = "start_drawing", name: str = "drawing.png"):
    return client.post("/api/assets", data={"kind": kind}, files={"file": (name, data)})


def test_upload_requires_sign_in(client):
    assert _post(client, png()).status_code == 401


def test_upload_stores_file_and_metadata(client, db, settings):
    sign_up(client)
    data = png(640, 400)
    body = _post(client, data).json()
    assert (body["kind"], body["content_type"]) == ("start_drawing", "image/png")
    assert (body["width"], body["height"], body["byte_size"]) == (640, 400, len(data))

    key, sha = db.su.execute("SELECT storage_key, sha256 FROM media_asset").fetchone()
    assert sha == hashlib.sha256(data).hexdigest()
    assert (settings.media_root / key).read_bytes() == data
    assert client.get(f"/api/assets/{body['id']}/content").content == data


def test_format_is_taken_from_the_bytes_not_the_name(client):
    sign_up(client)
    jpeg = _post(client, png(fmt="JPEG"), name="really.png")
    assert jpeg.status_code == 201 and jpeg.json()["content_type"] == "image/jpeg"


@pytest.mark.parametrize(
    ("data", "code", "status"),
    [
        (b"", "empty_file", 422),
        (b"this is not an image", "unreadable_image", 422),
        (png()[:200], "unreadable_image", 422),
        (png(fmt="GIF"), "unsupported_format", 422),
        (png(100, 100), "unsupported_size", 422),
        (png(5000, 300), "unsupported_size", 422),
    ],
    ids=["empty", "text", "truncated", "gif", "too-small", "too-wide"],
)
def test_rejected_uploads_leave_nothing_behind(client, db, settings, data, code, status):
    sign_up(client)
    response = _post(client, data)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert db.scalar("SELECT count(*) FROM media_asset") == 0
    assert not list((settings.media_root / "assets").rglob("*.*"))


def test_oversized_upload_is_refused(app, client, settings):
    sign_up(client)
    settings.upload_max_bytes = 1000
    too_big = png(600, 600)
    assert len(too_big) > 1000
    response = _post(client, too_big)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"


def test_unknown_kind_is_refused(client):
    sign_up(client)
    assert _post(client, png(), kind="result_video").status_code == 422


def test_drawings_are_private(client, other):
    sign_up(client)
    sign_up(other)
    asset_id = upload(client, "start_drawing")
    assert other.get(f"/api/assets/{asset_id}/content").status_code == 404
    assert other.delete(f"/api/assets/{asset_id}").status_code == 404
    assert client.get(f"/api/assets/{uuid.uuid4()}/content").status_code == 404


def test_delete_unused_drawing_removes_row_and_file(client, db, settings):
    sign_up(client)
    asset_id = upload(client, "start_drawing")
    key = db.scalar("SELECT storage_key FROM media_asset")
    assert client.delete(f"/api/assets/{asset_id}").status_code == 204
    assert db.scalar("SELECT count(*) FROM media_asset") == 0
    assert not (settings.media_root / key).exists()


def test_drawing_used_by_a_job_cannot_be_deleted(client):
    sign_up(client)
    start = upload(client, "start_drawing")
    submit(client, start_asset_id=start)
    response = client.delete(f"/api/assets/{start}")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "asset_in_use"
