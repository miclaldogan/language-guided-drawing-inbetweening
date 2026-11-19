"""Application factory.

    uvicorn cue_api.main:app --reload

Interactive API reference: ``/api/docs`` (Swagger UI) and ``/api/openapi.json``.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import __version__
from .config import Settings, get_settings
from .db import create_pool
from .errors import install_error_handlers
from .media import LocalMediaStore, MediaStore
from .routers import assets, auth, health, jobs, plans
from .schemas import ErrorResponse

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_ERRORS = {code: {"model": ErrorResponse} for code in (401, 404, 409, 413, 422, 429, 500, 501)}


def create_app(settings: Settings | None = None, store: MediaStore | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.pool.open()
        try:
            yield
        finally:
            app.state.pool.close()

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
            if length.isdigit() and int(length) > settings.upload_max_bytes + 64 * 1024:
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
        return await call_next(request)

    for module in (auth, assets, plans, jobs, health):
        app.include_router(module.router, prefix=prefix, responses=_ERRORS)
    return app


def __getattr__(name: str):
    """Build ``app`` lazily so importing this module needs no database settings."""
    if name == "app":
        return create_app()
    raise AttributeError(name)
