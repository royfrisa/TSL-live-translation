"""Bilingual caption service.

Turns a validated ``sign_prediction`` into a ``caption_update`` using only the
reviewed gloss registry. It never invents translations and never converts an
uncertain prediction into an authoritative statement.
"""

from __future__ import annotations

from app.schemas.caption import CaptionStatusResponse, CaptionUpdate
from app.schemas.prediction import SignPredictionEvent
from app.services.gloss_registry import GlossRegistry

RECOGNITION_STATUSES = ("recognized", "uncertain")


class CaptionService:
    def __init__(self, registry: GlossRegistry | None, *, detail: str | None = None) -> None:
        self._registry = registry
        self._detail = detail

    @property
    def registry(self) -> GlossRegistry | None:
        return self._registry

    def status(self) -> CaptionStatusResponse:
        if self._registry is None:
            return CaptionStatusResponse(
                registry_loaded=False,
                entry_count=0,
                approved_entry_count=0,
                detail=self._detail or "registry_not_loaded",
            )
        return CaptionStatusResponse(
            registry_loaded=True,
            vocabulary_version=self._registry.vocabulary_version,
            entry_count=self._registry.entry_count,
            approved_entry_count=self._registry.approved_entry_count,
        )

    def caption_for(
        self,
        prediction: SignPredictionEvent,
        *,
        prediction_timestamp_ms: int | None = None,
    ) -> CaptionUpdate | None:
        """Map a prediction to a caption event, or None when no caption applies.

        - Non-recognition predictions (no sign / model missing / invalid) produce
          no caption event.
        - Without a loaded registry no caption event is produced (the status
          endpoint reports why).
        """

        if prediction.status not in RECOGNITION_STATUSES:
            return None
        if self._registry is None or prediction.gloss_id is None:
            return None

        entry = self._registry.get(prediction.gloss_id)
        common = {
            "stream_id": prediction.stream_id,
            "window_id": prediction.window_id,
            "gloss_id": prediction.gloss_id,
            "vocabulary_version": self._registry.vocabulary_version,
            "model_version": prediction.model_version,
            "confidence": prediction.confidence,
            "prediction_timestamp_ms": prediction_timestamp_ms,
            "is_mock": prediction.is_mock,
        }

        if entry is None:
            return CaptionUpdate(caption_status="unknown_gloss", **common)

        if entry.mapping_status == "deprecated":
            return CaptionUpdate(caption_status="translation_unavailable", **common)

        if entry.mapping_status != "approved" or entry.review_status in (
            "unreviewed",
            "in_review",
        ):
            return CaptionUpdate(caption_status="review_required", **common)

        if entry.review_status == "rejected":
            return CaptionUpdate(caption_status="translation_unavailable", **common)

        if not entry.thai_caption or not entry.english_caption:
            return CaptionUpdate(caption_status="translation_unavailable", **common)

        return CaptionUpdate(
            caption_status="caption_ready",
            thai_caption=entry.thai_caption,
            english_caption=entry.english_caption,
            usage_note=entry.usage_note,
            **common,
        )
