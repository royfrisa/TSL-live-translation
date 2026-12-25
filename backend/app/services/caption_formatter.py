"""Caption formatting stage of the caption pipeline.

Builds the standardized ``caption_update`` event from a validated gloss
sequence and a resolution. Complete and partial results are distinguished;
unavailable, unknown and review-required results never carry caption text.
Prediction metadata is copied, never regenerated, so every caption remains
traceable to the prediction that produced it.
"""

from __future__ import annotations

from app.schemas.caption import CaptionStatus, CaptionUpdate
from app.services.gloss_processor import GlossSequence
from app.services.translation_resolver import TranslationResolution

RESOLUTION_TO_STATUS: dict[str, CaptionStatus] = {
    "complete": "caption_ready",
    "partial": "partial_translation",
    "unknown": "unknown_gloss",
    "review_required": "review_required",
    "unavailable": "translation_unavailable",
}

USAGE_NOTE_JOINER = " · "


class CaptionFormatter:
    def format(
        self,
        sequence: GlossSequence,
        resolution: TranslationResolution,
    ) -> CaptionUpdate | None:
        if sequence.status != "ok":
            return None
        if not sequence.glosses:
            return None
        if resolution.mapping_version is None:
            return None

        status = RESOLUTION_TO_STATUS.get(resolution.status)
        if status is None:
            return None

        carries_text = status in ("caption_ready", "partial_translation")
        thai = resolution.thai_caption if carries_text else None
        english = resolution.english_caption if carries_text else None

        # A partial resolution must have at least one language to display;
        # otherwise it is not a partial caption.
        if status == "partial_translation" and not thai and not english:
            status = "translation_unavailable"

        usage_note = (
            USAGE_NOTE_JOINER.join(resolution.usage_notes)
            if carries_text and resolution.usage_notes
            else None
        )
        multiple = len(sequence.glosses) > 1
        return CaptionUpdate(
            stream_id=sequence.stream_id,
            window_id=sequence.window_id,
            gloss_id=None if multiple else sequence.glosses[0],
            gloss_sequence=list(sequence.glosses),
            thai_caption=thai,
            english_caption=english,
            caption_status=status,
            vocabulary_version=resolution.mapping_version,
            model_version=sequence.model_version,
            confidence=sequence.confidence,
            prediction_timestamp_ms=sequence.prediction_timestamp_ms,
            sequence_start=sequence.sequence_start,
            sequence_end=sequence.sequence_end,
            is_mock=sequence.is_mock,
            usage_note=usage_note,
        )
