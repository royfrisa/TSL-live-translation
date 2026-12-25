# Registry Contribution Process

How to propose, review, validate, and publish a gloss or phrase mapping in the shared registry. The procedure is auditable and human-approval driven. Synthetic test fixtures are **not** contributions and must never be published to `vocabulary/gloss_registry.json`.

## Prerequisites

Before contributing, verify:

- You have permission to use and publish the linguistic source and any referenced material (`docs/DATASET_AUDIT.md`).
- Your proposal contains no raw video, audio, images, landmarks, face data, or direct signer identifiers.
- Any referenced dataset labels/translations are legally usable; do not copy restricted data without authorization.
- You use organization-assigned reviewer IDs and qualifications; do not include unnecessary personal data.

## Templates

Structured templates live in `vocabulary/templates/`:

- `gloss_entry.template.json` — one proposed gloss entry
- `phrase_mapping.template.json` — one proposed phrase mapping with ordered `gloss_sequence` and `segmentation_evidence` placeholder

Both templates start in `workflow_status: "proposed"`, `mapping_status: "draft"`, `review_status: "unreviewed"` and contain only `REPLACE_*` placeholders. A template is a starting point, not a valid production entry.

## Process

1. **Proposal.** Open a contribution issue/proposal using the template and include:
   - proposed `gloss_id` or `phrase_id` and display name;
   - linguistic definition/usage explanation and provenance (`source_reference` with citation/URL/permission reference);
   - proposed Thai and English captions, usage note, and any regional/alternative forms;
   - for phrases: exact ordered gloss IDs and references to draft segmentation annotations;
   - disclosure of licensing/permission status.
2. **Maintainer triage and automated rejection checks.** Maintainers run schema/registry validation and check for duplicates, missing provenance, version consistency, and accidental real/synthetic mixing (see table below). Proposals that fail are returned with reasons.
3. **TSL linguistic review.** A qualified TSL Reviewer verifies the sign–gloss relationship, definition, usage, and regional/alternative forms. The reviewer records:
   - `linguistic_review.reviewer_id`, `qualification`, `role: "tsl_reviewer"`, `reviewed_at`, `decision` (`approved`, `changes_requested`, or `rejected`), and optional notes.
   - If changes are requested, the proposal returns to the contributor with `workflow_status: "needs_revision"` and a `status_reason`.
4. **Thai/English translation review.** A qualified Translation Reviewer verifies Thai and English captions and alternatives. Records `translation_review.*` with `role: "translation_reviewer"` and decision.
5. **Approval.** After both reviews approve and required fields are complete, an Approver authorizes publication and records `approval.approver_id`, `role: "approver"`, `approved_at`. Set `workflow_status: "approved"`, `mapping_status: "approved"`, `review_status: "approved"`.
6. **Maintainer publication.**
   - Update `vocabulary_version` for the registry, the entry/phrase, and `vocabulary/registry_metadata.json`; update `entry_count`/`phrase_mapping_count`.
   - Run `./scripts/test_all.sh` and verify the registry loads with `GlossRegistry.load` (including metadata checks).
   - For a phrase mapping, also validate the referenced segmentation annotation set with `SegmentationValidator.load(..., require_review_approved=True)` (`docs/SEGMENTATION_SPEC.md`) and ensure `segmentation_evidence` points to the approved set.
   - Set `workflow_status: "published"` and merge. Publication is the final gate: `approved` alone is not displayed.
7. **Post-publication changes.** Never silently edit published text. A correction requires a new review cycle and version bump. Superseded or withdrawn resources become `deprecated` or `withdrawn` with a `status_reason` and remain for audit traceability.

## Roles and separation

Contribution, linguistic review, translation review, approval, and maintainer publication are distinct responsibilities (`docs/VOCABULARY_GOVERNANCE.md`). The schema validates role literals and requires all records; maintainers must confirm the humans behind reviewer IDs are qualified and independent of the contributor as required by project policy.

## Automated rejection checks

The following checks are automated (schema/runtime/tests) and must pass before a proposal or registry change is merged:

| Check | Enforced by |
|---|---|
| Malformed JSON or unknown fields | `GlossRegistry.load` + strict Pydantic models |
| Missing `source_reference` / blank provenance | `GlossEntry`/`PhraseMappingEntry` validator |
| Missing reviewer ID, role, qualification, date, or non-approved decision on published resources | Governance model validators (`_require_review`) |
| Missing approver record on published resources | Governance model validators |
| `approved` mapping status without approved workflow + review status | Model validator + lifecycle checks |
| Published entry missing Thai or English caption | Model validator |
| Published entry missing `definition` | Model validator |
| Duplicate `gloss_id`, `phrase_id`, or ordered phrase `gloss_sequence` | `GlossRegistry.from_document` |
| Entry/phrase `vocabulary_version` mismatch or unsupported schema version | `GlossRegistry.from_document` / Pydantic literal |
| Metadata version or count mismatch | `GlossRegistry._validate_metadata` |
| Rejected/needs-revision/deprecated/withdrawn without `status_reason` | Model validator |
| Published phrase mapping without `segmentation_evidence` | `PhraseMappingEntry` validator |
| Segmentation annotation schema/semantic errors or unapproved review when required | `SegmentationValidator` |
| Multi-gloss caption without exact published phrase mapping, approved evidence, and explicit policy flag | `TranslationResolver` + `CaptionFormatter` runtime gates |

Schema validity alone never approves an entry: a proposed draft template validates as an entry but is counted as `approved_entry_count == 0` and resolves to `review_required`.

## Rejection, revision, deprecation, withdrawal

- **Rejected:** `workflow_status: "rejected"`, `review_status: "rejected"`, `status_reason` required; never caption text.
- **Needs revision:** `workflow_status: "needs_revision"`, `status_reason` required; reviewer decisions are recorded with `changes_requested` where applicable.
- **Deprecated:** `workflow_status: "deprecated"`, `mapping_status: "deprecated"`, `status_reason` required; retained for audit but resolves to `translation_unavailable`.
- **Withdrawn:** `workflow_status: "withdrawn"`, `status_reason` required; resolves to `translation_unavailable`.
- **Superseding alternative/regional form:** add a new reviewed alternative or entry under a new vocabulary version; do not overwrite historical approvals.

## Review records and retention

Maintainers retain proposal records, review decisions, version history, and annotation evidence references in the repository/audit system. Raw media and identifiable participant data are kept outside the registry with access controls and retention rules (`docs/DATASET_AUDIT.md`). Reviewer records use only the identity/qualification/role/date required for audit.

## Compliance checklist

- [ ] Contribution uses a template and clearly marked proposal status
- [ ] Provenance and permission/licensing verified
- [ ] No raw media, landmarks, face data, or direct identifiers included
- [ ] Unique IDs and ordered gloss sequence checked
- [ ] TSL linguistic review recorded as approved
- [ ] Thai/English translation review recorded as approved
- [ ] Approver authorization recorded
- [ ] Phrase mappings have approved segmentation evidence validated by `SegmentationValidator`
- [ ] `vocabulary_version` and metadata counts updated
- [ ] Automated checks pass before publication
