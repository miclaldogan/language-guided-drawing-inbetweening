"""Stage 2: sample every registered clip at the catalog rate and crop to the model frame.

python scripts/data/extract_frames.py [--data-root data] [--clip CLIP_ID ...] [--force]
"""

from __future__ import annotations

import sys

from language_guided_drawing_inbetweening.data import ReviewStatus
from language_guided_drawing_inbetweening.preprocessing.frames import extract_frames, is_current
from language_guided_drawing_inbetweening.preprocessing.probe import ProbeError

from _common import clips, parser, setup


def main() -> int:
    p = parser(__doc__)
    p.add_argument("--clip", action="append", help="limit to these clip ids")
    p.add_argument("--force", action="store_true", help="redo clips that are already current")
    args = p.parse_args()
    layout, catalog, config = setup(args)

    done = skipped = failed = 0
    for clip in clips(layout, args.clip):
        if clip.status is ReviewStatus.REJECTED:
            continue
        out = layout.frames(clip.clip_id)
        if not args.force and is_current(out, clip.sha256, config.extract):
            skipped += 1
            continue
        try:
            index = extract_frames(
                layout.root / "raw" / clip.source_path,
                out,
                src_width=clip.width,
                src_height=clip.height,
                source_sha256=clip.sha256,
                processing=catalog.processing,
                config=config.extract,
            )
        except ProbeError as exc:
            print(f"failed   {clip.clip_id}: {exc}", file=sys.stderr)
            failed += 1
            continue
        print(f"frames   {clip.clip_id}: {len(index.timestamps_s)}")
        done += 1
    print(f"extracted {done}, up to date {skipped}, failed {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
