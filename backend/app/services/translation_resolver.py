"""Language-resource resolution stage of the caption pipeline.

Resolves an ordered gloss sequence against the versioned gloss registry under
the Step 10 production caption restrictions:

- A single gloss resolves through its fully governed, published entry.
- A multi-gloss sequence never concatenates per-gloss captions into a sentence.
  It can produce sequence text only from an exact published phrase mapping that
  carries approved TSL/translation reviews, approver authorization, and approved
  segmentation evidence, and only when the deployment has explicitly opted into
  sequence captions (disabled by default).
- Missing, unreviewed, deprecated, rejected, withdrawn, unapproved or incomplete
  mappings produce explicit non-caption statuses. ``partial`` is retained as a
  legacy resolution value for wire-schema compatibility but is never emitted
  from per-gloss concatenation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.schemas.gloss import GlossEntry, PhraseMappingEntry
from app.services.gloss_registry import GlossRegistry

ResolutionStatus = Literal["complete", "partial", "unavailable", "review_required", "unknown"]
PartStatus = Literal["complete", "unavailable", "review_required", "unknown"]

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
    workflow_status: str,
    thai_caption: str | None,
    english_caption: str | None,
) -> PartStatus:
    if mapping_status == "deprecated" or workflow_status in {
        "deprecated",
        "withdrawn",
        "rejected",
    }:
        return "unavailable"
    if review_status == "rejected":
        return "unavailable"
    if not thai_caption or not english_caption:
        return "unavailable"
    # Only fully governed, published resources produce production captions.
    if (
        mapping_status != "approved"
        or review_status != "approved"
        or workflow_status != "published"
    ):
        return "review_required"
    return "complete"


def _segmentation_evidence_approved(phrase: PhraseMappingEntry) -> bool:
    """Approved segmentation/annotation evidence is required for phrase captions."""

    evidence = phrase.segmentation_evidence
    if evidence is None:
        return False
    return (
        evidence.review_status == "approved"
        and evidence.annotation_schema_version == "1.0"
        and bool(evidence.annotation_set_id.strip())
        and bool(evidence.reviewer_id.strip())
        and bool(evidence.reviewed_at.strip())
    )


class TranslationResolver:
    """Resolve glosses using registry data only (no grammar or generation).

    ``enable_sequence_captions`` is a deliberate, default-off release gate for
    sequence-level production captions. Production wiring never enables it until
    reviewed phrase mappings, validated segmentation annotations, and human
    approval exist.
    """

    def __init__(
        self,
        registry: GlossRegistry | None,
        *,
        enable_sequence_captions: bool = False,
    ) -> None:
        self._registry = registry
        self._enable_sequence_captions = enable_sequence_captions

    @property
    def sequence_captions_enabled(self) -> bool:
        return self._enable_sequence_captions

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

        if len(sequence) == 1:
            return self._resolve_single(registry, sequence[0])

        # Multi-gloss sequences: an exact phrase mapping is the only resource
        # that may produce sequence-level text.
        phrase = registry.get_phrase(sequence)
        if phrase is not None:
            return self._resolve_phrase(registry, phrase)

        parts: list[ResolvedPart] = []
        for gloss_id in sequence:
            entry = registry.get(gloss_id)
            if entry is None:
                parts.append(ResolvedPart(gloss_id=gloss_id, status="unknown"))
                continue
            status = _evaluate(
                mapping_status=entry.mapping_status,
                review_status=entry.review_status,
                workflow_status=entry.workflow_status,
                thai_caption=entry.thai_caption,
                english_caption=entry.english_caption,
            )
            # Per-gloss captions are not copied into a multi-gloss result:
            # concatenated gloss translations are not an approved phrase.
            parts.append(ResolvedPart(gloss_id=gloss_id, status=status, mapping_id=gloss_id))

        statuses = {part.status for part in parts}
        if "unknown" in statuses:
            overall: ResolutionStatus = "unknown"
        elif "unavailable" in statuses:
            overall = "unavailable"
        else:
            # Includes all-published glosses without an exact approved phrase
            # mapping and segment-level publication policy.
            overall = "review_required"
        return TranslationResolution(
            status=overall,
            thai_caption=None,
            english_caption=None,
            parts=tuple(parts),
            mapping_ids=tuple(part.gloss_id for part in parts),
            mapping_version=registry.vocabulary_version,
        )

    def _resolve_single(
        self, registry: GlossRegistry, gloss_id: str
    ) -> TranslationResolution:
        entry: GlossEntry | None = registry.get(gloss_id)
        if entry is None:
            part = ResolvedPart(gloss_id=gloss_id, status="unknown")
            return TranslationResolution(
                status="unknown",
                thai_caption=None,
                english_caption=None,
                parts=(part,),
                mapping_ids=(gloss_id,),
                mapping_version=registry.vocabulary_version,
            )

        status = _evaluate(
            mapping_status=entry.mapping_status,
            review_status=entry.review_status,
            workflow_status=entry.workflow_status,
            thai_caption=entry.thai_caption,
            english_caption=entry.english_caption,
        )
        part = ResolvedPart(
            gloss_id=gloss_id,
            status=status,
            thai_caption=entry.thai_caption if status == "complete" else None,
            english_caption=entry.english_caption if status == "complete" else None,
            usage_note=entry.usage_note if status == "complete" else None,
            mapping_id=gloss_id,
        )
        if status == "complete":
            return TranslationResolution(
                status="complete",
                thai_caption=entry.thai_caption,
                english_caption=entry.english_caption,
                parts=(part,),
                mapping_ids=(gloss_id,),
                mapping_version=registry.vocabulary_version,
                usage_notes=(entry.usage_note,) if entry.usage_note else (),
            )
        return TranslationResolution(
            status=status,
            thai_caption=None,
            english_caption=None,
            parts=(part,),
            mapping_ids=(gloss_id,),
            mapping_version=registry.vocabulary_version,
        )

    def _resolve_phrase(
        self, registry: GlossRegistry, phrase: PhraseMappingEntry
    ) -> TranslationResolution:
        mapping_id = f"phrase:{phrase.phrase_id}"
        sequence_label = " ".join(phrase.gloss_sequence)
        status = _evaluate(
            mapping_status=phrase.mapping_status,
            review_status=phrase.review_status,
            workflow_status=phrase.workflow_status,
            thai_caption=phrase.thai_caption,
            english_caption=phrase.english_caption,
        )

        if status != "complete":
            part = ResolvedPart(
                gloss_id=sequence_label,
                status=status,
                mapping_id=mapping_id,
            )
            return TranslationResolution(
                status=status,
                thai_caption=None,
                english_caption=None,
                parts=(part,),
                mapping_ids=(mapping_id,),
                mapping_version=registry.vocabulary_version,
            )

        # A published phrase mapping still needs approved segmentation/annotation
        # evidence and the explicit sequence publication gate before any text is
        # exposed. Both failure modes stay explicit non-caption statuses.
        if not _segmentation_evidence_approved(phrase) or not self._enable_sequence_captions:
            part = ResolvedPart(
                gloss_id=sequence_label,
                status="review_required",
                mapping_id=mapping_id,
            )
            return TranslationResolution(
                status="review_required",
                thai_caption=None,
                english_caption=None,
                parts=(part,),
                mapping_ids=(mapping_id,),
                mapping_version=registry.vocabulary_version,
            )

        part = ResolvedPart(
            gloss_id=sequence_label,
            status="complete",
            thai_caption=phrase.thai_caption,
            english_caption=phrase.english_caption,
            usage_note=phrase.usage_note,
            mapping_id=mapping_id,
        )
        return TranslationResolution(
            status="complete",
            thai_caption=phrase.thai_caption,
            english_caption=phrase.english_caption,
            parts=(part,),
            mapping_ids=(mapping_id,),
            mapping_version=registry.vocabulary_version,
            usage_notes=(phrase.usage_note,) if phrase.usage_note else (),
        )
