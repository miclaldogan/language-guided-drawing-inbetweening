"""Stage 3: turn the extracted frames into line drawings (XDoG + flow stabilisation).

python scripts/data/make_lineart.py [--data-root data] [--clip CLIP_ID ...] [--force]

Prints one flicker score per clip before and after stabilisation; lower is steadier.
"""

from __future__ import annotations

import sys

from language_guided_drawing_inbetweening.preprocessing.frames import load_index
from language_guided_drawing_inbetweening.stylization.render import load_report, render_clip

from _common import clips, parser, setup


def main() -> int:
    p = parser(__doc__)
    p.add_argument("--clip", action="append", help="limit to these clip ids")
    p.add_argument("--force", action="store_true")
    args = p.parse_args()
    layout, _, config = setup(args)

    missing = 0
    for clip in clips(layout, args.clip):
        frames_dir, out = layout.frames(clip.clip_id), layout.lineart(clip.clip_id)
        try:
            index = load_index(frames_dir)
        except (OSError, ValueError):
            if clip.status.value != "rejected":
                print(f"missing  {clip.clip_id}: run extract_frames.py first", file=sys.stderr)
                missing += 1
            continue
        previous = load_report(out)
        current = (
            previous is not None
            and previous.source_sha256 == index.source_sha256
            and previous.lineart_version == config.lineart.version
        )
        if current and not args.force:
            continue
        report = render_clip(frames_dir, out, config.lineart)
        print(
            f"lineart  {clip.clip_id}: ink {report.ink_ratio_mean:.3f}, flicker"
            f" {report.flicker_raw:.4f} -> {report.flicker_stabilized:.4f}"
        )
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
