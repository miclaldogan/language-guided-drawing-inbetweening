# Dataset capture protocol

Status: **draft, not yet approved and not followed so far.** The recordings made up to now used a freer
setup, described in the [dataset card](DATASET_CARD.md). The design (who, what, how many) is the [scenario catalog](SCENARIO_CATALOG.md). It
changes the submitted proposal in two ways that need the supervisor's approval: 10 x 20 x 3
instead of 8 x 40 x 2, and full-body side-on scenes instead of seated face, gaze and hand
motions. This document describes how a session is run so that its files pass through the
[data pipeline](PIPELINE.md) unchanged. The sheet handed to participants is
[Cue_Cekim_Senaryolari_v1.pdf](Cue_Cekim_Senaryolari_v1.pdf).

## Before any recording

1. The supervisor approves the scenario catalog and this protocol.
2. The consent form ([Turkish draft](CONSENT_FORM_TR.md)) is approved for use.
3. Each participant reads and signs the form. Signed forms, names and contact details are kept
   in separately controlled storage, never in this repository or under `data/`.
4. The participant receives a pseudonymous id `PT01` ... `PT10`. The only link between a
   person and an id is the consent record.
5. The participant is added to `data/raw/participants.jsonl` (id, sex, consent reference,
   consent scope). The split is drawn and frozen from this file before any clip is processed.

## Stage

The performer is filmed from the side, like a character in a side-scrolling animation. They
stand in profile and move along one line parallel to the camera. "Forward" is the way they
face, toward the right edge of the frame, so nobody has to think about left and right.

```text
   wall with target T (2.2 m high) ->|
                                     |
   MB    M0      M1      M2          |      marks on the floor, along the walking line
   |-50--|--60---|--60---|                  distances in cm; the box stands on M1 for one scene
         ^ start, facing ->

                   camera, 4 m from the line, lens 1.2 m above the floor
```

| Item | Value |
| --- | --- |
| Room | About 5 m wide and 5 m deep of clear floor, plain wall behind the walking line |
| Camera | Phone rear camera (main lens, not ultra-wide) or camera on a tripod, landscape, **mirroring off**, exposure and focus locked |
| Recording | 1920x1080, 30 FPS, 10 to 12 s per clip |
| Framing | The frame shows about 4.5 m of floor width and 2.6 m of height: the floor line, the whole performer with arms raised while standing on the box, MB on the left and an arm's length of space ahead of M2 |
| Light | Even light from the camera side, no window behind the performer, no other people or name tags in view |
| Clothing | Close-fitting, plain, contrasting with the wall; no skirts, scarves or loose sleeves that hide knees and elbows; hair tied back |
| Marks | Tape at MB, M0, M1, M2; sticker T on the wall ahead at 2.2 m |
| Prop | One sturdy non-slip step or box, about 20 cm high, placed on M1 for the Podium scene only |
| Tempo | Metronome at 75 BPM (one beat = 0.8 s), audible to the performer |

The model frame is 8:5 and is cut from the centre of the 16:9 recording, so about 5 % of the
picture is lost on each side. Check MB and the reach ahead of M2 against the cropped frame.

## Safety

The scenes include a two-footed hop, a deep squat, a step back without looking and a step up
onto a box. Use a dry non-slip floor and flat shoes or bare feet, keep the space behind MB
clear, and fix the box so it cannot slide. Ask about knee, back and balance problems before
the session; anyone may skip a scene, and a skipped scene is simply not recorded.

## One clip

One clip is one participant, one scene version, one take. The scene is played **twice**:

1 beat neutral · the actions in the scripted order · 1 beat holding the end pose · 2 beats
back to M0 and neutral · repeat.

- Each action fills one beat; walking fills two (one step on each beat, feet together on the
  second). An action finishes before the next begins; there is no pause between them.
- Spread each action over its whole beat. The hop is the fastest: sink, jump, land and settle
  within the beat. Actions that are over in less than about half a beat cannot be shown at
  the model's 5 FPS and will be rejected.
- The operator reads the Turkish direction from the catalog, shows the two versions of the
  pair side by side so the difference is clear, lets the participant rehearse once, then
  records three takes.

Reject and re-record on the spot when the participant plays the other version of the pair,
overshoots or misses a mark, turns toward the camera, laughs or speaks, or does not hold the
end pose for a full beat.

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
| S0 | about 60 (2 participants, all 20 scenarios, 1 to 2 takes) | Validate this protocol, the pose signals, the pipeline thresholds and whether the hop is slow enough to keep |
| S1 | about 220, including both test participants completely | Pilot statistics; test set is final from here on |
| S2 | 600 in total (lower bound 400) | Training set |

The S0 participants need not belong to the final ten; if they do, their S0 clips count toward
their totals only when the protocol did not change afterwards.

## Withdrawal

A participant may withdraw at any time. Their registry row is marked `withdrawn`, their files
under `data/` are deleted, and every derived frame, drawing, window and manifest entry is
removed. If they belonged to the frozen split, the split must be redrawn and all models
trained on their data are reported as such.
