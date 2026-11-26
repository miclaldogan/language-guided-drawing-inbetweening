"""Stage 5: measure events, place one 16-frame window per repetition, write the window manifest.

python scripts/data/build_windows.py [--data-root data] [--allow-draft-split]

Uses accepted clips only. Every clip or repetition that is left out is listed with its reason.
"""

from __future__ import annotations

import sys
from collections import Counter

from language_guided_drawing_inbetweening.data import SplitManifest
from language_guided_drawing_inbetweening.data.io import write_jsonl
from language_guided_drawing_inbetweening.preprocessing.build import BuildResult, build_clip

from _common import clips, parser, setup


def main() -> int:
    p = parser(__doc__)
    p.add_argument("--allow-draft-split", action="store_true", help="for dry runs before freezing")
    args = p.parse_args()
    layout, catalog, config = setup(args)

    try:
        split = SplitManifest.model_validate_json(layout.split.read_text("utf-8"))
    except OSError:
        print("no split found: run make_split.py first", file=sys.stderr)
        return 1
    if not split.frozen and not args.allow_draft_split:
        print("the split is not frozen; freeze it or pass --allow-draft-split", file=sys.stderr)
        return 1

    total = BuildResult()
    for clip in clips(layout):
        result = build_clip(clip, catalog, config, split, layout)
        total.windows += result.windows
        total.dropped += result.dropped
    write_jsonl(layout.windows_manifest, total.windows)

    for item in total.dropped:
        where = item.clip_id if item.rep is None else f"{item.clip_id} rep {item.rep}"
        print(f"dropped  {where}: {item.reason}", file=sys.stderr)
    by_split = Counter(window.split.value for window in total.windows)
    print(f"{len(total.windows)} windows written to {layout.windows_manifest}")
    print("  " + ", ".join(f"{name} {by_split.get(name, 0)}" for name in ("train", "val", "test")))
    print(f"  dropped {len(total.dropped)}; planned by the catalog: {catalog.planned_windows}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
