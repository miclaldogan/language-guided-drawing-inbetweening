"""Stage 4 (real footage only): pose landmarks for event timing.

python scripts/data/extract_landmarks.py --pose-model pose_landmarker_heavy.task \
    [--data-root data] [--clip CLIP_ID ...]

Needs the "landmarks" extra and the MediaPipe model file, which is not part of the repository.
"""

from __future__ import annotations

import sys
from pathlib import Path

from language_guided_drawing_inbetweening.preprocessing.frames import load_index
from language_guided_drawing_inbetweening.preprocessing.landmarks import (
    LandmarkExtractor,
    save_observations,
)

from _common import clips, parser, setup


def main() -> int:
    p = parser(__doc__)
    p.add_argument("--pose-model", type=Path, required=True)
    p.add_argument("--clip", action="append", help="limit to these clip ids")
    p.add_argument("--force", action="store_true")
    args = p.parse_args()
    layout, _, _ = setup(args)

    extractor = LandmarkExtractor(args.pose_model)
    for clip in clips(layout, args.clip):
        out = layout.landmarks(clip.clip_id)
        if out.is_file() and not args.force:
            continue
        try:
            index = load_index(layout.frames(clip.clip_id))
        except (OSError, ValueError):
            print(f"missing  {clip.clip_id}: run extract_frames.py first", file=sys.stderr)
            continue
        observations = extractor.run(layout.root / "raw" / clip.source_path, index.timestamps_s)
        save_observations(out, observations)
        bodies = sum(obs.pose is not None for obs in observations)
        print(f"landmarks {clip.clip_id}: pose found in {bodies}/{len(observations)} frames")
    return 0


if __name__ == "__main__":
    sys.exit(main())
