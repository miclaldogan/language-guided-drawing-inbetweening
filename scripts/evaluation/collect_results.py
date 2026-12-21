"""Put the scores of the real-data experiments into one small, shareable file.

    python scripts/evaluation/collect_results.py      -> docs/experiments/real_data_results.json

The runs themselves (scripts/experiments/) read and write git-ignored folders, because their
inputs are recordings of people. Only averages leave those folders: no pictures, no clip names,
no descriptions of a participant.
"""

import json
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "data/interim/labels/train_plan_v2.json"
STYLE = ROOT / "data/interim/external/style100_transfer_9pt.json"
TOON = ROOT / "data/processed/stage2_tooncrafter/scores.json"
WAN = ROOT / "data/processed/b1/scores.json"
OUT = ROOT / "docs/experiments/real_data_results.json"


def toon() -> dict:
    """Chamfer distance in pixels at 240x320; people the pose model was trained on apart."""
    rows = json.loads(TOON.read_text())
    methods = [k for k, v in rows[0].items() if isinstance(v, int | float) and k != "window"]
    seen = [r for i, r in enumerate(rows) if i in (1, 2)]
    new = [r for i, r in enumerate(rows) if i not in (1, 2)]
    return {
        name: {m: round(mean(r[m] for r in part), 2) for m in methods} | {"windows": len(part)}
        for name, part in (
            ("people new to stage one", new),
            ("people stage one was trained on", seen),
        )
    }


def wan() -> dict:
    """The same two pictures with and without the sentence, scored on the body pose."""
    rows = json.loads(WAN.read_text())
    found = {c: [r for r in rows if "joint_error" in r[c]] for c in ("plain", "text")}
    both = [r for r in found["plain"] if r in found["text"]]
    conditions = {
        "straight line": "straight_line",
        "Wan, pictures only": "plain",
        "Wan, with sentence": "text",
    }
    return {
        "windows": len(rows),
        "pose found in every frame": {
            "pictures only": len(found["plain"]),
            "with sentence": len(found["text"]),
        },
        "windows scored under every condition": len(both),
        "scores": {
            name: {
                m: round(mean(r[key][m] for r in both), 3) for m in ("joint_error", "timing_error")
            }
            for name, key in conditions.items()
        },
        "sentence better than pictures only": {
            m: sum(r["text"][m] < r["plain"][m] for r in both)
            for m in ("joint_error", "timing_error")
        },
    }


if __name__ == "__main__":
    report = {
        "stage one, plan to pose": json.loads(PLAN.read_text()),
        "stage one, 100STYLE transfer": json.loads(STYLE.read_text()),
        "stage two, ToonCrafter": toon(),
        "Wan 2.1 FLF2V 14B": wan(),
    }
    OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    print("wrote", OUT.relative_to(ROOT))
