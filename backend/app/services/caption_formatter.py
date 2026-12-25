"""Caption formatting stage of the caption pipeline.

Builds the standardized ``caption_update`` event from a validated gloss
sequence and a resolution. Complete results are emitted as ``caption_ready``;
multi-gloss text is only emitted for a single complete exact phrase mapping
(defense in depth; the resolver additionally enforces the default-off sequence
gate). ``partial_translation`` remains part of the wire contract for backward
compatibility but the production resolver/formatter never emits per-gloss
concatenation or partial subsets as sequence captions. Unavailable, unknown and
review-required results never carry caption text. Prediction metadata is
copied, never regenerated, so every caption remains traceable to the
prediction that produced it.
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

        # Legacy status retained for wire compatibility only: never derive a
        # partial sequence caption from individual gloss subsets.
        if status == "partial_translation":
            status = "review_required"

        # Defense in depth: multi-gloss production text requires one exact,
        # complete phrase mapping rather than concatenated gloss captions.
        if status == "caption_ready" and len(sequence.glosses) > 1:
            parts = resolution.parts
            phrase_mapping = (
                len(parts) == 1
                and parts[0].status == "complete"
                and bool(parts[0].mapping_id)
                and (parts[0].mapping_id or "").startswith("phrase:")
            )
            if not phrase_mapping:
                status = "review_required"

        carries_text = status == "caption_ready"
        thai = resolution.thai_caption if carries_text else None
        english = resolution.english_caption if carries_text else None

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
