# Local data storage

No dataset has been collected or distributed by this repository. Everything under `data/` is
local, ignored by Git, and laid out as the [data pipeline](../docs/dataset/PIPELINE.md) expects.

| Path | Contents | Written by |
| --- | --- | --- |
| `raw/participants.jsonl` | Pseudonymous participant registry (id, sex, consent reference and scope) | by hand |
| `raw/<session>/` | Original recordings, untouched, plus `session.yaml` | by hand |
| `interim/frames/<clip>/` | Frames sampled at 15 FPS, 512x320, and `frames.json` | `extract_frames.py` |
| `interim/lineart/<clip>/` | Line drawings of those frames and `lineart.json` | `make_lineart.py` |
| `interim/landmarks/<clip>.jsonl` | Face and pose observations per sampled frame | `extract_landmarks.py` |
| `processed/manifests/clips.jsonl` | One record per recording, with review status | `ingest_clips.py`, reviewer |
| `processed/manifests/windows.jsonl` | One record per 16-frame sample, with its measured plan | `build_windows.py` |
| `processed/windows/<window>/{real,line}/` | The 16 photograph and 16 drawing frames of a sample | `build_windows.py` |
| `splits/split.v1.json` | Frozen person-disjoint split | `make_split.py` |
| `external/` | Individually reviewed external datasets, one folder per source | by hand |

Rules that the pipeline enforces rather than trusts:

- A participant is in exactly one of train, validation and test; every derivative inherits it.
- The split is frozen before processing and its content hash is checked on every load.
- Held-out order pairs never reach train or validation.
- Records hold pseudonymous ids only. Names, contact details and signed consent forms are kept
  in separately controlled storage, outside this repository and outside `data/`.
- Line drawings are not anonymous and are handled like the recordings they came from.

Store runs and checkpoints outside the tracked tree (ignored `artifacts/`, `checkpoints/`).
Raster images are ignored everywhere by default; do not force-add recordings or frames.

See the [dataset card](../docs/dataset/DATASET_CARD.md), the
[capture protocol](../docs/dataset/CAPTURE_PROTOCOL.md) and the
[source register](../docs/dataset/DATA_SOURCES.md).
