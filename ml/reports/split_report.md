# Signer-independent split (synthetic demo)

> **SYNTHETIC DEMO DATA: generated fixtures, not Thai Sign Language recordings. These numbers demonstrate the pipeline only and are not TSL results.**

- Seed: `42`
- Ratios: {'train': 0.7, 'validation': 0.15, 'test': 0.15}
- Leakage check: passed (no signer appears in more than one split)

## Signers per split

| Split | Signer ids |
|---|---|
| train | S02, S03, S04, S05 |
| validation | S01 |
| test | S06 |

## Samples per split

| Split | Samples | Glosses | Frames |
|---|---|---|---|
| train | 48 | 4 | 688 |
| validation | 12 | 4 | 186 |
| test | 12 | 4 | 147 |

## Missing glosses per split

- **train**: none
- **validation**: none
- **test**: none

## Gloss distribution per split

**train**

| Key | Count | |
|---|---|---|
| `G01` | 12 | ████████████████████ |
| `G02` | 12 | ████████████████████ |
| `G03` | 12 | ████████████████████ |
| `G04` | 12 | ████████████████████ |

**validation**

| Key | Count | |
|---|---|---|
| `G01` | 3 | ████████████████████ |
| `G02` | 3 | ████████████████████ |
| `G03` | 3 | ████████████████████ |
| `G04` | 3 | ████████████████████ |

**test**

| Key | Count | |
|---|---|---|
| `G01` | 3 | ████████████████████ |
| `G02` | 3 | ████████████████████ |
| `G03` | 3 | ████████████████████ |
| `G04` | 3 | ████████████████████ |
