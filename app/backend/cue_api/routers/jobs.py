"""Generation jobs: submission, library, status, cancellation, deletion and results.

The API only records and reports jobs. A separate GPU worker claims queued jobs from the same
table (``FOR UPDATE SKIP LOCKED``) and writes the results; nothing here blocks on generation.
"""

from __future__ import annotations

import base64
import binascii
import io
import secrets
import zipfile
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Header, Query, Response
from fastapi.responses import FileResponse
from psycopg import errors as pg_errors
from psycopg.types.json import Jsonb

from language_guided_drawing_inbetweening.plan import SCHEMA_VERSION, validate_plan

from .. import credits, queries
from ..deps import ConnDep, SettingsDep, StoreDep, UserDep
from ..errors import ApiError, not_found
from ..schemas import JobAccepted, JobCreate, JobOut, JobPage, JobStats, JobStatusOut

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _job_out(row: dict[str, Any]) -> dict[str, Any]:
    started, finished = row["started_at"], row["finished_at"]
    duration = (finished - started).total_seconds() if started and finished else None
    return {**row, "duration_seconds": duration}


def _encode_cursor(row: dict[str, Any]) -> str:
    raw = f"{row['created_at'].isoformat()}|{row['id']}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        stamp, job_id = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        return datetime.fromisoformat(stamp), UUID(job_id)
    except (ValueError, binascii.Error) as exc:
        raise ApiError(422, "invalid_cursor", "The page cursor is not valid.") from exc


@router.post("", status_code=202, response_model=JobAccepted)
def submit_job(
    body: JobCreate,
    idempotency_key: Annotated[UUID, Header(description="Client-generated UUID per submission.")],
    user: UserDep,
    conn: ConnDep,
    settings: SettingsDep,
):
    if (body.command_text is None) != (body.plan is None):
        raise ApiError(
            422,
            "plan_and_command_required",
            "Send both the instruction and its approved plan, or neither.",
        )
    if body.command_text is not None and len(body.command_text) > settings.command_max_length:
        raise ApiError(
            422,
            "command_too_long",
            f"The instruction is longer than {settings.command_max_length} characters.",
        )
    if body.plan is not None:
        issues = validate_plan(body.plan)
        if issues:
            raise ApiError(
                422,
                "invalid_plan",
                "The motion plan was rejected.",
                [
                    {"code": i.code, "message": i.message, "event_index": i.event_index}
                    for i in issues
                ],
            )
    if body.start_asset_id == body.end_asset_id:
        raise ApiError(422, "same_drawing", "The start and end drawings must be different.")

    try:
        with conn.transaction():
            conn.execute(queries.SUBMIT_LOCK, (user.id, idempotency_key))
            existing = conn.execute(queries.JOB_BY_KEY, (user.id, idempotency_key)).fetchone()
            if existing:
                return {"job_id": existing["id"], "created": False}

            for asset_id, kind in (
                (body.start_asset_id, "start_drawing"),
                (body.end_asset_id, "end_drawing"),
            ):
                asset = conn.execute(queries.ASSET, (asset_id, user.id)).fetchone()
                if asset is None or asset["kind"] != kind:
                    raise not_found("Drawing")

            cap = settings.max_active_jobs_per_user
            if cap:
                active = conn.execute(queries.ACTIVE_JOB_COUNT, (user.id,)).fetchone()["n"]
                if active >= cap:
                    raise ApiError(
                        429,
                        "too_many_active_jobs",
                        f"You already have {active} generations in progress.",
                    )

            model = conn.execute(queries.ACTIVE_MODEL_DEFAULTS).fetchone()
            row = conn.execute(
                queries.INSERT_JOB,
                {
                    "owner": user.id,
                    "key": idempotency_key,
                    "seed": body.seed if body.seed is not None else secrets.randbelow(2**31),
                    "params": Jsonb(model["inference_defaults"] if model else {}),
                    "start": body.start_asset_id,
                    "end": body.end_asset_id,
                    "command": body.command_text,
                    "plan": Jsonb(body.plan.model_dump(mode="json")) if body.plan else None,
                    "plan_version": SCHEMA_VERSION if body.plan else None,
                    "style": body.style,
                },
            ).fetchone()
            credits.spend(conn, user.id, settings.generation_cost, "generation", row["id"])
    except pg_errors.UniqueViolation as exc:
        raise ApiError(
            409, "asset_in_use", "One of the drawings already belongs to another generation."
        ) from exc
    return {"job_id": row["id"], "created": True}


