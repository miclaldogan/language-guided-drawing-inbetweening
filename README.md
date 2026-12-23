# Cue: Language-Guided Drawing Inbetweening

Give Cue two pictures and one English sentence. It reads the order of the motion, shows it as a plan
you can correct, and draws the frames in between as a short animation. A university AI engineering
design project: a working web studio, and research on whether a written order can steer the motion.

**What works:** the whole studio, from drawing or uploading two pictures to downloading the MP4, over
HTTPS with one command. **What does not yet:** the plan is stored with each animation but does not
change the frames; no model that follows it on real motion was achieved. The measured results,
negative ones included, are in the [final evaluation](docs/experiments/FINAL_EVALUATION.md).

```bash
deploy/up.sh        # Docker with Compose; then open https://localhost:8443
```

| To read | Where |
| --- | --- |
| Final report, user guide, presentation (Turkish) | [`docs/reports/`](docs/reports/) |
| Results against the proposal's targets | [FINAL_EVALUATION.md](docs/experiments/FINAL_EVALUATION.md) |
| Status of all 51 requirements | [ISTER_DURUM_TABLOSU.md](docs/reports/ISTER_DURUM_TABLOSU.md) |
| Stress, security, surprise-input and accessibility tests | [TEST_RAPORU.md](docs/reports/TEST_RAPORU.md) |
| Model card, dataset card | [MODEL_CARD.md](docs/MODEL_CARD.md), [DATASET_CARD.md](docs/dataset/DATASET_CARD.md) |
| Installing on a server, with or without a GPU | [deploy/README.md](deploy/README.md) |

## Overview

Traditional 2D animation requires intermediate frames between keyframes. Current interpolation and video-generation systems can infer motion between images, but user control over **how** movement unfolds is still limited. This project explores drawing-domain animation generation conditioned on visual endpoints and a natural-language motion description.

```text
Start Drawing
+
End Drawing
+
Natural-Language Motion Description
↓
Intermediate Drawing Frames
```

For example, a character starts standing upright and ends crouched one jump further on. "Hop forward, land, and then sink into a crouch" is a hero's landing; "crouch first, then leap forward while staying low" is a pounce from hiding. The two drawings are identical in both cases; only the instruction says which story is being told. The project is under active research; feasibility and architectural choices remain experimental.

## Motivation

Identical start/end frames can correspond to different valid motions. A character might:

- Walk in and then bow, like a performer taking the stage, or bow first and walk in still bent, like a servant.
- Step up onto a podium and then raise the arms, or raise the arms first, already sure of the prize.
- Look up and then walk toward what was seen, or walk first and notice only on arrival.

Endpoint information alone may not fully specify the intended animation. Language could provide additional control over the sequence, timing, and combination of actions.

## Main Research Question

> Can sparse drawing keyframes and natural-language motion descriptions be jointly used to generate temporally coherent intermediate animation frames while preserving character appearance, motion structure, facial expressions, and hand gestures?

## Proposed Pipeline

```text
Controlled Human Motion Videos
        ↓
Frame Extraction
        ↓
Temporally Consistent Drawing Conversion
        ↓
Real ↔ Drawing Paired Sequences
        ↓
Train / Validation / Test Split
        ↓
Start Drawing + End Drawing + Text Instruction
        ↓
Conditional Video Generation Model
        ↓
Intermediate Drawing Frames
        ↓
Evaluation
        ↓
Web Prototype
```

This is the research pipeline as planned; the last two steps were reached with untrained models only.

## Dataset

**Nine people were filmed, more than 20 videos each**, on the way to the 640 of the proposal; all signed a
consent form. Limited compute kept most of it out of the experiments, which use **104 clips of five or
six people, about 19 minutes**: 81 were labelled by hand (256 events) and cut into 546 pose windows. The [pipeline](docs/dataset/PIPELINE.md) from recordings to
samples is implemented; samples are split by person.

Recordings, consent forms, frames, drawings made from them and labels are personal data and are not in this
repository. See the [dataset card](docs/dataset/DATASET_CARD.md), [scenario catalog](docs/dataset/SCENARIO_CATALOG.md)
and [source register](docs/dataset/DATA_SOURCES.md).

## Motion Coverage

