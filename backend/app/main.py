"""FastAPI application factory and ASGI entry point.

Run locally with:
    uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.config import Settings, get_settings
from app.errors import register_exception_handlers

DESCRIPTION = "MVP scaffold. Sign recognition is not configured yet."


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build an application instance from validated settings.

    Tests call this with custom settings; production uses the cached process
    settings via the module-level ``app``.
    """

    resolved = settings if settings is not None else get_settings()

    application = FastAPI(
        title=resolved.api_title,
        version=resolved.api_version,
        description=DESCRIPTION,
    )
    application.state.settings = resolved

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins,
        allow_credentials=resolved.cors_allow_credentials,
        allow_methods=resolved.cors_allow_methods,
        allow_headers=["*"],
    )

    register_exception_handlers(application)
    application.include_router(api_router)
    return application


app = create_app()
