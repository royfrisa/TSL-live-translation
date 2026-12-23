"""FastAPI application factory and ASGI entry point.

Run locally with:
    uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.config import Settings, get_settings
from app.errors import register_exception_handlers
from app.services.caption_service import CaptionService
from app.services.gloss_registry import GlossRegistry, GlossRegistryError, default_registry_path
from app.services.inference_service import InferenceService
from app.services.model_registry import ModelRegistry
from app.services.preprocessing_service import (
    MockFeatureExtractor,
    PreprocessingService,
    SharedMlFeatureExtractor,
)

import logging

logger = logging.getLogger(__name__)

DESCRIPTION = "MVP scaffold. Sign recognition is not configured yet."


def build_preprocessing_service(settings: Settings) -> PreprocessingService:
    """Register available feature extractors.

    The shared ML extractor is only registered when ``ML_SRC_PATH`` is set, so
    inference can reuse the exact training preprocessing instead of a copy.
    """

    extractors = [MockFeatureExtractor()]
    if settings.ml_src_path:
        extractors.append(SharedMlFeatureExtractor(Path(settings.ml_src_path)))
    return PreprocessingService(extractors)


def build_caption_service(settings: Settings) -> CaptionService:
    """Load the gloss registry, failing soft with an explicit status."""

    path = Path(settings.gloss_registry_path) if settings.gloss_registry_path else default_registry_path()
    metadata_path = path.with_name("registry_metadata.json")
    try:
        registry = GlossRegistry.load(
            path, metadata_path=metadata_path if metadata_path.is_file() else None
        )
    except GlossRegistryError:
        logger.exception("Gloss registry could not be loaded; captions are disabled")
        return CaptionService(None, detail="registry_load_failed")
    return CaptionService(registry)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build an application instance from validated settings.

    Tests call this with custom settings; production uses the cached process
    settings via the module-level ``app``.
    """

    resolved = settings if settings is not None else get_settings()

    preprocessing = build_preprocessing_service(resolved)
    model_registry = ModelRegistry(resolved, preprocessing)
    caption_service = build_caption_service(resolved)
    inference_service = InferenceService(
        model_registry,
        preprocessing,
        window_frames=resolved.inference_window_frames,
        min_frames=resolved.inference_min_frames,
        max_buffer_frames=resolved.inference_max_buffer_frames,
        max_sessions=resolved.inference_max_sessions,
        session_ttl_seconds=resolved.inference_session_ttl_seconds,
        max_concurrent=resolved.inference_max_concurrent,
        max_workers=resolved.inference_max_workers,
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        # The model is loaded once for the process, never per frame.
        application.state.model_registry.initialize()
        try:
            yield
        finally:
            application.state.inference_service.close()
            application.state.model_registry.shutdown()

    application = FastAPI(
        title=resolved.api_title,
        version=resolved.api_version,
        description=DESCRIPTION,
        lifespan=lifespan,
    )
    application.state.settings = resolved
    application.state.preprocessing_service = preprocessing
    application.state.model_registry = model_registry
    application.state.inference_service = inference_service
    application.state.caption_service = caption_service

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