Eleven one-way full-body actions in five regions, filmed side-on and combined into two- and three-event scenes:

- Travel: walk forward, hop forward, step back, step up onto a box.
- Level: crouch.
- Torso: bow.
- Head: look up, head drops.
- Arms: both arms up, both arms forward, point ahead.

Each pair is a small scene written twice, where the order changes the story: hop then crouch is a hero's landing, crouch then hop is a pounce. Facial expression and gaze are out of scope; at this framing a face is about 30 pixels high.

## Models and results in short

| Question | Answer |
| --- | --- |
| Can the sentence be read? | 40 of 41 held-out sentences exactly (97.6 %; target 80 %) |
| Does a plan steer a pose model? | On synthetic puppets fully. On real people it moves the timing, but the pose is worse than a straight line |
| Does ToonCrafter follow given poses? | Yes when the poses are right; for new people the predicted poses are not |
| Does a sentence steer Wan 2.1 (14B)? | Not shown: 4 of 6 windows slightly better, too few to tell from chance |
| Is a clip made within 5 minutes? | Yes: 105 to 130 s with ToonCrafter on an L4 GPU |

Not done: training a LoRA with a plan module, a second annotator, and the user study
([protocol ready](docs/experiments/USER_STUDY_TR.md)). See the [model card](docs/MODEL_CARD.md).

## Cue: the web studio

**Cue** is the product built on top of this research: a web animation studio where a signed-in user uploads two keyframe drawings, optionally describes the motion in one English sentence, approves a structured motion plan, and receives a short generated animation (up to 16 frames, MP4 plus frames). Generation is asynchronous: a GPU worker claims jobs from a PostgreSQL-backed queue, so a request is answered immediately and progress is followed from the user's personal library.

Accounts with e-mail verification and two-step sign-in, a drawing studio with pen pressure and layers,
six picture styles, a personal library, credits, notifications, data export and account deletion.
Generation uses ToonCrafter when a GPU service is configured and an optical-flow baseline otherwise.
Payments run in test mode only.

| Area | Where |
| --- | --- |
| Studio and public site (React) | [`app/frontend/`](app/frontend/) |
| GPU service (ToonCrafter) | [`app/gpu/`](app/gpu/) |
| Six-screen UI design (specification, tokens, previews, Figma hand-off) | [`docs/design/`](docs/design/) |
| Database schema, migrations, data dictionary, indexes | [`docs/architecture/database-and-diagrams-v2/database/`](docs/architecture/database-and-diagrams-v2/database/) |
| UML, ER, sequence, state, deployment and AI-pipeline diagrams (English and Turkish) | [`docs/architecture/database-and-diagrams-v2/diagrams/`](docs/architecture/database-and-diagrams-v2/diagrams/) |
| Week 2 delivery (technology stack table, checklist) | [`docs/architecture/database-and-diagrams-v2/week-02/`](docs/architecture/database-and-diagrams-v2/week-02/) |
| API (FastAPI): accounts, uploads, jobs, results; tests and OpenAPI document | [`app/backend/`](app/backend/), [`docs/api/openapi.json`](docs/api/openapi.json) |

## Mockups and diagrams

Quick access to every page of the UI mockup and every engineering diagram.

**Report (Turkish, 18 pages):** database design, the 17 diagrams explained, and the UI mockups in one document: [Word](docs/reports/Cue_Veritabani_Diyagramlar_Mockuplar_Raporu.docx) · [PDF](docs/reports/Cue_Veritabani_Diyagramlar_Mockuplar_Raporu.pdf)

### UI mockup pages (Bordo Herbaryum, 1440 px screenshots)

Interactive source: [`docs/design/v10-bordo-herbaryum/index.html`](docs/design/v10-bordo-herbaryum/index.html) (open in a browser, no build step). Mockup only: no API, database or model is connected.

