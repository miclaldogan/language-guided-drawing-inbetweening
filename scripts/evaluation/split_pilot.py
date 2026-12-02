"""Freeze which pilot clips are kept for testing: python scripts/evaluation/split_pilot.py

Clips are ordered by the hash of their content, so nobody picks the easy ones. c10 was used to
tune the drawing style and may never be a test clip. One performer recorded all clips: the test
clips are unseen recordings, not unseen people.
"""

import json

from language_guided_drawing_inbetweening.data.catalog import REPO_ROOT

TUNED = {"c10"}
clips = {
    p.parent.name: json.loads(p.read_text(encoding="utf-8"))["sha256"]
    for p in sorted((REPO_ROOT / "data/processed/pilot").glob("c??/stats.json"))
}
order = sorted((c for c in clips if c not in TUNED), key=clips.get)
n = round(len(clips) / 5)
split = {
    "test": sorted(order[:n]),
    "validation": sorted(order[n : 2 * n]),
    "development": sorted(order[2 * n :] + list(TUNED)),
}
out = REPO_ROOT / "docs/dataset/PILOT_SPLIT.json"
out.write_text(json.dumps({"split": split, "sha256": clips}, indent=1) + "\n", encoding="utf-8")
print(split)
