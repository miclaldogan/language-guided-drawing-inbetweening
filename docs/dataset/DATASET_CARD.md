# Dataset card

Status: **nine people filmed; 104 clips used in the experiments; planned dataset not complete.** Sections marked *planned* describe the
design in the [scenario catalog](SCENARIO_CATALOG.md) and the tested [pipeline](PIPELINE.md).
Sections marked *observed* describe what exists on 23 December 2026.

## What exists (observed)

Nine adults were filmed, more than 20 videos each, by the project owner's count; the 640 clips of the
proposal are not reached yet. All of them signed a consent form, which is kept outside this repository.
Because compute was limited, only the three shoots below were processed; the other recordings were used
in no experiment.

| | Pilot 1 | Pilot 2 | Pilot 3 | Total |
| --- | --- | --- | --- | --- |
| Filmed | 2 Dec 2026 | 3 Dec 2026 | 3 Dec 2026 | |
| Clips | 23 | 33 | 48 | 104 |
| Seconds | 241 | 377 | 517 | 1135 |
| Labelled by hand | – | 33 | 48 | 81 clips, 256 events |
| 16-frame pose windows | – | \* | \* | 546 |

\* Windows are cut from pilots 2 and 3 together, and kept only where a body was found in every frame.

- **People in these three shoots:** five or six adults, one of them in pilot 1.
- **Recording:** phones, partly hand-held, compressed by WhatsApp; most clips are framed above the
  knee. Ankles and often wrists are therefore missing, and the planned side-on full-body staging and
  metronome were not used.
- **Actions:** everyday motions rather than the eleven catalog actions, so the pilots use a draft
  vocabulary of their own (`scripts/experiments/build_labels.py`).
- **Labels:** one person labelled every clip; event times were then moved to the pose signal where
  it shows a clear change (`refine_labels.py`). There is no second annotator and no kappa.
- **Splits:** pilot 1 by clip ([`PILOT_SPLIT.json`](PILOT_SPLIT.json)); pilots 2 and 3 by person,
  355 training and 191 test windows, the two test people never trained on.
- **Not in the repository:** recordings, consent forms, frames, drawings made from them, and labels.

What the pilots can support is described with the results in
[FINAL_EVALUATION.md](../experiments/FINAL_EVALUATION.md).

## Motivation

Two keyframe drawings do not determine the motion between them: a character can move the
eyes and then turn the head, or turn first. No public dataset was found (in a limited search)
that pairs real motion, its drawing-domain counterpart and a description of the **order** of
events. This dataset is built so that order is the only thing that differs between paired
samples.

## Composition (planned)

| Item | Value |
| --- | --- |
| Participants | 10 adults, 5 female and 5 male |
| Scenarios | 20, forming 10 order pairs: same start pose, same end pose, different event order |
| Takes | 3 per participant and scenario, each containing the scenario twice |
| Clips | 600 (lower bound 400) |
| Samples | up to 1,200 windows of 16 frames (3 s at 5 FPS), 512x320 |
| Per sample | 16 photographs, 16 line drawings, a measured motion plan, the scenario's English instruction and paraphrases |
| Actions | 11, in five body regions: travel, level, torso, head, arms |
| Staging | Full body, filmed side-on; forward is toward the right edge of the frame |

A window's 16 frames are one sample, not 16. The unit of statistical analysis is the order
pair; windows, frames and clips of one person are not independent.

Scope change, in two parts, both needing the supervisor's approval. The submitted proposal
planned 8 participants x 40 scenarios x 2 takes; the catalog reduces scenarios and adds
participants and takes so that every order pair is seen from more people. The proposal also
named face, gaze, hand and upper-body motions; the catalog replaces them with full-body
scenes (walking, hopping, stepping, crouching, bowing, arm and head gestures), because a
20-degree glance or a frown is a few pixels in a 512x320 line drawing while a body moving
across the frame is unmistakable. Facial expression and gaze are no longer covered.

## Collection (planned)

See the [capture protocol](CAPTURE_PROTOCOL.md): full-body side-on wide shot, 1080p at 30
FPS, metronome at 75 BPM, one action per beat (two for walking), pseudonymous file names. Collected in three stages
(S0 about 60 clips, S1 about 220, S2 600).

*Observed:* see "What exists".

## Participants

Recruitment, eligibility and the consent text are in the [consent form draft](CONSENT_FORM_TR.md),
which is not yet approved. Sex is recorded only to balance the split and to report results by
group. No age, name or contact detail enters any manifest.

*Observed:* nine adults, all with a signed form kept by the project owner. Whether its scopes cover later
uses beyond the course has to be checked before any such use.

## Preprocessing (planned, implemented)

Timestamp-based sampling at 15 FPS, centre crop to 8:5, area scaling to 512x320
(`extract-v1`). Variable-frame-rate sources are resampled onto an even grid. Each output
records the source file hash and the stage version.

## Stylization (planned, implemented)

XDoG edge filter followed by optical-flow-guided temporal blending (`xdog-v1`). It is a
classical filter with no trained component, so it cannot carry information from held-out
people into the processing chain. It does not anonymise. Parameters are untuned on real
footage. A small set of genuinely hand-drawn keyframes will be used for a separate evaluation,
because filtered photographs do not fully represent hand drawing.

## Labels (planned, implemented)

The scenario gives the intended order. The measured plan gives what was actually performed:
per event, the interval in which its signal rises from 10 % to 90 %, as fractions of the
window. Signals come from MediaPipe pose landmarks (hip position and height, torso
inclination, head pitch, arm elevation). A repetition whose measured order contradicts its scenario is dropped, not relabelled.

*Observed:* agreement with two human annotators (target Cohen's kappa 0.7) was not measured.

## Split (planned, implemented)

Person-disjoint: 6 train, 2 validation, 2 test participants, each group balanced by sex,
drawn from a seed and frozen with a content hash before processing. Pairs PR09 and PR10 are
held out: only their clips from test participants are used, as test samples of unseen orders
of known actions. Near-duplicate endpoint drawings across groups are checked with a
perceptual hash. Test results are not used for architecture or threshold choices.

## Known limitations

- Two test participants: results cannot be generalised across people, and no between-person
  confidence interval will be reported.
- One camera angle (side-on), plain background, deliberate motion on a beat, one prop.
- No facial expression or gaze: the face is about 30 pixels high in the model frame.
- Low resolution and frame rate; events shorter than about 0.4 s are excluded by design, which
  puts the hop at the edge of what can be kept.
- Filtered photographs stand in for drawings.
- Small, local, single-institution sample; no claim about representation of any population.

## Access, retention, licence

Not public. Recordings and derivatives stay in local controlled storage and are deleted on
the date stated in the consent form or on withdrawal. No licence is assigned; nothing may be
redistributed. Third-party sources are reviewed in [DATA_SOURCES.md](DATA_SOURCES.md).

## Out-of-scope uses

Identification or surveillance of the participants, impersonation, any depiction they did
not agree to, redistribution, and any use beyond the scopes ticked on their consent form.
