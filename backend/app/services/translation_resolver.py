"""Language-resource resolution stage of the caption pipeline.

Resolves an ordered gloss sequence against the versioned gloss registry:
1. an exact approved phrase-level mapping, when one is registered, otherwise
2. the approved per-gloss mappings in sequence order.

The resolver never invents a translation. Missing, unreviewed, deprecated,
rejected or incomplete mappings produce explicit non-caption statuses. Mixed
sequences with at least one complete reviewed gloss produce an explicitly
``partial`` resolution that is never labelled complete.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.schemas.gloss import GlossEntry, PhraseMappingEntry
from app.services.gloss_registry import GlossRegistry

ResolutionStatus = Literal["complete", "partial", "unavailable", "review_required", "unknown"]
PartStatus = Literal["complete", "unavailable", "review_required", "unknown"]

GLOSS_CAPTION_JOINER = " · "
USAGE_NOTE_JOINER = " · "

ReviewStatusValue = str


@dataclass(frozen=True)
class ResolvedPart:
    gloss_id: str
    status: PartStatus
    thai_caption: str | None = None
    english_caption: str | None = None
    usage_note: str | None = None
    mapping_id: str | None = None


@dataclass(frozen=True)
class TranslationResolution:
    status: ResolutionStatus
    thai_caption: str | None
    english_caption: str | None
    parts: tuple[ResolvedPart, ...]
    mapping_ids: tuple[str, ...]
    mapping_version: str | None
    usage_notes: tuple[str, ...] = ()


def _evaluate(
    *,
    mapping_status: str,
    review_status: ReviewStatusValue,
    thai_caption: str | None,
    english_caption: str | None,
) -> PartStatus:
    if mapping_status == "deprecated":
        return "unavailable"
    if review_status == "rejected":
        return "unavailable"
    if mapping_status != "approved" or review_status in ("unreviewed", "in_review"):
        return "review_required"
    if not thai_caption or not english_caption:
        return "unavailable"
    return "complete"


def _resolution_from_entry(
    entry: GlossEntry,
    *,
    vocabulary_version: str,
) -> TranslationResolution:
    status = _evaluate(
        mapping_status=entry.mapping_status,
        review_status=entry.review_status,
        thai_caption=entry.thai_caption,
        english_caption=entry.english_caption,
    )
    part = ResolvedPart(
        gloss_id=entry.gloss_id,
        status=status,
        thai_caption=entry.thai_caption if status == "complete" else None,
        english_caption=entry.english_caption if status == "complete" else None,
        usage_note=entry.usage_note if status == "complete" else None,
        mapping_id=entry.gloss_id,
    )
    if status == "complete":
        return TranslationResolution(
            status="complete",
            thai_caption=entry.thai_caption,
            english_caption=entry.english_caption,
            parts=(part,),
            mapping_ids=(entry.gloss_id,),
            mapping_version=vocabulary_version,
            usage_notes=(entry.usage_note,) if entry.usage_note else (),
        )
    return TranslationResolution(
        status=status,
        thai_caption=None,
        english_caption=None,
        parts=(part,),
        mapping_ids=(entry.gloss_id,),
        mapping_version=vocabulary_version,
    )


def _resolution_from_phrase(
    phrase: PhraseMappingEntry,
    *,
    vocabulary_version: str,
) -> TranslationResolution:
    status = _evaluate(
        mapping_status=phrase.mapping_status,
        review_status=phrase.review_status,
        thai_caption=phrase.thai_caption,
        english_caption=phrase.english_caption,
    )
    mapping_id = f"phrase:{phrase.phrase_id}"
    part = ResolvedPart(
        gloss_id=" ".join(phrase.gloss_sequence),
        status=status,
        thai_caption=phrase.thai_caption if status == "complete" else None,
        english_caption=phrase.english_caption if status == "complete" else None,
        usage_note=phrase.usage_note if status == "complete" else None,
        mapping_id=mapping_id,
    )
    if status == "complete":
        return TranslationResolution(
            status="complete",
            thai_caption=phrase.thai_caption,
            english_caption=phrase.english_caption,
            parts=(part,),
            mapping_ids=(mapping_id,),
            mapping_version=vocabulary_version,
            usage_notes=(phrase.usage_note,) if phrase.usage_note else (),
        )
    return TranslationResolution(
        status=status,
        thai_caption=None,
        english_caption=None,
        parts=(part,),
        mapping_ids=(mapping_id,),
        mapping_version=vocabulary_version,
    )


class TranslationResolver:
    """Resolve glosses using registry data only (no grammar or generation)."""

    def __init__(self, registry: GlossRegistry | None) -> None:
        self._registry = registry

    def resolve(self, gloss_sequence: tuple[str, ...] | list[str]) -> TranslationResolution:
        sequence = tuple(gloss_sequence)
        registry = self._registry
        if registry is None or not sequence:
            return TranslationResolution(
                status="unavailable",
                thai_caption=None,
                english_caption=None,
                parts=(),
                mapping_ids=(),
                mapping_version=None if registry is None else registry.vocabulary_version,
            )

        # Phrase-level resource first: exact ordered gloss sequence match.
        phrase = registry.get_phrase(sequence)
        if phrase is not None:
            return _resolution_from_phrase(
                phrase, vocabulary_version=registry.vocabulary_version
            )

        parts: list[ResolvedPart] = []
        for gloss_id in sequence:
            entry = registry.get(gloss_id)
            if entry is None:
                parts.append(ResolvedPart(gloss_id=gloss_id, status="unknown"))
                continue
            status = _evaluate(
                mapping_status=entry.mapping_status,
                review_status=entry.review_status,
                thai_caption=entry.thai_caption,
                english_caption=entry.english_caption,
            )
            parts.append(
                ResolvedPart(
                    gloss_id=gloss_id,
                    status=status,
                    thai_caption=entry.thai_caption if status == "complete" else None,
                    english_caption=entry.english_caption if status == "complete" else None,
                    usage_note=entry.usage_note if status == "complete" else None,
                    mapping_id=gloss_id,
                )
            )

        complete = [part for part in parts if part.status == "complete"]
        if len(complete) == len(parts):
            return TranslationResolution(
                status="complete",
                thai_caption=GLOSS_CAPTION_JOINER.join(part.thai_caption or "" for part in parts),
                english_caption=GLOSS_CAPTION_JOINER.join(
                    part.english_caption or "" for part in parts
                ),
                parts=tuple(parts),
                mapping_ids=tuple(part.gloss_id for part in parts),
                mapping_version=registry.vocabulary_version,
                usage_notes=tuple(part.usage_note for part in parts if part.usage_note),
            )

        if complete:
            return TranslationResolution(
                status="partial",
                thai_caption=GLOSS_CAPTION_JOINER.join(
                    part.thai_caption or "" for part in complete
                ),
                english_caption=GLOSS_CAPTION_JOINER.join(
                    part.english_caption or "" for part in complete
                ),
                parts=tuple(parts),
                mapping_ids=tuple(part.gloss_id for part in complete),
                mapping_version=registry.vocabulary_version,
                usage_notes=tuple(part.usage_note for part in complete if part.usage_note),
            )

        statuses = {part.status for part in parts}
        if "review_required" in statuses:
            overall: ResolutionStatus = "review_required"
        elif "unavailable" in statuses:
            overall = "unavailable"
        else:
            overall = "unknown"
        return TranslationResolution(
            status=overall,
            thai_caption=None,
            english_caption=None,
            parts=tuple(parts),
            mapping_ids=tuple(part.gloss_id for part in parts if part.gloss_id),
            mapping_version=registry.vocabulary_version,
        )
