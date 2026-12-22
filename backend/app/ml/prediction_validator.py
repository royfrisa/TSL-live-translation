"""Prediction payload validation.

The Pydantic event model enforces shape and status consistency; this module
adds protocol-level checks: no translation fields (out of scope), confidence
only where meaningful, and gloss ids restricted to a known vocabulary.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from app.schemas.prediction import SignPredictionEvent

TRANSLATION_FIELDS = frozenset({"thai_caption", "english_caption", "translation"})


class PredictionValidationError(ValueError):
    """Prediction payload violates the prediction protocol."""


def validate_prediction_payload(payload: dict[str, Any]) -> SignPredictionEvent:
    """Validate a raw prediction dict before it is sent to a client."""

    forbidden = TRANSLATION_FIELDS & payload.keys()
    if forbidden:
        raise PredictionValidationError(
            f"translation fields are not part of this protocol: {sorted(forbidden)}"
        )

    try:
        event = SignPredictionEvent.model_validate(payload)
    except ValueError as exc:
        raise PredictionValidationError("prediction event failed validation") from exc

    if event.confidence is not None and event.status not in ("recognized", "uncertain"):
        raise PredictionValidationError("confidence is only valid for recognized/uncertain")
    return event


def validate_gloss_id(gloss_id: str, vocabulary: Collection[str] | None) -> str:
    """Reject labels outside the model's declared vocabulary."""

    if not gloss_id.strip():
        raise PredictionValidationError("gloss_id must be non-empty")
    if vocabulary is not None and gloss_id not in vocabulary:
        raise PredictionValidationError("gloss_id is not part of the model vocabulary")
    return gloss_id
