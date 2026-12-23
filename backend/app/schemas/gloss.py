"""Gloss registry entry/document schemas (mirrors vocabulary/schema.json)."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.landmark_stream import StrictModel

MappingStatus = Literal["draft", "pending_review", "approved", "deprecated"]
ReviewStatus = Literal["unreviewed", "in_review", "approved", "rejected"]

REGISTRY_SCHEMA_VERSION = "1.0"


class ReviewerInfo(StrictModel):
    name: str | None = None
    role: str | None = None
    reviewed_at: str | None = None


class CaptionAlternative(StrictModel):
    thai_caption: str
    english_caption: str
    context: str | None = None


class GlossEntry(StrictModel):
    """One gloss -> Thai/English mapping with its review state."""

    gloss_id: str = Field(min_length=1, max_length=64)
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


class GlossRegistryDocument(StrictModel):
    schema_version: Literal["1.0"]
    vocabulary_version: str = Field(min_length=1, max_length=32)
    notice: str | None = None
    entries: list[GlossEntry]


class GlossRegistryMetadata(StrictModel):
    schema_version: Literal["1.0"]
    vocabulary_version: str = Field(min_length=1, max_length=32)
    description: str
    review_policy: str
    provenance: str
    created_at: str
    entry_count: int = Field(ge=0)
