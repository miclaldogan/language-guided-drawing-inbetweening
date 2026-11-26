"""Audit the window manifest before training: leakage, coverage and near-duplicates.

python scripts/data/check_dataset.py [--data-root data]

Exits non-zero when a window is in the wrong group, a held-out pair reached training, or
conditioning frames nearly repeat across groups.
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict

import cv2

from language_guided_drawing_inbetweening.data import SplitManifest, WindowRecord
from language_guided_drawing_inbetweening.data.dedup import cross_split_duplicates, dhash
from language_guided_drawing_inbetweening.data.io import read_jsonl
from language_guided_drawing_inbetweening.data.split import leakage_report

from _common import parser, setup


def main() -> int:
    args = parser(__doc__).parse_args()
    layout, catalog, config = setup(args)
    windows = read_jsonl(layout.windows_manifest, WindowRecord)
    split = SplitManifest.model_validate_json(layout.split.read_text("utf-8"))
    problems = leakage_report(windows, split)
    if not split.frozen:
        problems.append("the split is not frozen")

    coverage: dict[str, Counter] = defaultdict(Counter)
    for window in windows:
        scenario = window.clip_id.split("_")[1]
        coverage[scenario][window.split.value] += 1
    print(f"{len(windows)} windows; planned by the catalog: {catalog.planned_windows}")
    print("scenario  train  val  test")
    for variant in catalog.variants:
        counts = coverage[variant.id]
        print(f"{variant.id:8s}  {counts['train']:5d}  {counts['val']:3d}  {counts['test']:4d}")
        pair = variant.id.split("-")[0]
        if pair in split.held_out_pairs and (counts["train"] or counts["val"]):
            problems.append(f"{variant.id}: held-out pair appears in train or val")

    hashes, groups = {}, {}
    for window in windows:
        line_dir = layout.root / window.line_frames_dir
        first, last = (cv2.imread(str(line_dir / name), 0) for name in ("00.png", "15.png"))
        if first is None or last is None:
            problems.append(f"{window.window_id}: line frames are missing")
            continue
        size = config.dedup.hash_size
        hashes[window.window_id] = [dhash(first, size), dhash(last, size)]
        groups[window.window_id] = window.split
    duplicates = cross_split_duplicates(hashes, groups, config.dedup.max_distance)
    for dup in duplicates:
        problems.append(
            f"near-duplicate endpoints across groups: {dup.window_a} / {dup.window_b}"
            f" (distance {dup.distance})"
        )

    for problem in problems:
        print(f"PROBLEM  {problem}", file=sys.stderr)
    print("clean" if not problems else f"{len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
