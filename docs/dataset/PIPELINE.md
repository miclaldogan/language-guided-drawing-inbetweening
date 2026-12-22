# Data pipeline

From recorded videos to model-ready windows. Every stage is a script under `scripts/data/`
backed by tested code in `src/language_guided_drawing_inbetweening/`. Parameters live in
[`configs/data/pipeline.v1.yaml`](../../configs/data/pipeline.v1.yaml); the design they serve
is the [scenario catalog](SCENARIO_CATALOG.md).

**Status: tested on synthetic recordings.** The recordings made so far do not follow the catalog, so
the experiments cut them with their own scripts (`scripts/experiments/`). What the tests establish and what remains open is listed [below](#what-is-and-is-not-verified).

## Stages

| # | Script | Reads | Writes |
| --- | --- | --- | --- |
| 0 | `make_split.py --seed N --freeze` | `raw/participants.jsonl` | `splits/split.v1.json` |
| 1 | `ingest_clips.py` | `raw/<session>/*.mp4`, `session.yaml` | `processed/manifests/clips.jsonl` |
| 2 | `extract_frames.py` | clip manifest, source videos | `interim/frames/<clip>/` |
| 3 | `make_lineart.py` | extracted frames | `interim/lineart/<clip>/` |
| 4 | `extract_landmarks.py` | source videos, frame index | `interim/landmarks/<clip>.jsonl` |
| 5 | `build_windows.py` | all of the above | `processed/windows/<window>/{real,line}/`, `processed/manifests/windows.jsonl` |
| 6 | `check_dataset.py` | window manifest, split | report; non-zero exit on any problem |

All paths are relative to the data root (`--data-root`, `$DATA_ROOT`, default `./data`), which
is ignored by Git. Stages are idempotent: output is tagged with the source file's hash and the
stage version, and is redone only when either changes or `--force` is given.

```bash
python scripts/data/make_split.py --seed 20261114 --freeze
python scripts/data/ingest_clips.py
python scripts/data/extract_frames.py
python scripts/data/make_lineart.py
python scripts/data/extract_landmarks.py --pose-model pose_landmarker_heavy.task
python scripts/data/build_windows.py
python scripts/data/check_dataset.py
```

### 0. Split first

The split is drawn from participant ids, recorded sex and a seed, nothing else, so it is
frozen before any clip is processed: 6 train, 2 validation, 2 test participants, each group
balanced by sex. A frozen split carries a content hash; an edited file fails to load.

Held-out order pairs (PR09, PR10) are evaluation material. Their clips from the two test
participants become test windows. Their clips from train and validation participants are
**left out entirely**: moving them into the test set would put the same person in training and
test. Those 96 planned clips could therefore be skipped at recording time; that is a decision
for the capture plan, not something the pipeline assumes.

### 1. Ingest

Files are named `PT<nn>_PR<nn>-<A|B>_T<n>.<ext>`. Each session folder has a `session.yaml`
(`session_id`, `recorded_on`, `device`). Ingestion probes each file with `ffprobe`, stores its
SHA-256 and writes one `ClipRecord` with status `pending`. Files with a wrong name, unknown
scenario, out-of-range take or unreadable content are reported and skipped, never guessed.
Deviations from the recording specification (resolution, frame rate, duration) are written to
the record's notes for the reviewer.

A clip takes part in later stages only after a person has set its status to `accepted` in the
manifest. Re-ingesting keeps those decisions; a file whose content changed is reported instead
of silently replacing its record.

### 2. Frames

`ffmpeg` samples the video at 15 FPS **by timestamp**, so variable-frame-rate phone footage
lands on an even grid; frame `i` shows the scene at `i / 15` s. The frame is centre-cropped to
8:5 and scaled to 512x320. `frames.json` records timestamps, source hash and stage version.

### 3. Line art

Each frame is filtered with XDoG (a classical, training-free edge filter), then stabilised:
the previous stabilised drawing is moved along the optical flow and blended in where the flow
is trustworthy. `lineart.json` reports the ink ratio and a flicker score before and after.
The flow estimator is Farneback (OpenCV) by default and RAFT (torchvision, `flow` extra) when
`lineart.temporal.flow: raft`.

Line drawings are **not anonymous**: a drawing of a face is still that person's face.

### 4. Landmarks

MediaPipe Pose Landmarker runs on the full-resolution source at the sampled timestamps
(`landmarks` extra; the model file is downloaded separately). The performer is filmed
side-on, so each signal uses the midpoint of a left/right landmark pair and falls back to the
visible side. One raw signal per action is derived as proposed in the vocabulary, oriented so
that larger means closer to the end state: hip position for travel and the step up, hip
height for the crouch, torso inclination for the bow, the ear-to-nose line for the head, and the elevation
angle of the arm. Angles are used for limbs because a wrist height changes slowly at both
ends of a swing and would make the event look much shorter than it is. Ankles are not used:
most recordings are framed above the knee.

### 5. Events and windows

Each signal is smoothed and rescaled so the clip's neutral level is 0 and its end-state level
is 1. An event is the rise from 10 % to 90 %. The detector re-arms when the signal returns to
neutral, which separates the repetitions. One 16-frame window (every 3rd sampled frame, 3 s)
is placed per repetition with the event chain centred. Event times become `span` fractions of
a `measured` motion plan, checked by the same validator the product uses.

A repetition is dropped, with its reason, when the performed order differs from the label, an
event is shorter than three effective frames, two events start within one effective frame,
the end pose is not held, or the chain does not fit the window. Nothing is re-timed or
relabelled to make it fit.

### 6. Audit

`check_dataset.py` verifies every window against the frozen split, checks that no held-out
pair reached train or validation, prints per-scenario coverage, and compares the endpoint
drawings across groups with a perceptual hash.

## Try it without recordings

```bash
python scripts/data/make_synthetic_session.py --data-root /tmp/cue-synth
python scripts/data/make_split.py   --data-root /tmp/cue-synth --seed 1 --freeze
python scripts/data/ingest_clips.py --data-root /tmp/cue-synth --accept-all
python scripts/data/extract_frames.py --data-root /tmp/cue-synth
python scripts/data/make_lineart.py   --data-root /tmp/cue-synth
python scripts/data/build_windows.py  --data-root /tmp/cue-synth
python scripts/data/check_dataset.py  --data-root /tmp/cue-synth
```

The synthetic session is a stick-figure puppet, seen side-on, playing the catalog's scenes on
the metronome timeline. It has a skeleton in stage metres, so its signals are computed by the
pipeline's own signal definitions from its joints and the true event times are known exactly.

The audit is expected to fail on this data with near-duplicate endpoints across groups: every
synthetic participant is the same puppet. That is the check doing its job, and the reason a
person-disjoint split is expected to pass it.

## What is and is not verified

Verified by the test suite, on synthetic clips:

- Ingestion, hashing, re-ingestion and problem reporting.
- Timestamp-true sampling, including a variable-frame-rate source compared frame against frame.
- XDoG output and that stabilisation lowers the flicker score on noisy input without smearing
  clean input.
- Signal definitions against the puppet's skeleton: direction, units, and that no action of a
  catalog scene disturbs the signal of another action in the same scene.
- Event timing against known ground truth, including the three-event scene and the two-beat
  walk, and every rejection path.
- Window placement, plan validity, split balance, freezing, the held-out rule and the audit.

Checked once by hand, not in the test suite:

- The MediaPipe runner (MediaPipe 1.2.3, lite pose model) runs end to end on a clip. It finds
  no body in the stick-figure puppet, so no landmark value has been checked yet.
- The RAFT estimator (small model, CPU) returns flow of the same direction and size as
  Farneback on puppet frames. The large model and GPU use are untried.

Not verified, to be settled on the S0 pilot:

- Whether pose landmarks are reliable in profile, where the far arm and leg are hidden, and
  whether the proposed signals separate events on real people.
- Whether a real hop is slow enough: the feet travel only while airborne, about 0.3 s, which
  is below the 0.4 s minimum event length. If it is rejected too often, the hop scenes
  (PR03, PR09) need a slower leap or a different travel signal.
- The staging assumption that forward is toward the right edge (`FORWARD_SIGN` in `signals.py`).
- That head pitch, measured against the image and not against the torso, stays usable when
  the performer is crouched.
- Every threshold in `pipeline.v1.yaml`; all are starting values.
- XDoG parameters on real skin, hair, clothing and lighting, and whether Farneback or RAFT
  gives steadier lines.
- Agreement between measured order and two human annotators (target Cohen's kappa 0.7).
- Processing time at full scale. On a laptop CPU the line-art stage took about 8 s per clip
  with Farneback flow, roughly an hour and a half for 600 clips; RAFT has not been timed.
