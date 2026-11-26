"""Draw and freeze the person-disjoint split from the participant registry.

python scripts/data/make_split.py --seed 20261114 [--data-root data] [--freeze]

Needs only <data-root>/raw/participants.jsonl, so run it before any clip is processed. A
frozen split is never overwritten.
"""

from __future__ import annotations

import sys

from language_guided_drawing_inbetweening.data import Participant, SplitManifest
from language_guided_drawing_inbetweening.data.io import read_jsonl
from language_guided_drawing_inbetweening.data.split import SplitError, freeze, make_split

from _common import parser, setup


def main() -> int:
    p = parser(__doc__)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--freeze", action="store_true", help="seal the split with a content hash")
    args = p.parse_args()
    layout, catalog, _ = setup(args)

    if layout.split.is_file():
        current = SplitManifest.model_validate_json(layout.split.read_text("utf-8"))
        if current.frozen:
            print(f"{layout.split} is frozen and will not be replaced", file=sys.stderr)
            return 1
    try:
        manifest = make_split(read_jsonl(layout.participants, Participant), catalog, args.seed)
    except (OSError, SplitError) as exc:
        print(f"cannot build the split: {exc}", file=sys.stderr)
        return 1
    if args.freeze:
        manifest = freeze(manifest)
    layout.split.parent.mkdir(parents=True, exist_ok=True)
    layout.split.write_text(manifest.model_dump_json(indent=1) + "\n", encoding="utf-8")
    for split, members in manifest.participants.items():
        print(f"{split:5s} {' '.join(members)}")
    print(f"held-out pairs: {' '.join(manifest.held_out_pairs)}")
    print(f"{'frozen' if manifest.frozen else 'draft'} split written to {layout.split}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