@router.get("", response_model=JobPage)
def list_jobs(
    user: UserDep,
    conn: ConnDep,
    settings: SettingsDep,
    limit: Annotated[int, Query(ge=1)] = 20,
    cursor: str | None = None,
):
    limit = min(limit, settings.jobs_page_size_max)
    before_ts, before_id = _decode_cursor(cursor) if cursor else (None, None)
    rows = conn.execute(
        queries.JOBS_PAGE,
        {"owner": user.id, "before_ts": before_ts, "before_id": before_id, "limit": limit + 1},
    ).fetchall()
    page = rows[:limit]
    return {
        "items": [_job_out(row) for row in page],
        "next_cursor": _encode_cursor(page[-1]) if len(rows) > limit else None,
    }


@router.get("/stats", response_model=JobStats)
def job_stats(user: UserDep, conn: ConnDep):
    return conn.execute(queries.JOB_STATS, {"owner": user.id}).fetchone()


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: UUID, user: UserDep, conn: ConnDep):
    row = conn.execute(queries.JOB, (job_id, user.id)).fetchone()
    if row is None:
        raise not_found("Generation")
    return _job_out(row)


def _current_status(conn, job_id: UUID, owner: UUID) -> str:
    row = conn.execute(queries.JOB_STATUS, (job_id, owner)).fetchone()
    if row is None:
        raise not_found("Generation")
    return row["status"]


@router.post("/{job_id}/cancel", response_model=JobStatusOut)
def cancel_job(job_id: UUID, user: UserDep, conn: ConnDep):
    """Cancel a queued or running job. The worker's later result is rejected by its own
    conditional update, so a cancelled job never turns into ``done``."""
    if conn.execute(queries.CANCEL_JOB, (job_id, user.id)).rowcount == 1:
        return {"id": job_id, "status": "cancelled"}
    status = _current_status(conn, job_id, user.id)
    raise ApiError(
        409,
        "not_cancellable",
        f"The generation is already {status}.",
        [{"status": status}],
    )


@router.delete("/{job_id}", status_code=204)
def delete_job(job_id: UUID, user: UserDep, conn: ConnDep, store: StoreDep) -> None:
    """Delete a finished job with its drawings, frames and video (FR-09, NFR-05)."""
    with conn.transaction():
        row = conn.execute(queries.DELETE_JOB, (job_id, user.id)).fetchone()
        if row is None:
            _current_status(conn, job_id, user.id)  # 404 when missing or foreign
            raise ApiError(409, "job_active", "Cancel the generation first.")
        asset_ids = [value for value in row.values() if value is not None]
        keys = [r["storage_key"] for r in conn.execute(queries.DELETE_ASSETS, (asset_ids,))]
    for key in keys:  # after commit; a failure leaves an orphan file for the sweeper
        try:
            store.delete(key)
        except OSError:
            pass


@router.get("/{job_id}/video")
def job_video(job_id: UUID, user: UserDep, conn: ConnDep, store: StoreDep, download: bool = False):
    row = conn.execute(queries.JOB_VIDEO, (job_id, user.id)).fetchone()
    if row is None:
        raise not_found("Video")
    if not store.exists(row["storage_key"]):
        raise ApiError(500, "media_unavailable", "The video is temporarily unavailable.")
    return FileResponse(
        store.path(row["storage_key"]),
        media_type="video/mp4",
        filename=f"cue-{job_id}.mp4" if download else None,
        headers={"Cache-Control": "private"},
    )


@router.get("/{job_id}/frames.zip")
def job_frames_archive(job_id: UUID, user: UserDep, conn: ConnDep, store: StoreDep):
    row = conn.execute(queries.JOB_FRAMES, (job_id, user.id)).fetchone()
    if row is None or not store.exists(row["storage_key"]):
        raise not_found("Frames")
    return FileResponse(
        store.path(row["storage_key"]),
        media_type="application/zip",
        filename=f"cue-{job_id}-frames.zip",
    )


@router.get("/{job_id}/frames/{n}")
def job_frame(job_id: UUID, n: int, user: UserDep, conn: ConnDep, store: StoreDep):
    """One generated frame (1-based) from the job's frame archive."""
    row = conn.execute(queries.JOB_FRAMES, (job_id, user.id)).fetchone()
    if row is None or not 1 <= n <= row["frame_count"]:
        raise not_found("Frame")
    try:
        with zipfile.ZipFile(io.BytesIO(store.read(row["storage_key"]))) as archive:
            data = archive.read(f"{n:03d}.png")
    except (OSError, KeyError, zipfile.BadZipFile) as exc:
        raise ApiError(500, "media_unavailable", "The frame is temporarily unavailable.") from exc
    return Response(data, media_type="image/png", headers={"Cache-Control": "private"})
