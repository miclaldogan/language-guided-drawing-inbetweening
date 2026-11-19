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
from ..images import inspect_drawing
from ..media import new_storage_key
from ..schemas import AssetOut, InputKind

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
):
    data = file.file.read(settings.upload_max_bytes + 1)
    info = inspect_drawing(data, settings)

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
            ),
        ).fetchone()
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
