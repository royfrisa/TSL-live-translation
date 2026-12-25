# Dataset Audit

Status of data sources and licensing for the TSL Live Translation ML pipeline.

**Checked:** 2026-12-21. **Conclusion:** permissions for training, model-weight publication, or commercial use are **not verified for either candidate dataset**, so no real data was downloaded for training and no baseline was trained. Only the pipeline was built and tested with synthetic fixtures.

## Sources

### A. TSL-ONE

| Field | Finding | Evidence |
|---|---|---|
| Official site | https://tsl-one.github.io/ | Checked 2026-12-21 |
| Reported scale | 4,152 video samples, 184 glosses, 29 signers | Site overview |
| Skeletal data | `TSL-ONE-Pose.7z`, 100,089,170 bytes, `npy` files | `github.com/TSL-ONE/TSL-ONE.github.io` → `data/` at commit `62ff4924873fbb20b8691bc36591dfa72c0b4f9a` (GitHub API, checked 2026-12-21) |
| Skeletal structure | 54 landmarks: head points (eyes, ears, nose), 21 per hand, one neck point (for SPOTER) | Site description |
| Raw video | Available on request, stated for non-commercial use | Site description |
| Repository license | **No LICENSE file in the repository root** (only `data/`, `index.html`, `styles.css`) | GitHub API listing |
| Paper | https://doi.org/10.1109/ACCESS.2026.3670970 | Provided by project brief |

Technical notes:
- The archive is a single 7z file. It was **not** extracted during this audit because no 7z extractor is installed in the development environment (`bsdtar` only) and no per-file documentation exists. Landmark index ordering is not published, so `ml/src/tsl_ml/adapters/tsl_one.py` requires a verified `TslOneLayout` and refuses to guess.
- Coordinates, missing-value conventions, and handedness encoding inside the `.npy` files are **not documented** on the site; they must be inspected once the archive is extracted.

### B. NECTEC Thai Sign Language Multi-tier Annotation

| Field | Finding | Evidence |
|---|---|---|
| Catalog | https://opend-portal.nectec.or.th/en/dataset/tsl | Checked 2026-12-21 |
| Format | ELAN `.eaf` and `.pkl` | Catalog metadata |
| Tiers | `CC`, `Gloss`, `Gloss Labeling`, `Left-hand`, `Right-hand` | Catalog + public example `1.eaf` inspected 2026-12-21 (5 tiers, 23 annotations, EAF 3.0, milliseconds) |
| License | Creative Commons Attribution Non-Commercial Share-Alike (CC BY-NC-SA) | Catalog metadata field |
| Access | Through AI for Thai (`aiforthai.in.th/corpus.php`) under its conditions | Catalog metadata |
| Public sample | One example EAF is publicly downloadable; full corpus is not | Catalog resource listing |

Technical notes:
- The example EAF references a local Windows video path, i.e. annotations are tied to source videos that are not part of the public annotation file.
- It carries **no landmark coordinates** (no MediaPipe output), only gloss/hand-code timing labels. It could provide gloss labels or linguistic structure, not the landmarks needed by the current model input.

## Permission matrix

| Question | TSL-ONE skeletal data | NECTEC annotation |
|---|---|---|
| Research / model training | **Unclear** — no data license found | **Likely yes** under CC BY-NC-SA (non-commercial, attribution, share-alike) |
| Internal project demos | Unclear | Yes, non-commercial |
| Publish trained model weights | **Unclear** | **Unclear** — Share-Alike may extend to derivatives; verify with owners |
| Redistribute derived artifacts | Unclear | Unclear (SA) |
| Commercial use of trained model | **Unclear** (raw video is explicitly non-commercial) | **No** under NC without separate permission |
| Include in a public developer platform | Unclear | Unclear; NC likely blocks commercial platform use |

Neither dataset permits assuming that a trained model is free of dataset restrictions.

## Compatibility with the live pipeline

Live input: `LandmarkFrame` (`tsl-landmarks-1`) with 21-point normalized hands, 33-point pose, optional 478-point face + blendshapes, normalized and metric world coordinates.

