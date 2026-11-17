"""Liveness and readiness probes."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from .. import __version__
from ..db import ping
from ..schemas import Health

router = APIRouter(tags=["health"])


@router.get("/health", response_model=Health)
def health(request: Request, response: Response):
    try:
        with request.app.state.pool.connection(timeout=2) as conn:
            database = ping(conn)
    except Exception:
        database = False
    media_store = request.app.state.store.writable()
    ok = database and media_store
    if not ok:
        response.status_code = 503
    return {
        "status": "ok" if ok else "degraded",
        "database": database,
        "media_store": media_store,
        "version": __version__,
    }
