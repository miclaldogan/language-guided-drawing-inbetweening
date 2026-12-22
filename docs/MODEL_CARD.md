# Model card

What Cue runs, what was only tried, and what each can be trusted with. Scores and their limits are in
[FINAL_EVALUATION.md](experiments/FINAL_EVALUATION.md).

| Component | Used by the product | Trained here | Follows the plan |
| --- | --- | --- | --- |
| Optical-flow baseline ("Quick preview") | Yes, default and fallback | No | No |
| ToonCrafter | Yes, when a GPU service is set | No, published weights | No |
| Style presets | Yes | No | – |
| Plan interpreter | Yes | No, written rules | It makes the plan |
| Stage-one pose model (`PoseInbetweener`) | No, research only | Yes | Partly |
| Wan 2.1 FLF2V 14B | Only for marked examples in the demo account | No, published weights | No evidence that it does |

## In-betweening

- **Input:** two pictures, scaled to 512x320. **Output:** 16 frames; the first and last are the inputs.
- **Flow baseline:** bends both pictures along the optical flow and blends them. It shows double
  images when the poses are far apart. Median 0.23 s a job on a laptop CPU.
- **ToonCrafter:** about 105 to 130 s a run on an NVIDIA L4 (24 GB). If the service fails, the job is
  made with the baseline and the record says so.
- Every job records the model, its version, the seed and the time taken.

## Plan interpreter

Rules that turn an English sentence into at most three of eleven motions, in order. On the held-out
half of 120 sentences it read 40 of 41 supported ones exactly (97.6 %), and refused 16 of 16 it should
refuse. The sentences come from one automatic writer, so people's own wording may do worse. It reads
English only, allows one motion per body region, and refuses negations. The user sees and approves
every plan.

## Stage-one pose model

Fills 14 poses between two, given one progress curve per body region. On synthetic puppets the plan
decides the order completely; that is a check of the method, not evidence about people. On recordings
of two people it had never seen it was **worse than a straight line** in joint position (0.335 against
0.271 torso lengths), while moving the plan did move the motion. It is not in the product.

## Intended use and limits

For short tests of drawn motion, by someone who looks at the result. Not for depicting real people
without their permission, and not a finished animation tool.

- Cue cannot yet be told **how** the motion happens: the approved plan is stored, not executed.
- One figure, plain background, 16 frames, low resolution.
- No measurement across body types, clothing or skin tones was made; two test people cannot show it.
- Uploaded drawings are not used for training.

## Licences

The licences of the published weights and of the training data behind them are separate from this
repository's code. They, and the licence of this code, must be reviewed before any commercial use;
that review has not been done ([third-party notes](../third_party/README.md)).