| Feature | TSL-ONE | Live application | Compatible? |
|---|---|---|---|
| Left hand | 21 of 54 landmarks (indices unpublished) | 21 normalized (+ world) | **Unknown** until layout verified |
| Right hand | 21 of 54 landmarks | 21 normalized (+ world) | **Unknown** until layout verified |
| Pose | Head + neck only; no shoulders/arms | 33-point pose | **No** |
| Face | Eyes/ears/nose only, not a 478 mesh | Optional 478 + blendshapes | **No** (head points are not face landmarks) |
| Coordinates | Undocumented | Normalized + world (separate) | **Unknown** |
| Temporal sequence | `npy` sequence per sample | Timestamped frames | Concept compatible; needs resampling |
| Handedness | Presumably encoded in layout | Model-reported label + score | **Unknown** |
| Missing detections | Undocumented | Explicit nulls + validity masks | **Unknown** |

| Feature | NECTEC EAF |
|---|---|
| Landmark coordinates | None (timing + gloss/hand codes only) |
| Gloss labels | Yes (Gloss / Gloss Labeling tiers) |
| Handedness | Left-hand / Right-hand tiers |
| Use in this pipeline | Could enrich labels if video landmarks ever become available |

## What was built despite the blocker

- Canonical, versioned ML sample format (`tsl_ml.schema`) independent of source and transport.
- Adapters: live contract (fully known), TSL-ONE (layout must be verified; refuses otherwise), synthetic generator.
- Preprocessing (shoulder-centred normalization, padding/truncation with masks), feature extraction, signer-independent splitting with leakage checks, baseline model + artifact contract, evaluation metrics, reporting CLI.
- 96 synthetic unit tests, and clearly labelled synthetic demo reports.

## Outstanding questions for dataset owners

For TSL-ONE (thaisignlanguage.one@gmail.com):
1. Under what license is the skeletal `npy` data distributed, and does it permit training and internal research?
2. May trained model weights or derived feature statistics be published openly?
3. Is commercial use of a model trained on the skeletal data permitted?
4. What is the exact 54-landmark ordering, coordinate convention, and handedness encoding?

For NECTEC / AI for Thai:
1. Does CC BY-NC-SA apply to trained model weights as derivative works?
2. Is there a separate commercial license for downstream products?
3. How should attribution and Share-Alike be satisfied in a public developer platform?
4. Are the underlying video rights (from the Thai Deaf foundation and IPST/สสวท.) separately restricted?

These are questions only; no owner was contacted and no terms were agreed on the project's behalf.

## Decision

No real data is used for training until the project lead resolves these permissions. The pipeline stays fully synthetic and reports are labelled as such.

## Dataset and privacy prerequisites (Step 10)

No vocabulary contribution, segmentation annotation, model training, or real signer media may be imported or collected until all of the following are documented and approved by the project lead:

| Prerequisite | Requirement |
|---|---|
| **Licensing** | Written permission covering training, evaluation, annotation, model-weight publication, redistribution, derivative works, and commercial/non-commercial use as applicable. CC BY-NC-SA and unclear licenses must not be assumed to permit model/artifact release. |
| **Consent** | Informed, recorded consent from signers for recording, landmark extraction, annotation, training, evaluation, and any approved reuse. No identifiable signer data is collected or published without authorization. |
| **Annotation rights** | Clear rights to create, use, share, and publish gloss mappings, Thai/English translations, segmentation annotations, and derived metadata. Dataset labels/translations must not be copied into the registry without permission. |
| **Provenance** | Source citation, dataset version/commit, license snapshot, permission records, and chain of custody for every resource. Registry `source_reference` must point to real provenance, not invented or placeholder citations. |
| **Privacy and minimization** | Use pseudonymous IDs; never commit raw video, audio, images, landmarks, face data, or direct identifiers to the repository or registry. Keep any mapping from pseudonymous IDs to media in an access-controlled store; apply minimization and purpose limitation. |
| **Retention and deletion** | Document retention periods, access controls, deletion/withdrawal procedures, and who is responsible. Do not retain raw media longer than necessary or beyond consent. |
| **Reviewer qualification** | Document qualifications and roles for TSL reviewers, Thai/English translation reviewers, and approvers (`docs/VOCABULARY_GOVERNANCE.md`), including regional/dialect coverage and conflict-of-interest handling. Reviewer IDs/records must be auditable. |
| **Regional variation** | Record regional/dialect variants as reviewed alternatives where applicable rather than forcing one universal written equivalent; state which regions/variants reviewers cover. |
| **No unauthorized import** | No external datasets, scraped clips, third-party translation/LLM APIs, or identifiable media are imported or queried without explicit project-lead authorization. |

Until these prerequisites are met, the production registry stays empty, annotations remain synthetic-only, and no model is trained or claimed.
