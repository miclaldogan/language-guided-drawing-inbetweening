"""Create a synthetic recording session to try the pipeline without participants.

python scripts/data/make_synthetic_session.py --data-root /tmp/cue-synth [--scenarios PR01-A PR09-B]

Writes puppet videos, their ground-truth signals and a made-up participant registry in the
layout the real stages expect. Never point this at a data root that holds real recordings.
"""

from __future__ import annotations

import sys

import numpy as np

from language_guided_drawing_inbetweening.data import Participant, Sex, make_clip_id
from language_guided_drawing_inbetweening.data.io import write_jsonl
from language_guided_drawing_inbetweening.preprocessing.synthetic import (
    sample_signals,
    scenario_timeline,
    write_clip,
    write_signals,
)

from _common import parser, setup


def main() -> int:
    p = parser(__doc__)
    p.add_argument("--scenarios", nargs="+", default=["PR01-A", "PR01-B", "PR09-A", "PR09-B"])
    p.add_argument("--takes", type=int, default=1)
    p.add_argument("--noise", type=float, default=0.01)
    args = p.parse_args()
    layout, catalog, _ = setup(args)

    if layout.participants.exists() or layout.clips_manifest.exists():
        print(f"{layout.root} already holds a dataset; refusing to write into it", file=sys.stderr)
        return 1

    design = catalog.design
    people = [
        Participant(
            participant_id=f"PT{n:02d}",
            sex=Sex.FEMALE if n <= design.participants_by_sex.female else Sex.MALE,
            consent_ref="synthetic",
            consent_scope=("pipeline-test",),
        )
        for n in range(1, design.participants + 1)
    ]
    write_jsonl(layout.participants, people)

    session = layout.root / "raw" / "synthetic-session"
    session.mkdir(parents=True, exist_ok=True)
    (session / "session.yaml").write_text(
        "session_id: SYNTHETIC\nrecorded_on: 2026-01-01\ndevice: synthetic-puppet\n", "utf-8"
    )
    fps = catalog.processing.sample_fps
    beat_s = 60.0 / catalog.recording.tempo_bpm
    count = 0
    for person in people:
        for scenario_id in args.scenarios:
            for take in range(1, args.takes + 1):
                clip_id = make_clip_id(person.participant_id, scenario_id, take)
                timeline = scenario_timeline(
                    catalog.variant(scenario_id).order,
                    fps=catalog.recording.fps,
                    reps=design.reps_per_take,
                    beat_s=beat_s,
                )
                write_clip(session / f"{clip_id}.mp4", timeline, fps=catalog.recording.fps)
                # Signals carry their own timestamps and are resampled onto the frame grid
                # later, so they only need to cover the clip.
                stamps = [round(i / fps, 6) for i in range(int(timeline.times_s[-1] * fps) + 3)]
                signals = sample_signals(timeline, np.array(stamps), noise=args.noise, seed=count)
                write_signals(layout.signals(clip_id), stamps, signals)
                count += 1
    print(f"{count} synthetic clips for {len(people)} made-up participants in {session}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