[Landing](docs/design/v10-bordo-herbaryum/screenshots/01-landing.png) · [Sign in](docs/design/v10-bordo-herbaryum/screenshots/02-signin.png) · [Library](docs/design/v10-bordo-herbaryum/screenshots/03-library.png) · [Keyframes (empty)](docs/design/v10-bordo-herbaryum/screenshots/04a-keyframes-empty.png) · [Keyframes (ready)](docs/design/v10-bordo-herbaryum/screenshots/04b-keyframes-ready.png) · [Motion plan (empty)](docs/design/v10-bordo-herbaryum/screenshots/05a-plan-empty.png) · [Motion plan (preview)](docs/design/v10-bordo-herbaryum/screenshots/05b-plan-preview.png) · [Motion plan (approved)](docs/design/v10-bordo-herbaryum/screenshots/05c-plan-approved.png) · [Status: queued](docs/design/v10-bordo-herbaryum/screenshots/06-status-queued.png) · [Status: running](docs/design/v10-bordo-herbaryum/screenshots/06-status-running.png) · [Status: done](docs/design/v10-bordo-herbaryum/screenshots/06-status-done.png) · [Status: failed](docs/design/v10-bordo-herbaryum/screenshots/06-status-failed.png) · [Status: cancelled](docs/design/v10-bordo-herbaryum/screenshots/06-status-cancelled.png) · [Result](docs/design/v10-bordo-herbaryum/screenshots/07-result.png) · [Wave-Line study](docs/design/v10-bordo-herbaryum/screenshots/08-wave-line-lab.png) · [Library (mobile)](docs/design/v10-bordo-herbaryum/screenshots/09-library-mobile.png) · [Landing (mobile)](docs/design/v10-bordo-herbaryum/screenshots/10-landing-mobile.png)

### Engineering diagrams

English PNGs; each has a Turkish version under `diagrams/tr/`, plus `.puml` source, `.svg` and `.pdf` beside it. Index: [`INDEX.md`](docs/architecture/database-and-diagrams-v2/diagrams/INDEX.md). They describe the design of weeks 1 and 2; the ToonCrafter, LoRA and plan module boxes are the proposal, not what was built.

| Diagram | English | Türkçe |
| --- | --- | --- |
| Use case | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/use-case/uc-01-use-case.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/use-case/uc-01-use-case.png) |
| System architecture (containers) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/architecture/arch-01-container.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/architecture/arch-01-container.png) |
| Activity: authentication | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/activity/act-01-authentication.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/activity/act-01-authentication.png) |
| Activity: animation creation | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/activity/act-02-animation-creation.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/activity/act-02-animation-creation.png) |
| Activity: job execution | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/activity/act-03-job-execution.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/activity/act-03-job-execution.png) |
| AI pipeline | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/ai-pipeline/ai-01-pipeline.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/ai-pipeline/ai-01-pipeline.png) |
| Job state machine | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/state-machine/sm-01-job-state-machine.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/state-machine/sm-01-job-state-machine.png) |
| ER: conceptual | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/database/conceptual-erd.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/database/conceptual-erd.png) |
| ER: physical schema | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/database/physical-erd.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/database/physical-erd.png) |
| Sequence: authentication | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/sequence/sd-01-authentication.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/sequence/sd-01-authentication.png) |
| Sequence: keyframe upload | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/sequence/sd-02-keyframe-upload.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/sequence/sd-02-keyframe-upload.png) |
| Sequence: plan preview | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/sequence/sd-03-plan-preview.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/sequence/sd-03-plan-preview.png) |
| Sequence: job submission | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/sequence/sd-04a-job-submission.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/sequence/sd-04a-job-submission.png) |
| Sequence: job execution | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/sequence/sd-04b-job-execution.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/sequence/sd-04b-job-execution.png) |
| Sequence: status and result | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/sequence/sd-05-status-and-result.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/sequence/sd-05-status-and-result.png) |
| Sequence: cancel, failure, delete | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/sequence/sd-06-cancel-failure-delete.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/sequence/sd-06-cancel-failure-delete.png) |
| Deployment | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/deployment/dep-01-deployment.png) | [PNG](docs/architecture/database-and-diagrams-v2/diagrams/tr/deployment/dep-01-deployment.png) |

### Stack

React 19 and Vite, FastAPI, **PostgreSQL 18** (also the job queue), a file store for media, a separate
worker, Caddy for HTTPS, Docker Compose.

The database design is verified against a disposable PostgreSQL 18 container: constraints and ownership foreign keys, column-level permissions, job state consistency, concurrent workers claiming jobs (`FOR UPDATE SKIP LOCKED`), worker crash and cancellation races, idempotent submission, migrations (up/down/up), a row-level-security proposal, and backup/restore with media reconciliation. 110 tests, run with Docker and `uv` (no system packages needed):

