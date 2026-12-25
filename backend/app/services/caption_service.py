"""Bilingual caption service.

Pipeline facade: ``SignPrediction -> GlossProcessor -> TranslationResolver ->
CaptionFormatter -> CaptionUpdate``. It never invents translations, never uses
an LLM, and never converts an uncertain prediction into an authoritative
statement. Only reviewed registry mappings produce caption text.
"""

from __future__ import annotations

from typing import Sequence

from app.schemas.caption import CaptionStatusResponse, CaptionUpdate
from app.schemas.prediction import SignPredictionEvent
from app.services.caption_formatter import CaptionFormatter
from app.services.gloss_processor import RECOGNITION_STATUSES, GlossProcessor
from app.services.gloss_registry import GlossRegistry
from app.services.translation_resolver import TranslationResolver

__all__ = ["CaptionService", "RECOGNITION_STATUSES"]


class CaptionService:
    def __init__(
        self,
        registry: GlossRegistry | None,
        *,
        detail: str | None = None,
        processor: GlossProcessor | None = None,
        resolver: TranslationResolver | None = None,
        formatter: CaptionFormatter | None = None,
        enable_sequence_captions: bool = False,
    ) -> None:
        self._registry = registry
        self._detail = detail
        self._processor = processor or GlossProcessor()
        self._resolver = resolver or TranslationResolver(
            registry,
            enable_sequence_captions=enable_sequence_captions,
        )
        self._formatter = formatter or CaptionFormatter()

    @property
    def registry(self) -> GlossRegistry | None:
        return self._registry

    @property
    def processor(self) -> GlossProcessor:
        return self._processor

    def status(self) -> CaptionStatusResponse:
        if self._registry is None:
            return CaptionStatusResponse(
                registry_loaded=False,
                entry_count=0,
                approved_entry_count=0,
                phrase_mapping_count=0,
                detail=self._detail or "registry_not_loaded",
            )
        return CaptionStatusResponse(
            registry_loaded=True,
            vocabulary_version=self._registry.vocabulary_version,
            entry_count=self._registry.entry_count,
            approved_entry_count=self._registry.approved_entry_count,
            phrase_mapping_count=self._registry.phrase_mapping_count,
        )

    def caption_for(
        self,
        prediction: SignPredictionEvent,
        *,
        prediction_timestamp_ms: int | None = None,
    ) -> CaptionUpdate | None:
        """Map a validated prediction to a caption event, or None.

        - Non-recognition predictions (no sign / model missing / invalid) produce
          no caption event.
        - Empty or malformed gloss sequences produce no caption event.
        - Without a loaded registry no caption event is produced (the status
          endpoint reports why).
        - Duplicate predictions are handled by the emission layer; this method
          is deterministic and side-effect free.
        """

        if self._registry is None:
            return None
        sequence = self._processor.from_prediction(
            prediction, prediction_timestamp_ms=prediction_timestamp_ms
        )
        if sequence.status != "ok":
            return None
        resolution = self._resolver.resolve(sequence.glosses)
        return self._formatter.format(sequence, resolution)

    def caption_for_sequence(
        self,
        glosses: Sequence[object],
        *,
        stream_id: str,
        window_id: int,
        sequence_start: int | None = None,
        sequence_end: int | None = None,
        prediction_timestamp_ms: int | None = None,
        model_version: str | None = None,
        confidence: float | None = None,
        latency_ms: float | None = None,
        is_mock: bool = False,
        recognition_status: str = "recognized",
    ) -> CaptionUpdate | None:
        """Future sequence-aware entry point; uses the same pipeline."""

        if self._registry is None:
            return None
        sequence = self._processor.process_sequence(
            glosses,
            stream_id=stream_id,
            window_id=window_id,
            sequence_start=sequence_start,
            sequence_end=sequence_end,
            model_version=model_version,
            confidence=confidence,
            latency_ms=latency_ms,
            prediction_timestamp_ms=prediction_timestamp_ms,
            is_mock=is_mock,
            recognition_status=recognition_status,
        )
        if sequence.status != "ok":
            return None
        resolution = self._resolver.resolve(sequence.glosses)
        return self._formatter.format(sequence, resolution)
