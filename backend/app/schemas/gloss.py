"""Gloss registry entry/document schemas (mirrors vocabulary/schema.json)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from app.schemas.landmark_stream import StrictModel

MappingStatus = Literal["draft", "pending_review", "approved", "deprecated"]
ReviewStatus = Literal["unreviewed", "in_review", "approved", "rejected"]

REGISTRY_SCHEMA_VERSION = "1.0"

GlossId = Annotated[str, Field(min_length=1, max_length=64)]


def _validate_gloss_ids(values: list[str]) -> list[str]:
    for value in values:
        if not value or len(value) > 64:
            raise ValueError("gloss ids must be 1..64 characters")
        if value.strip() != value or any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError("gloss ids must not contain control or surrounding whitespace")
    return values


class ReviewerInfo(StrictModel):
    name: str | None = None
    role: str | None = None
    reviewed_at: str | None = None


class CaptionAlternative(StrictModel):
    thai_caption: str
    english_caption: str
    context: str | None = None


class CaptionFields(StrictModel):
    """Reviewed language fields shared by gloss and phrase mappings."""

    display_name: str = Field(min_length=1, max_length=128)
    thai_caption: str | None = None
    english_caption: str | None = None
    usage_note: str | None = None
    mapping_status: MappingStatus
    review_status: ReviewStatus
    vocabulary_version: str = Field(min_length=1, max_length=32)
    source_reference: str | None = None
    reviewer: ReviewerInfo = Field(default_factory=ReviewerInfo)
    alternatives: list[CaptionAlternative] = Field(default_factory=list)


class GlossEntry(CaptionFields):
    """One gloss -> Thai/English mapping with its review state."""

    gloss_id: GlossId

    @field_validator("gloss_id")
    @classmethod
    def _valid_gloss_id(cls, value: str) -> str:
        return _validate_gloss_ids([value])[0]


class PhraseMappingEntry(CaptionFields):
    """One ordered gloss sequence -> reviewed phrase mapping.

    This is an explicit, approved phrase-level resource, not generated grammar
    or sentence translation. The production registry has no phrase mappings.
    """

    phrase_id: GlossId
    gloss_sequence: list[GlossId] = Field(min_length=2, max_length=32)

    @field_validator("phrase_id")
    @classmethod
    def _valid_phrase_id(cls, value: str) -> str:
        return _validate_gloss_ids([value])[0]

    @field_validator("gloss_sequence")
    @classmethod
    def _valid_sequence(cls, value: list[str]) -> list[str]:
        return _validate_gloss_ids(value)


class GlossRegistryDocument(StrictModel):
    schema_version: Literal["1.0"]
    vocabulary_version: str = Field(min_length=1, max_length=32)
    notice: str | None = None
    entries: list[GlossEntry]
    phrase_mappings: list[PhraseMappingEntry] = Field(default_factory=list)


class GlossRegistryMetadata(StrictModel):
    schema_version: Literal["1.0"]
    vocabulary_version: str = Field(min_length=1, max_length=32)
    description: str
    review_policy: str
    provenance: str
    created_at: str
    entry_count: int = Field(ge=0)
    phrase_mapping_count: int = Field(default=0, ge=0)
