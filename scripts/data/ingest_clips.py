"""Stage 1: register the recordings under <data-root>/raw in the clip manifest.

python scripts/data/ingest_clips.py [--data-root data] [--accept-all]

Re-running is safe: existing records and their review decisions are kept. ``--accept-all``
marks pending clips as accepted without a human look; it exists for synthetic data only.
"""

from __future__ import annotations

import sys

from language_guided_drawing_inbetweening.data import ClipRecord, ReviewStatus
from language_guided_drawing_inbetweening.data.io import read_jsonl, write_jsonl
from language_guided_drawing_inbetweening.preprocessing.ingest import ingest

from _common import parser, setup


def main() -> int:
    p = parser(__doc__)
    p.add_argument("--accept-all", action="store_true")
    args = p.parse_args()
    layout, catalog, _ = setup(args)

    manifest = layout.clips_manifest
    existing = read_jsonl(manifest, ClipRecord) if manifest.is_file() else []
    result = ingest(layout.root / "raw", catalog, existing)
    records = result.clips
    if args.accept_all:
        records = [
            clip.model_copy(update={"status": ReviewStatus.ACCEPTED})
            if clip.status is ReviewStatus.PENDING
            else clip
            for clip in records
        ]
    write_jsonl(manifest, records)

    for issue in result.issues:
        print(f"skipped  {issue.path}: {issue.reason}", file=sys.stderr)
    for clip in records:
        if clip.notes:
            print(f"note     {clip.clip_id}: {clip.notes}")
    print(f"{len(records)} clips in {manifest} ({len(records) - len(existing)} new)")
    print(f"planned by the catalog: {catalog.planned_clips}")
    return 1 if result.issues else 0


if __name__ == "__main__":
    sys.exit(main())
