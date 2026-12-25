"""Gloss registry entry/document schemas (mirrors vocabulary/schema.json).

Step 10 governance adds an explicit review/approval workflow on top of the
Step 9 registry. An entry or phrase mapping is eligible for production captions
only when it is ``published`` with recorded TSL linguistic review, Thai/English
translation review, and approver authorization. Passing schema validation alone
never makes an entry production-ready.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from app.schemas.landmark_stream import StrictModel

MappingStatus = Literal["draft", "pending_review", "approved", "deprecated"]
ReviewStatus = Literal["unreviewed", "in_review", "approved", "rejected"]
WorkflowStatus = Literal[
    "proposed",
    "linguistic_review",
    "translation_review",
    "approved",
    "published",
    "rejected",
    "needs_revision",
    "deprecated",
    "withdrawn",
]
ReviewRole = Literal["tsl_reviewer", "translation_reviewer"]

REGISTRY_SCHEMA_VERSION = "1.0"

GlossId = Annotated[str, Field(min_length=1, max_length=64)]


def _validate_gloss_ids(values: list[str]) -> list[str]:
    for value in values:
        if not value or len(value) > 64:
            raise ValueError("gloss ids must be 1..64 characters")
        if value.strip() != value or any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError("gloss ids must not contain control or surrounding whitespace")
    return values


def _non_empty(value: str | None) -> bool:
    return isinstance(value, str) and bool(value.strip())


class ReviewerInfo(StrictModel):
    """Legacy descriptive reviewer metadata (not sufficient for governance)."""

    name: str | None = None
    role: str | None = None
    reviewed_at: str | None = None


class GovernanceReview(StrictModel):
    """Recorded human review for one governance stage."""

    reviewer_id: str = Field(min_length=1, max_length=128)
    role: ReviewRole
    qualification: str = Field(min_length=1, max_length=256)
    reviewed_at: str = Field(min_length=1, max_length=32)
    decision: Literal["approved", "changes_requested", "rejected"]
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("reviewer_id", "qualification", "reviewed_at")
    @classmethod
    def _non_blank_fields(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("review fields must not be blank")
        return value


class GovernanceApproval(StrictModel):
    """Final approver authorization recorded before publication."""

    approver_id: str = Field(min_length=1, max_length=128)
    role: Literal["approver"]
    approved_at: str = Field(min_length=1, max_length=32)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("approver_id", "approved_at")
    @classmethod
    def _non_blank_fields(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("approval fields must not be blank")
        return value


class SegmentationEvidence(StrictModel):
    """Reviewed segmentation/annotation evidence required for phrase publication.

    This references an approved segmentation annotation set; it never embeds
    raw video, landmarks, or identifiable signer data.
    """

    annotation_set_id: str = Field(min_length=1, max_length=64)
    annotation_schema_version: Literal["1.0"]
    review_status: Literal["approved"]
    reviewer_id: str = Field(min_length=1, max_length=128)
    reviewed_at: str = Field(min_length=1, max_length=32)

    @field_validator("annotation_set_id", "reviewer_id", "reviewed_at")
    @classmethod
    def _non_blank_fields(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("segmentation evidence fields must not be blank")
        return value


class CaptionAlternative(StrictModel):
    """Reviewed alternative or regional form (never merged into main caption)."""

    thai_caption: str = Field(min_length=1, max_length=2000)
    english_caption: str = Field(min_length=1, max_length=2000)
    context: str | None = Field(default=None, max_length=500)

    @field_validator("thai_caption", "english_caption")
    @classmethod
    def _non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("alternative captions must not be blank")
        return value


def _require_review(
    review: GovernanceReview | None,
    *,
    field: str,
    expected_role: ReviewRole,
) -> None:
    if review is None:
        raise ValueError(f"{field} is required for production-approved entries")
    if review.role != expected_role:
        raise ValueError(f"{field}.role must be {expected_role}")
    if review.decision != "approved":
        raise ValueError(f"{field}.decision must be approved for production publication")
    for label, value in (
        ("reviewer_id", review.reviewer_id),
        ("qualification", review.qualification),
        ("reviewed_at", review.reviewed_at),
    ):
        if not _non_empty(value):
            raise ValueError(f"{field}.{label} must not be empty")


class CaptionFields(StrictModel):
    """Reviewed language fields shared by gloss and phrase mappings."""

    display_name: str = Field(min_length=1, max_length=128)
    thai_caption: str | None = None
    english_caption: str | None = None
    usage_note: str | None = None
    # Definition or usage explanation; required before production publication.
    definition: str | None = Field(default=None, max_length=2000)
    mapping_status: MappingStatus
    review_status: ReviewStatus
    workflow_status: WorkflowStatus = "proposed"
    vocabulary_version: str = Field(min_length=1, max_length=32)
    source_reference: str | None = Field(default=None, max_length=512)
    reviewer: ReviewerInfo = Field(default_factory=ReviewerInfo)
    linguistic_review: GovernanceReview | None = None
    translation_review: GovernanceReview | None = None
    approval: GovernanceApproval | None = None
    status_reason: str | None = Field(default=None, max_length=2000)
    alternatives: list[CaptionAlternative] = Field(default_factory=list)

    @field_validator("display_name")
    @classmethod
    def _non_blank_display_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("display_name must not be blank")
        return value

    @model_validator(mode="after")
    def _validate_governance(self) -> "CaptionFields":
        if not _non_empty(self.source_reference):
            raise ValueError("source_reference (linguistic provenance) is required")

        if self.mapping_status == "approved" and self.workflow_status not in {
            "approved",
            "published",
        }:
            raise ValueError(
                "mapping_status approved requires workflow_status approved or published"
            )

        if (
            self.review_status == "approved"
            and self.workflow_status
            not in {"approved", "published", "deprecated"}
        ):
            raise ValueError(
                "review_status approved requires workflow_status approved, published, or deprecated"
            )

        if self.workflow_status == "approved" or self.workflow_status == "published":
            if self.mapping_status != "approved" or self.review_status != "approved":
                raise ValueError(
                    "production approval requires mapping_status=approved and review_status=approved"
                )
            for field_name in ("thai_caption", "english_caption", "definition"):
                if not _non_empty(getattr(self, field_name)):
                    raise ValueError(
                        f"{field_name} is required for production-approved entries"
                    )
            _require_review(
                self.linguistic_review, field="linguistic_review", expected_role="tsl_reviewer"
            )
            _require_review(
                self.translation_review,
                field="translation_review",
                expected_role="translation_reviewer",
            )
            if self.approval is None:
                raise ValueError("approval is required for production-approved entries")
            if not _non_empty(self.approval.approver_id) or not _non_empty(
                self.approval.approved_at
            ):
                raise ValueError("approval identity and approval date are required")

        if self.workflow_status == "deprecated" and self.mapping_status != "deprecated":
            raise ValueError("deprecated workflow requires mapping_status=deprecated")
        if self.workflow_status == "rejected" and self.review_status != "rejected":
            raise ValueError("rejected workflow requires review_status=rejected")
        if self.workflow_status in {
            "rejected",
            "needs_revision",
            "deprecated",
            "withdrawn",
        } and not _non_empty(self.status_reason):
            raise ValueError(f"status_reason is required for workflow_status={self.workflow_status}")
        return self


class GlossEntry(CaptionFields):
    """One gloss -> Thai/English mapping with its review state."""

    gloss_id: GlossId

    @field_validator("gloss_id")
    @classmethod
    def _valid_gloss_id(cls, value: str) -> str:
        return _validate_gloss_ids([value])[0]


class PhraseMappingEntry(CaptionFields):
    """One ordered gloss sequence -> reviewed phrase mapping.

    This is an explicit, reviewed phrase-level resource, not generated grammar
    or sentence translation. Publication additionally requires approved
    segmentation/annotation evidence; production sequence captions remain
    disabled by the caption service until a validated policy is enabled.
    """

    phrase_id: GlossId
    gloss_sequence: list[GlossId] = Field(min_length=2, max_length=32)
    segmentation_evidence: SegmentationEvidence | None = None

    @field_validator("phrase_id")
    @classmethod
    def _valid_phrase_id(cls, value: str) -> str:
        return _validate_gloss_ids([value])[0]

    @field_validator("gloss_sequence")
    @classmethod
    def _valid_sequence(cls, value: list[str]) -> list[str]:
        return _validate_gloss_ids(value)

    @model_validator(mode="after")
    def _validate_phrase_governance(self) -> "PhraseMappingEntry":
        if self.workflow_status in {"approved", "published"}:
            if self.segmentation_evidence is None:
                raise ValueError(
                    "segmentation_evidence with approved annotation review is required "
                    "for phrase mapping approval/publication"
                )
        return self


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
