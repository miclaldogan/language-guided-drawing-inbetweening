"""Layered drawing projects with versions (FR-33)."""

from __future__ import annotations

import io
import json
import re
import zipfile
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import FileResponse
from psycopg import Connection

from ..deps import ConnDep, SettingsDep, StoreDep, UserDep
from ..errors import ApiError, not_found
from ..images import inspect_drawing
from ..media import new_storage_key
from ..schemas import ProjectCreate, ProjectOut, ProjectUpdate, VersionOut

router = APIRouter(prefix="/projects", tags=["projects"])

_COLUMNS = "id, title, width, height, version, created_at, updated_at, trashed_at"
_ENTRY = re.compile(r"project\.json|layers/[0-9a-z-]{1,64}\.png")


def _project(conn: Connection, project_id: UUID, owner: UUID) -> dict:
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM drawing_project WHERE id = %s AND owner_id = %s",
        (project_id, owner),
    ).fetchone()
    if row is None:
        raise not_found("Drawing")
    return row


def check_archive(data: bytes, limit: int) -> None:
    """Only a description and PNG layers, of bounded size: nothing else is stored."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            items = archive.infolist()
            names = [i.filename for i in items]
            if (
                len(items) > 101
                or len(set(names)) != len(names)
                or "project.json" not in names
                or not all(_ENTRY.fullmatch(n) for n in names)
                or sum(i.file_size for i in items) > 2 * limit
            ):
                raise ValueError
            json.loads(archive.read("project.json"))
            for name in names:
                if name.endswith(".png"):
                    with archive.open(name) as handle:
                        if handle.read(8) != b"\x89PNG\r\n\x1a\n":
                            raise ValueError
    except (zipfile.BadZipFile, ValueError, RuntimeError, OSError) as exc:
        raise ApiError(422, "invalid_project", "The drawing file is not valid.") from exc


@router.get("", response_model=list[ProjectOut])
def list_projects(user: UserDep, conn: ConnDep, trashed: bool = False):
    return conn.execute(
        f"SELECT {_COLUMNS} FROM drawing_project WHERE owner_id = %s"
        " AND (trashed_at IS NOT NULL) = %s ORDER BY updated_at DESC LIMIT 500",
        (user.id, trashed),
    ).fetchall()


@router.post("", status_code=201, response_model=ProjectOut)
def create_project(body: ProjectCreate, user: UserDep, conn: ConnDep):
    return conn.execute(
        "INSERT INTO drawing_project (owner_id, title, width, height) VALUES (%s, %s, %s, %s)"
        f" RETURNING {_COLUMNS}",
        (user.id, body.title, body.width, body.height),
    ).fetchone()


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: UUID, user: UserDep, conn: ConnDep):
    return _project(conn, project_id, user.id)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(project_id: UUID, body: ProjectUpdate, user: UserDep, conn: ConnDep):
    row = conn.execute(
        "UPDATE drawing_project SET title = coalesce(%s, title), trashed_at ="
        " CASE %s::boolean WHEN true THEN coalesce(trashed_at, clock_timestamp())"
        " WHEN false THEN NULL ELSE trashed_at END"
        f" WHERE id = %s AND owner_id = %s RETURNING {_COLUMNS}",
        (body.title, body.trashed, project_id, user.id),
    ).fetchone()
    if row is None:
        raise not_found("Drawing")
    return row


@router.put("/{project_id}/content", response_model=ProjectOut)
def save(
    project_id: UUID, base_version: Annotated[int, Form(ge=0)],
    width: Annotated[int, Form(ge=256, le=4096)], height: Annotated[int, Form(ge=256, le=4096)],
    file: Annotated[UploadFile, File()], preview: Annotated[UploadFile, File()],
    user: UserDep, conn: ConnDep, store: StoreDep, settings: SettingsDep,
):  # fmt: skip
    """Store the next version. A save based on an older version answers 409."""
    _project(conn, project_id, user.id)
    data = file.file.read(settings.project_max_bytes + 1)
    if len(data) > settings.project_max_bytes:
        raise ApiError(413, "file_too_large", "The drawing is too large to save.")
    check_archive(data, settings.project_max_bytes)
    picture = preview.file.read(settings.upload_max_bytes + 1)
    inspect_drawing(picture, settings)
    keys = new_storage_key("application/zip"), new_storage_key("image/png")
    old: list[str] = []
    try:
        store.put(keys[0], data)
        store.put(keys[1], picture)
        with conn.transaction():
            row = conn.execute(
                "UPDATE drawing_project SET version = version + 1, width = %s, height = %s,"
                " updated_at = clock_timestamp() WHERE id = %s AND owner_id = %s AND version = %s"
                f" RETURNING {_COLUMNS}",
                (width, height, project_id, user.id, base_version),
            ).fetchone()
            if row is None:
                raise ApiError(
                    409, "version_conflict", "This drawing was saved somewhere else meanwhile."
                )
            conn.execute(
                "INSERT INTO drawing_version (project_id, number, storage_key, preview_key,"
                " byte_size) VALUES (%s, %s, %s, %s, %s)",
                (project_id, row["version"], *keys, len(data)),
            )
            gone = conn.execute(
                "DELETE FROM drawing_version WHERE project_id = %s AND number <= %s"
                " RETURNING storage_key, preview_key",
                (project_id, row["version"] - settings.project_versions),
            ).fetchall()
            old = [k for g in gone for k in g.values()]
    except Exception:
        for key in keys:
            store.delete(key)
        raise
    for key in old:
        store.delete(key)
    return row


def _file(conn, store, user, project_id, number, column, media_type) -> FileResponse:
    project = _project(conn, project_id, user.id)
    row = conn.execute(
        f"SELECT {column} AS key FROM drawing_version WHERE project_id = %s AND number = %s",
        (project_id, number or project["version"]),
    ).fetchone()
    if row is None or not store.exists(row["key"]):
        raise not_found("Version")
    return FileResponse(
        store.path(row["key"]), media_type=media_type,
        headers={"Cache-Control": "private, max-age=3600" if number else "private, no-cache"},
    )  # fmt: skip


@router.get("/{project_id}/content")
def content(
    project_id: UUID, user: UserDep, conn: ConnDep, store: StoreDep, version: int | None = None
):
    return _file(conn, store, user, project_id, version, "storage_key", "application/zip")


@router.get("/{project_id}/preview")
def preview_image(
    project_id: UUID, user: UserDep, conn: ConnDep, store: StoreDep, version: int | None = None
):
    return _file(conn, store, user, project_id, version, "preview_key", "image/png")


@router.get("/{project_id}/versions", response_model=list[VersionOut])
def versions(project_id: UUID, user: UserDep, conn: ConnDep):
    _project(conn, project_id, user.id)
    return conn.execute(
        "SELECT number, byte_size, created_at FROM drawing_version WHERE project_id = %s"
        " ORDER BY number DESC",
        (project_id,),
    ).fetchall()


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: UUID, user: UserDep, conn: ConnDep, store: StoreDep) -> None:
    """Erase a drawing that is in the trash."""
    with conn.transaction():
        keys = conn.execute(
            "SELECT v.storage_key, v.preview_key FROM drawing_version v"
            " JOIN drawing_project p ON p.id = v.project_id"
            " WHERE p.id = %s AND p.owner_id = %s FOR UPDATE OF p",
            (project_id, user.id),
        ).fetchall()
        done = conn.execute(
            "DELETE FROM drawing_project WHERE id = %s AND owner_id = %s"
            " AND trashed_at IS NOT NULL",
            (project_id, user.id),
        )
        if done.rowcount != 1:
            _project(conn, project_id, user.id)
            raise ApiError(409, "not_in_trash", "Move the drawing to the trash first.")
    for row in keys:
        for key in row.values():
            store.delete(key)
