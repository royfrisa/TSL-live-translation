# Vocabulary Governance

Human approval, provenance, and lifecycle rules for the TSL gloss registry. This document defines how a gloss or phrase mapping becomes production vocabulary. It is a governance and schema contract, **not** a source of real TSL vocabulary.

**Current state:** the production registry (`vocabulary/gloss_registry.json`) is empty (`entry_count: 0`, `phrase_mapping_count: 0`). No real vocabularies, translations, reviewers, or approvals exist. Synthetic fixtures in `tests/` are placeholders only and must never be promoted to production.

**Strict rule:** passing schema validation never approves an entry. An automated validator can reject malformed, incomplete, or inconsistent records; only recorded human linguistic review, Thai/English translation review, and approver authorization make a resource production-eligible.

## Roles

| Role | Responsibility | Required record |
|---|---|---|
| Contributor | Proposes a gloss or phrase mapping with provenance, references, and a structured template | Proposal using the templates in `vocabulary/templates/` |
| TSL Reviewer | Qualified TSL signer/interpreter/linguist verifies the sign–gloss relationship, definition, usage, and regional/alternative forms | `linguistic_review` with `reviewer_id`, `role: "tsl_reviewer"`, `qualification`, `reviewed_at`, `decision` |
| Thai/English Translation Reviewer | Qualified translator verifies Thai and English captions and alternatives | `translation_review` with `reviewer_id`, `role: "translation_reviewer"`, `qualification`, `reviewed_at`, `decision` |
| Approver | Authorizes publication after both reviews | `approval` with `approver_id`, `role: "approver"`, `approved_at` |
| Maintainer | Runs automated checks, verifies records and annotation evidence, updates versions/metadata, and merges publication changes | Registry diff, version bump, metadata counts, validation output |

Reviewer/approver identifiers may be organization-assigned pseudonymous IDs. Record only the identity/qualification/role information needed for audit; do not add unnecessary personal data. Reviewers must be qualified for the regional/linguistic variant they review, and conflicts of interest must be disclosed outside the public registry fields.

## Lifecycle

```text
Proposed ─► Linguistic Review ─► Translation Review ─► Approved ─► Published
   │                 │                    │                 │
   └── Rejected ◄────┴────────────────────┴─ Needs revision ┘
Published ─► Deprecated / Withdrawn
```

| Stage | `workflow_status` | Typical `mapping_status` | Typical `review_status` | Required records before leaving the stage |
|---|---|---|---|---|
| Proposed | `proposed` | `draft` | `unreviewed` | `gloss_id`/`phrase_id`, `display_name`, `vocabulary_version`, `source_reference` |
| Linguistic Review | `linguistic_review` | `pending_review` | `in_review` | TSL review underway; approved linguistic decision recorded before translation approval |
| Translation Review | `translation_review` | `pending_review` | `in_review` | Thai + English captions, `definition`, usage note where applicable; translation review underway |
| Approved | `approved` | `approved` | `approved` | Both `linguistic_review` and `translation_review` with `decision: "approved"`, plus `approval` |
| Published | `published` | `approved` | `approved` | Same as Approved, merged into the production registry after maintainer checks |
| Rejected | `rejected` | not `approved` | `rejected` | `status_reason` |
| Needs revision | `needs_revision` | not `approved` | typically `in_review` | `status_reason` describing required changes |
| Deprecated | `deprecated` | `deprecated` | `approved` allowed for audit history | `status_reason`; kept for traceability but never captioned |
| Withdrawn | `withdrawn` | typically `draft` | not `approved` | `status_reason` |

Lifecycle enforcement in the schema:

- `mapping_status: "approved"` requires `workflow_status` in `{approved, published}`.
- `review_status: "approved"` requires `workflow_status` in `{approved, published, deprecated}`.
- `workflow_status` `approved` or `published` requires both `mapping_status: "approved"` and `review_status: "approved"`, plus both approved review records and an approval record.
- `deprecated` requires `mapping_status: "deprecated"`; `rejected` requires `review_status: "rejected"`.
- `rejected`, `needs_revision`, `deprecated`, and `withdrawn` require a non-empty `status_reason`.
- **Only `workflow_status: "published"`** is production-eligible. An `approved` but not yet `published` entry remains non-caption (`review_required`). This separates human approval from maintainer publication.

## Required production fields

Every published entry or phrase mapping must contain:

| Requirement | Field(s) |
|---|---|
| Unique identifier | `gloss_id` or `phrase_id` (unique; duplicates rejected at load) |
| Display name | `display_name` |
| Thai caption | `thai_caption` (non-empty) |
| English caption | `english_caption` (non-empty) |
| Definition / usage explanation | `definition` (required for published entries; `usage_note` optional) |
| Linguistic source / provenance | `source_reference` (required for every entry, including proposals) |
| Reviewer identity, qualification, role, date, decision | `linguistic_review.reviewer_id`, `.qualification`, `.role: "tsl_reviewer"`, `.reviewed_at`, `.decision: "approved"` |
| Translation reviewer identity, qualification, role, date, decision | `translation_review.*` with `.role: "translation_reviewer"` and `.decision: "approved"` |
| Approver authorization | `approval.approver_id`, `approval.role: "approver"`, `approval.approved_at` |
| Approval / workflow status | `workflow_status`, `mapping_status`, `review_status` |
| Vocabulary version | `vocabulary_version` (must equal the registry document version) |
| Alternatives / regional variation | `alternatives[]` where applicable: reviewed Thai, English, and optional context |
| Phrase segmentation evidence | Published phrase mappings additionally require `segmentation_evidence` (see below) |

