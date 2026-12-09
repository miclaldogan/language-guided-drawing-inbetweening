"""Picture styles: the list, one free try for a visitor and styled pictures for members.

Styling runs in the request: the current styles are CPU filters that take well under a second
for a picture (``stylization/presets.py``). A learned style will move to the worker queue.
"""

from __future__ import annotations

import hashlib
from typing import Annotated

import cv2
import numpy as np
from fastapi import APIRouter, File, Form, Request, Response, UploadFile

from language_guided_drawing_inbetweening.stylization.presets import STYLES, stylize, watermark

from .. import credits, queries
from ..deps import ConnDep, SettingsDep, StoreDep, UserDep, client_ip
from ..errors import ApiError
from ..images import prepare_drawing
from ..limits import limit
from ..media import new_storage_key
from ..schemas import AssetOut, StyleId, StyleOut

router = APIRouter(prefix="/styles", tags=["styles"])
GUEST_COOKIE = "cue_guest_used"


def _decode(data: bytes, max_side: int) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ApiError(422, "unreadable_image", "The picture could not be read.")
    scale = max_side / max(image.shape[:2])
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return image


@router.get("", response_model=list[StyleOut])
def list_styles():
    return [{"id": s.id, "label": s.label, "note": s.note} for s in STYLES]


@router.post(
    "/try",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}, "description": "The styled picture."}},
)
def guest_try(
    request: Request,
    style: Annotated[StyleId, Form()],
    file: Annotated[UploadFile, File()],
    conn: ConnDep,
    settings: SettingsDep,
):
    """One styled picture without an account, marked "Cue". More needs an account."""
    used = request.cookies.get(GUEST_COOKIE) == "1"
    if used or settings.guest_pictures == 0:
        raise ApiError(429, "guest_try_used", "Your free try is used. Create an account to go on.")
    data, _ = prepare_drawing(file.file.read(settings.upload_max_bytes + 1), settings)
    image = _decode(data, settings.guest_max_side)
    try:
        limit(conn, "guest-try", client_ip(request), settings.guest_pictures,
              settings.guest_window_days * 86400)  # fmt: skip
    except ApiError as exc:
        raise ApiError(
            429, "guest_try_used", "Your free try is used. Create an account to go on."
        ) from exc
    out = watermark(stylize(image, style))
    body = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()
    response = Response(body, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
    response.set_cookie(
        GUEST_COOKIE, "1", max_age=settings.guest_window_days * 86400, httponly=True,
        secure=settings.cookie_secure, samesite=settings.cookie_samesite,
    )  # fmt: skip
    return response


@router.post("/pictures", status_code=201, response_model=AssetOut)
def style_picture(
    style: Annotated[StyleId, Form()],
    file: Annotated[UploadFile, File()],
    user: UserDep,
    conn: ConnDep,
    store: StoreDep,
    settings: SettingsDep,
    title: Annotated[str | None, Form(min_length=1, max_length=120)] = None,
):
    """Style a picture and keep it in the member's drawings, ready to use as a keyframe."""
    data, _ = prepare_drawing(file.file.read(settings.upload_max_bytes + 1), settings)
    image = stylize(_decode(data, settings.upload_max_side), style)
    out = cv2.imencode(".png", image)[1].tobytes()
    key = new_storage_key("image/png")
    store.put(key, out)  # file first, row second
    try:
        with conn.transaction():
            credits.spend(conn, user.id, settings.picture_cost, "picture")
            return conn.execute(
                queries.INSERT_ASSET,
                (user.id, "start_drawing", key, "image/png", len(out), image.shape[1],
                 image.shape[0], hashlib.sha256(out).hexdigest(), title),
            ).fetchone()  # fmt: skip
    except Exception:
        store.delete(key)
        raise
