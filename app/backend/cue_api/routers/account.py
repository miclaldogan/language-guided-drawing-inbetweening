"""Avatar, data export, account deletion and notifications (FR-22, FR-24, FR-25, FR-37)."""

from __future__ import annotations

import io
import json
import tempfile
import zipfile
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from PIL import Image, ImageOps

from ..deps import ConnDep, RecentUserDep, SettingsDep, StoreDep, UserDep
from ..errors import ApiError, not_found
from ..media import new_storage_key
from ..schemas import NotificationOut
from ..signin import record

router = APIRouter(prefix="/account", tags=["account"])


@router.put("/avatar", status_code=204)
def set_avatar(
    file: Annotated[UploadFile, File()], user: UserDep, conn: ConnDep, store: StoreDep,
    settings: SettingsDep,
) -> None:  # fmt: skip
    """Re-encoded to a 256-pixel square, which also removes the photo's metadata."""
    data = file.file.read(settings.avatar_max_bytes + 1)
    if len(data) > settings.avatar_max_bytes:
        raise ApiError(413, "file_too_large", "The picture is larger than 4 MB.")
    try:
        image = Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "WEBP"))
        if max(image.size) > 8000:
            raise ValueError
        image = ImageOps.exif_transpose(image).convert("RGB")
    except Exception as exc:
        raise ApiError(422, "invalid_image", "Use a PNG, JPEG or WebP picture.") from exc
    buffer = io.BytesIO()
    ImageOps.fit(image, (256, 256), Image.Resampling.LANCZOS).save(buffer, "PNG")
    key = new_storage_key("image/png")
    store.put(key, buffer.getvalue())
    conn.execute("UPDATE app_user SET avatar_key = %s WHERE id = %s", (key, user.id))
    if user.avatar_key:
        store.delete(user.avatar_key)


@router.delete("/avatar", status_code=204)
def remove_avatar(user: UserDep, conn: ConnDep, store: StoreDep) -> None:
    conn.execute("UPDATE app_user SET avatar_key = NULL WHERE id = %s", (user.id,))
    if user.avatar_key:
        store.delete(user.avatar_key)


@router.get("/avatar")
def avatar(user: UserDep, store: StoreDep):
    if not user.avatar_key or not store.exists(user.avatar_key):
        raise not_found("Picture")
    return FileResponse(
        store.path(user.avatar_key), media_type="image/png",
        headers={"Cache-Control": "private, no-cache"},
    )  # fmt: skip


@router.get("/export")
def export(user: RecentUserDep, conn: ConnDep, store: StoreDep):
    """Everything the account holds, as a ZIP: readable JSON and the original files."""
    rows = lambda sql: conn.execute(sql, (user.id,)).fetchall()  # noqa: E731
    files = rows(
        "SELECT id, kind, title, collection, favourite, storage_key, content_type, created_at"
        " FROM media_asset WHERE owner_id = %s"
    )
    projects = rows(
        "SELECT p.id, p.title, p.width, p.height, p.created_at, p.updated_at, v.number,"
        " v.storage_key, v.preview_key FROM drawing_project p"
        " LEFT JOIN drawing_version v ON v.project_id = p.id WHERE p.owner_id = %s"
    )
    document = {
        "profile": rows(
            "SELECT email, display_name, username, bio, phone, preferences, created_at,"
            " email_verified_at, terms_accepted_at FROM app_user WHERE id = %s"
        ),
        "sign_in_methods": rows(
            "SELECT provider, email, created_at FROM identity WHERE user_id = %s"
        ),
        "sessions": rows(
            "SELECT user_agent, ip, created_at, last_seen_at FROM auth_session WHERE user_id = %s"
        ),
        "security_history": rows(
            "SELECT kind, detail, ip, user_agent, created_at FROM security_event"
            " WHERE user_id = %s ORDER BY created_at"
        ),
        "animations": rows(
            "SELECT id, status, command_text, plan, seed, start_asset_id, end_asset_id,"
            " video_asset_id, frames_asset_id, created_at, finished_at FROM animation_job"
            " WHERE owner_id = %s ORDER BY created_at"
        ),
        "drawings": [{k: v for k, v in f.items() if k != "storage_key"} for f in files],
        "projects": [{k: v for k, v in p.items() if not k.endswith("_key")} for p in projects],
    }
    out = tempfile.TemporaryFile()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("account.json", json.dumps(document, indent=1, default=str))

        def add(name: str, key: str | None) -> None:
            if key and store.exists(key):
                archive.write(store.path(key), name)

        for f in files:
            extension = f["storage_key"].rsplit(".", 1)[1]
            add(f"files/{f['kind']}/{f['id']}.{extension}", f["storage_key"])
        for p in projects:
            add(f"projects/{p['id']}/{p['number']}.zip", p["storage_key"])
        add("avatar.png", user.avatar_key)
    out.seek(0)

    def chunks():
        with out:
            while data := out.read(1 << 20):
                yield data

    return StreamingResponse(
        chunks(), media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="cue-data.zip"',
                 "Cache-Control": "no-store"},
    )  # fmt: skip


@router.post("/delete", status_code=204)
def request_deletion(
    request: Request, tasks: BackgroundTasks, user: RecentUserDep, conn: ConnDep
) -> None:
    """The account is erased after the grace period unless it is restored."""
    with conn.transaction():
        conn.execute(
            "UPDATE app_user SET deletion_requested_at = coalesce(deletion_requested_at,"
            " clock_timestamp()) WHERE id = %s",
            (user.id,),
        )
        conn.execute(
            "DELETE FROM auth_session WHERE user_id = %s AND id <> %s", (user.id, user.session_id)
        )
        record(conn, request, tasks, user.id, user.email, "deletion_requested")


@router.post("/restore", status_code=204)
def restore(request: Request, tasks: BackgroundTasks, user: UserDep, conn: ConnDep) -> None:
    conn.execute("UPDATE app_user SET deletion_requested_at = NULL WHERE id = %s", (user.id,))
    record(conn, request, tasks, user.id, user.email, "deletion_cancelled")


@router.get("/notifications", response_model=list[NotificationOut])
def notifications(user: UserDep, conn: ConnDep):
    return conn.execute(
        "SELECT n.id, n.job_id, n.kind, j.command_text, n.created_at, n.read_at"
        " FROM notification n LEFT JOIN animation_job j ON j.id = n.job_id"
        " WHERE n.user_id = %s ORDER BY n.created_at DESC LIMIT 50",
        (user.id,),
    ).fetchall()


@router.post("/notifications/read", status_code=204)
def mark_read(user: UserDep, conn: ConnDep) -> None:
    conn.execute(
        "UPDATE notification SET read_at = clock_timestamp()"
        " WHERE user_id = %s AND read_at IS NULL",
        (user.id,),
    )
