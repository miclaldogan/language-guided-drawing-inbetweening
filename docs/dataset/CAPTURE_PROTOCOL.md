# Dataset capture protocol

Status: **draft, not yet approved and not yet used.** No recording and no participant consent
exists. The design (who, what, how many) is the [scenario catalog](SCENARIO_CATALOG.md); it
changes the submitted proposal from 8 x 40 x 2 to 10 x 20 x 3 and needs the supervisor's
approval. This document describes how a session is run so that its files pass through the
[data pipeline](PIPELINE.md) unchanged.

## Before any recording

1. The supervisor approves the scenario catalog and this protocol.
2. The consent form ([Turkish draft](CONSENT_FORM_TR.md)) is approved for use.
3. Each participant reads and signs the form. Signed forms, names and contact details are kept
   in separately controlled storage, never in this repository or under `data/`.
4. The participant receives a pseudonymous id `PT01` ... `PT10`. The only link between a
   person and an id is the consent record.
5. The participant is added to `data/raw/participants.jsonl` (id, sex, consent reference,
   consent scope). The split is drawn and frozen from this file before any clip is processed.

## Set-up

| Item | Value |
| --- | --- |
| Camera | Phone rear camera or camera on a tripod, landscape, **mirroring off**, exposure and focus locked |
| Recording | 1920x1080, 30 FPS, about 10 s per clip |
| Framing | Top of the head to just below the table edge, camera at eye height about 1.2 m away, free space beside both shoulders; face at least a third of the frame height |
| Background and light | Plain wall, even frontal light, no window behind the participant, no other people or name tags in view |
| Neutral pose | Sitting upright, forearms on the table, hands visible, relaxed face, looking into the lens |
| Targets | Stickers L1, L2, R1, U1 placed as in the catalog |
| Tempo | Metronome at 75 BPM (one beat = 0.8 s), audible to the participant |

The model frame is 8:5 and is cut from the centre of the 16:9 recording, so about 5 % of the
picture is lost on each side. Keep raised and pointing hands inside the central 90 %.

## One clip

One clip is one participant, one scenario, one take. The scenario is performed **twice**:

1 beat neutral · 1 beat per event, in the scripted order · 1 beat holding the end pose ·
2 beats back to neutral · repeat.

- Each event fills its whole beat. Events faster than about half a beat cannot be shown at
  the model's 5 FPS and will be rejected.
- One event finishes before the next begins; there is no pause between them.
- Left and right are always the participant's own.
- The operator reads the Turkish direction from the catalog, lets the participant rehearse
  once, then records three takes.

Reject and re-record on the spot when the participant performs the other order of the pair,
loses a hand out of frame, laughs or speaks, looks at the operator, or the end pose is not
held for a full beat.

## Files

```text
data/raw/
├── participants.jsonl
└── 2026-11-14-A/                  one folder per session
    ├── session.yaml               session_id, recorded_on, device
    ├── PT03_PR01-A_T1.mp4         participant _ scenario _ take
    ├── PT03_PR01-A_T2.mp4
    └── ...
```

Copy files off the camera unchanged; do not re-encode, trim or rotate them. `device` is a
generic label such as `phone-rear-1080p`, never a serial number or an owner's name.

## Review

After `ingest_clips.py` every clip is `pending`. The operator watches each clip once and sets
`status` to `accepted` or `rejected` (with `rejection_reason` and quality flags) in
`processed/manifests/clips.jsonl`. Only accepted clips are processed further. The automatic
stages then check order, event length, simultaneity and the held end pose again and report
every repetition they drop.

## Stages of collection

| Stage | Clips | Purpose |
| --- | --- | --- |
| S0 | about 60 (2 participants, all 20 scenarios, 1 to 2 takes) | Validate this protocol, the landmark signals and the pipeline thresholds |
| S1 | about 220, including both test participants completely | Pilot statistics; test set is final from here on |
| S2 | 600 in total (lower bound 400) | Training set |

The S0 participants need not belong to the final ten; if they do, their S0 clips count toward
their totals only when the protocol did not change afterwards.

## Withdrawal

A participant may withdraw at any time. Their registry row is marked `withdrawn`, their files
under `data/` are deleted, and every derived frame, drawing, window and manifest entry is
removed. If they belonged to the frozen split, the split must be redrawn and all models
trained on their data are reported as such.
