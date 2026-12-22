"""Summarise the user study (docs/experiments/USER_STUDY_TR.md).

    python scripts/evaluation/user_study.py ANSWERS.csv

Columns: kod,g1,g1_s,g2,g2_s,g3,g3_s,s1..s6 (tasks 1/0 with seconds, statements 1 to 5).
"""

import csv
import random
import sys
from statistics import mean, median

TASKS, STATEMENTS = ("g1", "g2", "g3"), ("s1", "s2", "s3", "s4", "s5", "s6")
TARGET_PEOPLE, TARGET_MEAN = 10, 3.5


def interval(values: list[float], rounds: int = 10_000, seed: int = 0) -> tuple[float, float]:
    """95 % bootstrap interval of the mean, people resampled."""
    rng = random.Random(seed)
    means = sorted(mean(rng.choices(values, k=len(values))) for _ in range(rounds))
    return means[int(0.025 * rounds)], means[int(0.975 * rounds) - 1]


def summarise(rows: list[dict[str, str]]) -> dict:
    if not rows:
        raise ValueError("no answers")
    for r in rows:
        for s in STATEMENTS:
            if not 1 <= float(r[s]) <= 5:
                raise ValueError(f"{r['kod']}: {s} must be between 1 and 5, not {r[s]}")
        for t in TASKS:
            if r[t] not in ("0", "1"):
                raise ValueError(f"{r['kod']}: {t} must be 0 or 1, not {r[t]}")
    overall = [mean(float(r[s]) for s in STATEMENTS) for r in rows]
    return {
        "people": len(rows),
        "tasks": {
            t: {
                "done": sum(r[t] == "1" for r in rows),
                "median_s": median(float(r[f"{t}_s"]) for r in rows),
            }
            for t in TASKS
        },
        "statements": {s: round(mean(float(r[s]) for r in rows), 2) for s in STATEMENTS},
        "mean": round(mean(overall), 2),
        "interval": tuple(round(x, 2) for x in interval(overall)),
    }


def main(path: str) -> None:
    with open(path, newline="", encoding="utf-8-sig") as f:
        out = summarise(list(csv.DictReader(f)))
    print(
        f"People: {out['people']}"
        + ("" if out["people"] >= TARGET_PEOPLE else f" (target {TARGET_PEOPLE}: not met)")
    )
    for t, r in out["tasks"].items():
        print(f"{t}: {r['done']}/{out['people']} finished, median {r['median_s']:.0f} s")
    for s, m in out["statements"].items():
        print(f"{s}: {m}")
    print(
        f"Mean {out['mean']} (95 % interval {out['interval'][0]} to {out['interval'][1]}), "
        f"target {TARGET_MEAN}"
    )


if __name__ == "__main__":
    main(sys.argv[1])
