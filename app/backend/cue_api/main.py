"""Application factory.

    uvicorn cue_api.main:app --reload

Interactive API reference: ``/api/docs`` (Swagger UI) and ``/api/openapi.json``.
"""

from __future__ import annotations

import json
import logging
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import __version__
from .config import Settings, get_settings
from .db import create_pool
from .errors import install_error_handlers
from .media import LocalMediaStore, MediaStore
from .routers import (
    account,
    assets,
    auth,
    billing,
    health,
    jobs,
    oauth,
    plans,
    projects,
    security,
    styles,
)
from .schemas import ErrorResponse
from .vault import Vault

log = logging.getLogger("cue.http")
log.setLevel(logging.INFO)
if not log.handlers:
    log.addHandler(logging.StreamHandler())
    log.propagate = False
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_CODES = (401, 402, 403, 404, 409, 413, 422, 429, 500, 501)
_ERRORS = {code: {"model": ErrorResponse} for code in _CODES}


def create_app(settings: Settings | None = None, store: MediaStore | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.vault = Vault(settings)  # refuses to start without a key
        app.state.pool.open()
        try:
            yield
        finally:
            app.state.pool.close()
            app.state.http.close()

    prefix = settings.api_prefix
    app = FastAPI(
        title="Cue API",
        version=__version__,
        summary="Accounts, keyframe uploads, generation jobs and results for the Cue studio.",
        lifespan=lifespan,
        docs_url=f"{prefix}/docs",
        redoc_url=None,
        openapi_url=f"{prefix}/openapi.json",
    )
    app.state.settings = settings
    app.state.pool = create_pool(settings)
    app.state.http = httpx.Client(timeout=15)
    app.state.store = store or LocalMediaStore(settings.media_root)

    install_error_handlers(app)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        """Reject cross-site writes and oversized bodies before they reach a handler."""
        if request.method not in _SAFE_METHODS:
            origin = request.headers.get("origin")
            if origin is not None and origin not in settings.allowed_origins:
                return JSONResponse(
                    {
                        "error": {
                            "code": "forbidden_origin",
                            "message": "This origin may not change data.",
                            "details": [],
                        }
                    },
                    status_code=403,
                )
            length = request.headers.get("content-length", "0")
            # Multipart framing adds a little to the file itself.
            project = request.url.path.startswith(f"{prefix}/projects/")
            allowed = settings.project_max_bytes if project else 0
            allowed += settings.upload_max_bytes + 64 * 1024
            if length.isdigit() and int(length) > allowed:
                return JSONResponse(
                    {
                        "error": {
                            "code": "payload_too_large",
                            "message": "The request body is too large.",
                            "details": [],
                        }
                    },
                    status_code=413,
                )
        started = time.perf_counter()
        response = await call_next(request)
        # Route template, not the path: no identifiers, query strings or addresses in the log.
        route = getattr(request.scope.get("route"), "path", "-")
        elapsed = round((time.perf_counter() - started) * 1000)
        fields = {"method": request.method, "route": route, "status": response.status_code}
        log.info(json.dumps(fields | {"ms": elapsed}))
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response

    for module in (
        auth,
        oauth,
        security,
        account,
        assets,
        projects,
        plans,
        styles,
        jobs,
        billing,
        health,
    ):
        app.include_router(module.router, prefix=prefix, responses=_ERRORS)
    return app


def __getattr__(name: str):
    """Build ``app`` lazily so importing this module needs no database settings."""
    if name == "app":
        return create_app()
    raise AttributeError(name)
