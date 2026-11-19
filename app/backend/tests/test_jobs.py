"""FR-02, FR-05..FR-10: submission, library, status, cancellation, deletion and results."""

from __future__ import annotations

import io
import threading
import uuid
import zipfile

from helpers import png, sign_up, submit, upload

PLAN = {
    "schema_version": 1,
    "source": "user",
    "events": [
        {"order": 1, "action": "gaze_left", "region": "gaze"},
        {"order": 2, "action": "head_turn_left", "region": "head"},
    ],
}
COMMAND = "First move the eyes to the left, then turn the head."


def _submit(client, **body):
    body.setdefault("start_asset_id", upload(client, "start_drawing"))
    body.setdefault("end_asset_id", upload(client, "end_drawing", png(color=0)))
    key = body.pop("key", str(uuid.uuid4()))
    return client.post("/api/jobs", json=body, headers={"Idempotency-Key": key})


def test_submit_without_instruction_queues_a_job(client, db):
    sign_up(client)
    db.model('{"steps": 50}')
    job_id = submit(client, seed=7)
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "queued" and job["seed"] == 7
    assert job["plan"] is None and job["command_text"] is None
    assert job["inference_params"] == {"steps": 50}  # snapshot of the active model defaults
    assert job["model_name"] is None and job["duration_seconds"] is None


def test_submit_with_approved_plan_records_plan_and_approval(client, db):
    sign_up(client)
    job_id = submit(client, command_text=COMMAND, plan=PLAN)
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["command_text"] == COMMAND
    assert job["plan_schema_version"] == 1
    assert [e["action"] for e in job["plan"]["events"]] == ["gaze_left", "head_turn_left"]
    assert db.scalar("SELECT plan_approved_at IS NOT NULL FROM animation_job")


def test_seed_is_generated_when_omitted(client):
    sign_up(client)
    assert 0 <= client.get(f"/api/jobs/{submit(client)}").json()["seed"] < 2**31


def test_plan_and_instruction_must_come_together(client, db):
    sign_up(client)
    for body in ({"command_text": COMMAND}, {"plan": PLAN}):
        response = _submit(client, **body)
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "plan_and_command_required"
    assert db.scalar("SELECT count(*) FROM animation_job") == 0


def test_invalid_plan_is_rejected_with_reasons(client):
    sign_up(client)
    plan = {
        "schema_version": 1,
        "source": "user",
        "events": [
            {"order": 1, "action": "surprise", "region": "expression"},
            {"order": 2, "action": "eyes_close", "region": "eyelids"},
        ],
    }
    response = _submit(client, command_text="Look surprised, then close the eyes.", plan=plan)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_plan"
    assert error["details"][0]["code"] == "conflicting_actions"


def test_idempotency_key_is_required_and_replays_return_the_same_job(client, db):
    sign_up(client)
    start, end = upload(client, "start_drawing"), upload(client, "end_drawing", png(color=0))
    body = {"start_asset_id": start, "end_asset_id": end}
    assert client.post("/api/jobs", json=body).status_code == 422

    key = str(uuid.uuid4())
    first = _submit(client, key=key, **body)
    replay = _submit(client, key=key, **body)
    assert first.status_code == replay.status_code == 202
    assert first.json()["created"] is True and replay.json()["created"] is False
    assert first.json()["job_id"] == replay.json()["job_id"]
    assert db.scalar("SELECT count(*) FROM animation_job") == 1


