"""Model registry: owns the single configured adapter for the process.

Initialization is explicit (called from the app lifespan), never per frame.
Failures are contained: the API keeps serving with model status ``error`` and
landmark acknowledgements continue to work.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from app.config import Settings
from app.ml.model_adapter import (
    AdapterReadiness,
    ArtifactModelAdapter,
    MockModelAdapter,
    ModelAdapter,
)
from app.ml.model_loader import load_model_artifact
from app.schemas.prediction import ModelStatusResponse
from app.services.preprocessing_service import PreprocessingService

logger = logging.getLogger(__name__)


class ModelRegistry:
    def __init__(self, settings: Settings, preprocessing: PreprocessingService) -> None:
        self._settings = settings
        self._preprocessing = preprocessing
        self._adapter: ModelAdapter | None = None
        self._initialized = False
        self._error_detail: str | None = None

    def initialize(self) -> None:
        if self._initialized:
            return
        self._initialized = True

        provider = self._settings.inference_provider
        if provider == "none":
            return
        if provider == "mock":
            self._adapter = MockModelAdapter()
            return

        try:
            if not self._settings.model_artifact_dir:
                raise ValueError("MODEL_ARTIFACT_DIR is required for the artifact provider")
            loaded = load_model_artifact(
                Path(self._settings.model_artifact_dir),
                expected_model_version=self._settings.model_version_expected,
            )
            # Feature-schema compatibility is checked against the registered
            # extractor before the model is ever used.
            extractor = self._preprocessing.extractor_for(loaded.metadata.feature_schema_version)
            if loaded.metadata.input_dimension != extractor.spec.dimension:
                raise ValueError("model input dimension does not match the feature schema")
            if tuple(loaded.metadata.required_features) != extractor.spec.names:
                raise ValueError("model required features do not match the feature schema")
            self._adapter = ArtifactModelAdapter(loaded)
        except Exception:
            self._error_detail = "artifact_error"
            logger.exception("Recognition model initialization failed")

    def get_adapter(self) -> ModelAdapter | None:
        return self._adapter

    def status(self) -> ModelStatusResponse:
        provider = self._settings.inference_provider
        if self._adapter is None:
            return ModelStatusResponse(
                provider=provider,
                status="error" if self._error_detail else "not_configured",
                detail=self._error_detail,
            )
        readiness: AdapterReadiness = self._adapter.readiness()
        return ModelStatusResponse(
            provider=provider,
            status="ready" if readiness.status == "ready" else "error",
            model_id=self._adapter.model_id,
            model_version=self._adapter.model_version,
            feature_schema_version=self._adapter.feature_schema_version,
            is_mock=self._adapter.is_mock,
            detail=readiness.detail,
        )

    def metrics(self) -> dict[str, Any]:
        return {"adapter_configured": self._adapter is not None}

    def shutdown(self) -> None:
        if self._adapter is not None:
            self._adapter.close()
            self._adapter = None