Schema implementation: `backend/app/schemas/gloss.py`; documentation schema: `vocabulary/schema.json` (a backend test keeps field names in sync). Registry validation: `backend/app/services/gloss_registry.py`.

## Alternatives and regional variation

Thai Sign Language is not guaranteed to have one universal written equivalent per sign. A primary reviewed caption does not erase valid regional or contextual variants:

- `alternatives[]` records reviewed alternative Thai/English captions with an optional `context`.
- Each alternative has non-empty Thai and English text and is reviewer-authorized context, never merged automatically into the primary caption.
- The current caption engine does not automatically select alternatives; that requires a future human-reviewed context policy.

## Versioning and audit

- `vocabulary_version` changes whenever any entry or phrase mapping changes.
- Every entry and phrase mapping must declare the same `vocabulary_version` as the registry; mismatches are rejected.
- `vocabulary/registry_metadata.json` records counts and policy/provenance text; counts and version are validated against the registry.
- Every emitted caption carries `vocabulary_version`, so it can be traced to the exact dictionary version that produced it.
- `supported_versions` lets a deployment pin accepted vocabulary versions.
- Published captions/records are never silently edited. Corrections go through a new review cycle and version; obsolete resources are marked `deprecated` or `withdrawn` with a reason.

## Phrase mappings and segmentation evidence

A phrase mapping maps an exact ordered `gloss_sequence` (length 2–32, unique sequence and `phrase_id`) to reviewed Thai/English text. It is an explicit human-reviewed resource, **not** grammar generation and not a licence to concatenate individual gloss translations.

A phrase mapping may be `approved` or `published` only when `segmentation_evidence` is present and records:

- `annotation_set_id` — the referenced annotation set identifier
- `annotation_schema_version: "1.0"`
- `review_status: "approved"`
- `reviewer_id`, `reviewed_at`

Maintainers must validate the referenced annotation set with `SegmentationValidator` (`backend/app/services/segmentation_validation.py`) and `require_review_approved=True` before publication; see `docs/SEGMENTATION_SPEC.md`. Raw video, audio, face, or landmark data never belongs in the registry or annotation schema.

Runtime sequence captions are **default-off**. `TranslationResolver` accepts an explicit `enable_sequence_captions` policy flag (default `False`; production wiring never sets it) and requires:

1. an exact published phrase mapping with recorded linguistic, translation, and approver records;
2. approved segmentation/annotation evidence;
3. the explicit sequence publication policy enabled.

If any condition is absent, the result is `review_required` with no text. Multi-gloss sequences without a phrase mapping never produce concatenated captions, and mixed sequences preserve `unknown_gloss`/`translation_unavailable` rather than partial text. See the migration note in `docs/CAPTION_ENGINE.md`.

## Production gating summary

| Resource | Runtime result |
|---|---|
| Published single-gloss entry with both captions | `caption_ready` |
| Draft/pending/in-review/approved-not-published entry | `review_required`, no text |
| Deprecated/rejected/withdrawn entry or missing language | `translation_unavailable`, no text |
| Gloss not present in registry | `unknown_gloss`, no text |
| Multi-gloss sequence without exact published phrase mapping | Never concatenated; `review_required`, `unknown_gloss`, or `translation_unavailable` as appropriate, no text |
| Published phrase mapping but sequence policy disabled or evidence not approved | `review_required`, no text |
| Published phrase mapping with approved evidence and explicit policy enabled | `caption_ready` with phrase caption (synthetic tests only; not enabled in production) |

## Contribution, segmentation, and dataset governance

- Contribution process and automated rejection checks: [`REGISTRY_CONTRIBUTION.md`](REGISTRY_CONTRIBUTION.md)
- Segmentation specification, annotation schema, and human validation: [`SEGMENTATION_SPEC.md`](SEGMENTATION_SPEC.md)
- Dataset licensing, consent, privacy, retention, and regional coverage prerequisites: [`DATASET_AUDIT.md`](DATASET_AUDIT.md)
- Caption engine statuses and migration: [`CAPTION_ENGINE.md`](CAPTION_ENGINE.md)

## Current blockers

- No verified TSL glosses, phrase mappings, translations, segmentation annotations, or qualified reviewer records exist.
- Production vocabulary stays empty until real, qualified human reviewers approve sourced entries under this lifecycle and maintainers publish them after automated checks.
- No production sequence captions are enabled; doing so additionally requires validated segmentation annotations and explicit project-lead approval of the sequence policy.
