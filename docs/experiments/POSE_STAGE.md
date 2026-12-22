# Stage one: plan to pose

Status: **proposed change of method, implemented and checked on synthetic data only.** It has
not been approved by the supervisor and has not seen a recorded person.

## Why split the model in two

The submitted proposal conditions the video model directly on the motion plan (a LoRA plus a
plan module inside ToonCrafter). Three things make that fragile:

- The dataset gives 576 training windows. That is very little for teaching a pretrained video
  model a new conditioning path, and plenty for learning how nine landmarks move.
- The public ToonCrafter repository documents inference only. Whether its code can be
  trained as-is is unknown, and renting a 24 GB GPU is not yet arranged.
- Order has to be measured. On poses it is a direct calculation; on generated drawings it
  first needs a pose detector that works on line art.

With full-body scenes the body pose is a natural intermediate. The model becomes:

1. **Plan to pose** (this document). Start pose, end pose and the motion plan in; the sixteen
   poses in between out. Small, trains on a laptop CPU in about a minute.
2. **Pose to drawing** (not built). The pose sequence and the two keyframe drawings in;
   sixteen drawings out. This is where ToonCrafter or another pretrained model comes in,
   guided by the skeleton instead of being asked to understand order.

Everything the project claims about order control is decided, and can be measured, in stage
one. Stage two only has to draw what it is shown.

## Model

`PoseInbetweener` (`models/pose_inbetween.py`): a three-layer Transformer over the sixteen
frames, about 230 thousand parameters. Each frame's input is the start pose, the end pose,
the frame's time and one progress value per body region taken from the plan (0 = region still
in its start pose, 1 = arrived). The output is a correction added to the straight line
between the two poses, zeroed at both ends, so an untrained model is exactly linear
interpolation and the first and last frame always equal the inputs.

A pose is nine landmarks (nose, ears, shoulders, wrists, hips). Ankles are left out because
most recordings are framed above the knee (in the 2026-12-03 pilots ankles were visible in
about one frame in ten). Each window is expressed relative to its own first frame: origin at
the hip midpoint, unit the torso length.

## Comparison

The conditions keep the structure promised in the proposal:

| Condition | Trained | Sees | What it isolates |
| --- | --- | --- | --- |
| `linear` | no | two poses | Reference without learning |
| `endpoints` | yes | two poses | What the endpoints alone allow |
| `plan` | yes | two poses + plan | The proposed model |
| `shuffled` | yes | two poses + plans swapped between samples | Same capacity, no plan information |

The trained `plan` model is additionally run with the reversed plan and with no plan.

Two measurements, both on poses (`evaluation/order.py`):

- **Order accuracy**: share of windows in which the generated motion performs the given
  plan's actions in the given plan's order. An action "happens" where its signal crosses the
  halfway point between its first-frame and last-frame value. Two actions that cross within
  2 % of the window count as simultaneous, which is wrong.
- **Joint error**: mean distance between generated and recorded landmarks, in torso lengths.
- **Timing error**: mean difference between measured and planned event midpoints, as a
  fraction of the window.

## Synthetic check

`python scripts/training/train_pose_stage.py --synthetic --final --seed 0`

The data is the stick-figure puppet: ten made-up performers with different proportions,
every catalog scene, every repetition with its own durations, pauses and easing, split by
person exactly as the real data will be (576 / 192 / 240 windows). Numbers below are for
the nine-point format (no ankles), rerun on 2026-12-04.

**These numbers show that the method and the code behave as designed. They are not evidence
of how the model performs on people.** Puppet motion follows a formula; real motion does not.

| Condition | Val order | Test order, trained pairs | Test order, held-out pairs | Test joint error, trained / held-out |
| --- | --- | --- | --- | --- |
| `linear` | 0.0 % | 0.5 % | 0.0 % | 0.328 / 0.378 |
| `endpoints` | 47.9 % | 43.2 % | 50.0 % | 0.291 / 0.330 |
| `shuffled` | 46.9 % | 47.9 % | 47.9 % | 0.288 / 0.316 |
| `plan` | 100 % | 100 % | 100 % | 0.024 / 0.127 |
| `plan`, reversed plan given | 100 % | 100 % | 100 % | (not comparable) |
| `plan`, no plan given | 47.4 % | 45.8 % | 50.0 % | 0.530 / 0.574 |

Reading:

- Both versions of a pair share their endpoints, so a model without the plan can only guess;
  `endpoints` and `shuffled` stay at about one half and produce a blur of the two orders.
- `shuffled` matches `endpoints`, so the gain of `plan` comes from the information in the
  plan and not from the extra input.
- Given the reversed plan, the model performs the reversed order. It follows the instruction
  rather than replaying the order it saw for those poses.
- On the held-out pairs (action combinations never trained) the order is still right, but
  the joint error is about five times higher; in the drawn sequences the hop's arc is
  flattened. Order transfers to new combinations more easily than the exact motion does.

Results of the same model on recorded people are in [FINAL_EVALUATION.md](FINAL_EVALUATION.md), section 3; they are much weaker.

## What this does not show

- Anything about recorded people: landmark noise, hidden far-side limbs, individual ways of
  moving, or motions that are not smooth ramps.
- Anything about drawings.
- That one deterministic output per plan is enough. Where several motions fit a plan the
  model returns their average; a generative model may be needed later.
- That region-level progress is the right plan encoding once two actions of one region need
  to be told apart by something other than the end pose.

## Next

1. Record one person (the project owner) playing the ten scenes; run landmarks; check that
   pose detection works side-on and that the order metric agrees with the eye.
2. Retrain on S0 windows with `--data-root`; expect clearly worse numbers than above.
3. Decide stage two after a ToonCrafter trial with skeleton or sketch guidance.
4. Put the change of method to the supervisor together with the other two scope changes.
