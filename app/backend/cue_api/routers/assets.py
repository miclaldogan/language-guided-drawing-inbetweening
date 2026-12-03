"""Keyframe uploads (FR-03). A drawing is private to its owner (FR-02)."""

from __future__ import annotations

import hashlib
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import FileResponse

from .. import queries
from ..deps import ConnDep, SettingsDep, StoreDep, UserDep
from ..errors import ApiError, not_found
from ..images import prepare_drawing
from ..media import new_storage_key
from ..schemas import AssetCopy, AssetOut, AssetUpdate, InputKind

router = APIRouter(prefix="/assets", tags=["assets"])

_IMAGE_KINDS = {"start_drawing", "end_drawing", "thumbnail"}


@router.post("", status_code=201, response_model=AssetOut)
def upload_drawing(
    kind: Annotated[InputKind, Form()],
    file: Annotated[UploadFile, File()],
    user: UserDep,
    conn: ConnDep,
    store: StoreDep,
    settings: SettingsDep,
    title: Annotated[str | None, Form(min_length=1, max_length=120)] = None,
):
    data = file.file.read(settings.upload_max_bytes + 1)
    data, info = prepare_drawing(data, settings)

    key = new_storage_key(info.content_type)
    store.put(key, data)  # file first, row second
    try:
        return conn.execute(
            queries.INSERT_ASSET,
            (
                user.id,
                kind,
                key,
                info.content_type,
                len(data),
                info.width,
                info.height,
                hashlib.sha256(data).hexdigest(),
                title,
            ),
        ).fetchone()
    except Exception:
        store.delete(key)
        raise


@router.get("", response_model=list[AssetOut])
def list_drawings(user: UserDep, conn: ConnDep, trashed: bool = False):
    """The user's drawings, newest first, with the generation that uses each one."""
    return conn.execute(queries.DRAWINGS, (user.id, trashed)).fetchall()


@router.patch("/{asset_id}", response_model=AssetOut)
def update_drawing(asset_id: UUID, body: AssetUpdate, user: UserDep, conn: ConnDep):
    sent = body.model_fields_set
    values = body.model_dump() | {
        "id": asset_id,
        "owner": user.id,
        "set_title": "title" in sent,
        "set_collection": "collection" in sent,
    }
    row = conn.execute(queries.UPDATE_DRAWING, values).fetchone()
    if row is None:
        raise not_found("Drawing")
    return row


@router.post("/{asset_id}/copy", status_code=201, response_model=AssetOut)
def copy_drawing(asset_id: UUID, body: AssetCopy, user: UserDep, conn: ConnDep, store: StoreDep):
    """Use a drawing again: a generation owns its drawings, so reuse makes a copy."""
    source = conn.execute(queries.ASSET, (asset_id, user.id)).fetchone()
    if source is None or source["kind"] not in ("start_drawing", "end_drawing"):
        raise not_found("Drawing")
    try:
        data = store.read(source["storage_key"])
    except OSError as exc:
        raise ApiError(500, "media_unavailable", "The drawing is temporarily unavailable.") from exc
    key = new_storage_key(source["content_type"])
    store.put(key, data)
    try:
        values = (user.id, body.kind, key, source["content_type"], len(data), source["width"])
        values += (source["height"], source["sha256"], source["title"])
        return conn.execute(queries.INSERT_ASSET, values).fetchone()
    except Exception:
        store.delete(key)
        raise


@router.get("/{asset_id}/content")
def asset_content(asset_id: UUID, user: UserDep, conn: ConnDep, store: StoreDep):
    row = conn.execute(queries.ASSET, (asset_id, user.id)).fetchone()
    if row is None or row["kind"] not in _IMAGE_KINDS:
        raise not_found("Drawing")
    if not store.exists(row["storage_key"]):
        raise ApiError(500, "media_unavailable", "The drawing is temporarily unavailable.")
    return FileResponse(
        store.path(row["storage_key"]),
        media_type=row["content_type"],
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.delete("/{asset_id}", status_code=204)
def delete_drawing(asset_id: UUID, user: UserDep, conn: ConnDep, store: StoreDep) -> None:
    """Remove an uploaded drawing that no generation uses yet (replace before submitting)."""
    row = conn.execute(queries.DELETE_INPUT_ASSET, {"id": asset_id, "owner": user.id}).fetchone()
    if row is None:
        existing = conn.execute(queries.ASSET, (asset_id, user.id)).fetchone()
        if existing is None or existing["kind"] not in ("start_drawing", "end_drawing"):
            raise not_found("Drawing")
        raise ApiError(
            409, "asset_in_use", "This drawing belongs to a generation; delete the generation."
        )
    store.delete(row["storage_key"])  # row first, file after commit