def test_concurrent_replays_create_exactly_one_job(client, db):
    sign_up(client)
    start, end = upload(client, "start_drawing"), upload(client, "end_drawing", png(color=0))
    key = str(uuid.uuid4())
    results = []

    def go():
        results.append(_submit(client, key=key, start_asset_id=start, end_asset_id=end))

    threads = [threading.Thread(target=go) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert {r.status_code for r in results} == {202}
    assert len({r.json()["job_id"] for r in results}) == 1
    assert sum(r.json()["created"] for r in results) == 1
    assert db.scalar("SELECT count(*) FROM animation_job") == 1


def test_drawings_cannot_be_shared_between_jobs_or_swapped(client):
    sign_up(client)
    start, end = upload(client, "start_drawing"), upload(client, "end_drawing", png(color=0))
    assert _submit(client, start_asset_id=start, end_asset_id=end).status_code == 202
    reused = _submit(client, start_asset_id=start)
    assert reused.status_code == 409 and reused.json()["error"]["code"] == "asset_in_use"

    start2, end2 = upload(client, "start_drawing"), upload(client, "end_drawing", png(color=0))
    assert _submit(client, start_asset_id=end2, end_asset_id=start2).status_code == 404
    same = _submit(client, start_asset_id=start2, end_asset_id=start2)
    assert same.json()["error"]["code"] == "same_drawing"


def test_another_users_drawings_and_jobs_are_invisible(client, other):
    sign_up(client)
    sign_up(other)
    job_id = submit(client)
    foreign_start = upload(client, "start_drawing")
    assert _submit(other, start_asset_id=foreign_start).status_code == 404

    assert other.get(f"/api/jobs/{job_id}").status_code == 404
    assert other.post(f"/api/jobs/{job_id}/cancel").status_code == 404
    assert other.delete(f"/api/jobs/{job_id}").status_code == 404
    assert other.get(f"/api/jobs/{job_id}/video").status_code == 404
    assert other.get(f"/api/jobs/{job_id}/frames/1").status_code == 404
    assert other.get("/api/jobs").json()["items"] == []
    assert client.get(f"/api/jobs/{job_id}").status_code == 200


def test_active_job_cap_when_configured(client, settings):
    sign_up(client)
    settings.max_active_jobs_per_user = 2
    submit(client)
    second = submit(client)
    blocked = _submit(client)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "too_many_active_jobs"
    client.post(f"/api/jobs/{second}/cancel")
    assert _submit(client).status_code == 202


def test_library_is_newest_first_and_paginates_without_gaps(client):
    sign_up(client)
    created = [submit(client) for _ in range(5)]
    first = client.get("/api/jobs", params={"limit": 2}).json()
    assert [job["id"] for job in first["items"]] == created[:-3:-1]

    seen, cursor = [], None
    while True:
        params = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        page = client.get("/api/jobs", params=params).json()
        seen += [job["id"] for job in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert seen == created[::-1]
    assert client.get("/api/jobs", params={"cursor": "garbage"}).status_code == 422


def test_cancel_queued_and_running_then_conflict(client, db):
    sign_up(client)
    db.model()
    queued, running = submit(client), submit(client)
    db.claim(running)
    for job_id in (queued, running):
        response = client.post(f"/api/jobs/{job_id}/cancel")
        assert response.status_code == 200 and response.json()["status"] == "cancelled"
    again = client.post(f"/api/jobs/{queued}/cancel")
    assert again.status_code == 409
    assert again.json()["error"]["details"] == [{"status": "cancelled"}]
    assert client.post(f"/api/jobs/{uuid.uuid4()}/cancel").status_code == 404


def test_failed_job_reports_a_clear_error(client, db):
    sign_up(client)
    db.model()
    job_id = submit(client)
    db.claim(job_id)
    db.fail(job_id)
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "failed"
    assert (job["error_code"], job["error_message"]) == (
        "generation_failed",
        "The generation failed.",
    )
    assert job["model_name"] == "cue-m3" and job["duration_seconds"] >= 0


def _finish(client, db, settings, frames: int = 16) -> str:
    db.model()
    job_id = submit(client)
    db.claim(job_id)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as handle:
        for n in range(1, frames + 1):
            handle.writestr(f"{n:03d}.png", png(64, 64, color=n))
    media = settings.media_root / "assets" / "zz"
    media.mkdir(parents=True)
    (media / f"{job_id}.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 2000)
    (media / f"{job_id}.zip").write_bytes(archive.getvalue())
    db.complete(job_id, f"assets/zz/{job_id}.mp4", f"assets/zz/{job_id}.zip", frames)
    return job_id


def test_results_are_served_only_when_done(client, db, settings):
    sign_up(client)
    pending = submit(client)
    assert client.get(f"/api/jobs/{pending}/video").status_code == 404
    assert client.get(f"/api/jobs/{pending}/frames/1").status_code == 404

    job_id = _finish(client, db, settings)
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "done" and job["frame_count"] == 16

    video = client.get(f"/api/jobs/{job_id}/video")
    assert video.status_code == 200 and video.headers["content-type"] == "video/mp4"
    assert "private" in video.headers["cache-control"]
    download = client.get(f"/api/jobs/{job_id}/video", params={"download": True})
    assert f"cue-{job_id}.mp4" in download.headers["content-disposition"]
    partial = client.get(f"/api/jobs/{job_id}/video", headers={"Range": "bytes=0-99"})
    assert partial.status_code == 206 and len(partial.content) == 100

    frame = client.get(f"/api/jobs/{job_id}/frames/16")
    assert frame.status_code == 200 and frame.content == png(64, 64, color=16)
    for n in (0, 17):
        assert client.get(f"/api/jobs/{job_id}/frames/{n}").status_code == 404


def test_missing_media_file_does_not_change_the_job(client, db, settings):
    sign_up(client)
    job_id = _finish(client, db, settings)
    (settings.media_root / "assets" / "zz" / f"{job_id}.mp4").unlink()
    response = client.get(f"/api/jobs/{job_id}/video")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "media_unavailable"
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "done"


def test_delete_requires_a_finished_job_and_removes_everything(client, db, settings):
    sign_up(client)
    active = submit(client)
    blocked = client.delete(f"/api/jobs/{active}")
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "job_active"
    client.post(f"/api/jobs/{active}/cancel")
    assert client.delete(f"/api/jobs/{active}").status_code == 204

    job_id = _finish(client, db, settings)
    assert client.delete(f"/api/jobs/{job_id}").status_code == 204
    assert client.get(f"/api/jobs/{job_id}").status_code == 404
    assert db.scalar("SELECT count(*) FROM animation_job") == 0
    assert db.scalar("SELECT count(*) FROM media_asset") == 0
    assert not [p for p in (settings.media_root / "assets").rglob("*") if p.is_file()]
