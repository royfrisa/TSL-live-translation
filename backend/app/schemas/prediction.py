"""Sign-prediction event and model-status schemas.

Prediction events are separate from frame acknowledgements: an ack only means
the frame was received. These events carry no Thai/English translation yet.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from app.schemas.landmark_stream import StrictModel

PredictionStatus = Literal[
    "recognized",
    "uncertain",
    "no_sign_detected",
    "model_not_configured",
    "invalid_input",
]

PREDICTION_SCHEMA_VERSION = "1.0"


class SignPredictionEvent(StrictModel):
    """Server -> client: the result of one recognized landmark window."""

    schema_version: Literal["1.0"] = PREDICTION_SCHEMA_VERSION
    type: Literal["sign_prediction"] = "sign_prediction"
    stream_id: str
    window_id: int = Field(ge=0)
    sequence_start: int = Field(ge=0)
    sequence_end: int = Field(ge=0)
    status: PredictionStatus
    gloss_id: str | None = Field(default=None, max_length=64)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    model_version: str | None = Field(default=None, max_length=64)
    latency_ms: float | None = Field(default=None, ge=0.0)
    # True when the prediction comes from the mock provider: never real recognition.
    is_mock: bool = False

    @model_validator(mode="after")
    def _consistent_status(self) -> "SignPredictionEvent":
        if self.sequence_end < self.sequence_start:
            raise ValueError("sequence_end must be >= sequence_start")
        if self.status in ("recognized", "uncertain"):
            if not self.gloss_id:
                raise ValueError(f"status {self.status} requires a gloss_id")
        elif self.gloss_id is not None:
            raise ValueError(f"status {self.status} must not include a gloss_id")
        return self


class ModelStatusResponse(StrictModel):
    """Readiness of the configured recognition provider (no model weights)."""

    provider: Literal["none", "mock", "artifact"]
    status: Literal["not_configured", "ready", "error"]
    model_id: str | None = None
    model_version: str | None = None
    feature_schema_version: str | None = None
    is_mock: bool = False
    detail: str | None = None