```bash
docs/architecture/database-and-diagrams-v2/database/validation/run.sh
```

Diagrams are PlantUML sources (`.puml`) with rendered `.svg`/`.png`/`.pdf`; Turkish versions are generated from the English sources (`tools/build_tr.py`). SVG files reference the DejaVu Sans font by name; use the PNG or PDF files for sharing. See the [database and diagrams README](docs/architecture/database-and-diagrams-v2/README.md) for regeneration commands.

## System Architecture

See [system architecture](docs/architecture/SYSTEM_ARCHITECTURE.md) and the [AI pipeline](docs/architecture/AI_PIPELINE.md).

## Project Status

- [x] Studio, API, worker, database, one-command HTTPS deployment
- [x] Pilot data, person-disjoint split, baselines, controlled plan experiment on real recordings
- [x] Stress, security, surprise-input, crash and accessibility tests
- [x] Final report, user guide, presentation
- [ ] A model that follows the plan (research goal, not reached)
- [ ] The full dataset and a second annotator
- [ ] User study with at least ten people
- [ ] Clickable Figma prototype (an HTML prototype exists)
- [ ] Trials with real Google, GitHub and SMS accounts, and with a pen tablet

## Repository Structure

```text
.
├── README.md
├── .gitignore
├── .env.example
├── .pre-commit-config.yaml
├── pyproject.toml
├── requirements/                 # Base, training, and app dependency boundaries
├── configs/                      # data/, model/, training/, inference/
├── data/                         # Local-only raw/interim/processed/external/splits
├── src/
│   └── language_guided_drawing_inbetweening/
│       ├── data/
│       ├── preprocessing/
│       ├── stylization/
│       ├── models/
│       ├── training/
│       ├── inference/
│       ├── evaluation/
│       └── utils/
├── app/                          # backend/, frontend/, gpu/
├── compose.yaml, deploy/         # One-command deployment
├── scripts/                      # data/, training/, evaluation/, experiments/
├── notebooks/                    # 01-data-exploration/, 02-baselines/, 03-experiments/
├── tests/
├── docs/                         # Scope, roadmap, architecture, dataset, experiments
├── assets/                       # diagrams/, examples/ — reviewed small public-safe assets
├── third_party/                  # Dependency and license review guidance
└── .github/                      # CI and issue templates
```

The requested source responsibilities live under a project-specific Python namespace inside `src/`, avoiding generic top-level imports such as `data` or `models`. `scripts/experiments/` holds the experiments on real recordings; they need local data that is not published.

See the [initial task backlog](docs/BACKLOG.md) for research and implementation acceptance criteria.

## Development Setup

Use **Python 3.11**. The data pipeline also needs `ffmpeg` on the `PATH`.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
pre-commit install
ruff check .
ruff format --check .
pytest
```

Optional extras: `landmarks` (MediaPipe, for event timing on real footage), `train` (PyTorch, for the stage-one pose model; CPU is enough) and `flow` (PyTorch and torchvision, for RAFT optical flow). The API is a separate package with its own tests; see [`app/backend/README.md`](app/backend/README.md). For development with live reload, use `app/backend/dev/run_local.sh`.

## Data and Licensing

- Custom recorded data will have its own consent and usage policy, established before recording.
- Third-party datasets must be reviewed individually in the [source register](docs/dataset/DATA_SOURCES.md).
- Dataset licenses and source-code licenses must be treated separately; model weights may carry separate terms too.
- External data must not automatically be redistributed.
- Non-commercial datasets must not silently be mixed into a dataset intended for commercial use.

No blanket dataset license is assigned. The source-code license is also undecided; no open-source permission is implied. Raw recordings, extracted/generated frames, model weights, checkpoints, secrets, and experiment artifacts must not be committed. See [data storage guidance](data/README.md) and [third-party guidance](third_party/README.md).

## Academic Context

This repository belongs to a university Artificial Intelligence / Engineering Design course project and may later evolve into a research project. It makes no publication claims. The [scope](docs/PROJECT_SCOPE.md) and [10-week roadmap](docs/ROADMAP.md) distinguish the initial course deliverable from longer-term research targets.
