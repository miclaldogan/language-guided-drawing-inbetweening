"""How well does the rule-based interpreter read English instructions? (proposal target: 80 %)

    python scripts/evaluation/evaluate_language.py                 # development half
    python scripts/evaluation/evaluate_language.py --final         # also the test half

The sentences (``configs/data/language_eval.v1.json``) were written from the list of motions
alone, by a writer that had not seen the rules. The halves were drawn from a seed before anyone
read the sentences; rules may be changed after looking at mistakes in the development half only.
The catalog's own instructions and paraphrases are scored separately: they were written by the
same project, so they are the easier test.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict

from language_guided_drawing_inbetweening.data import load_catalog
from language_guided_drawing_inbetweening.data.catalog import REPO_ROOT
from language_guided_drawing_inbetweening.plan import ACTIONS, interpret, validate_plan

SENTENCES = REPO_ROOT / "configs/data/language_eval.v1.json"


def one_per_region(actions: list[str]) -> bool:
    """A plan holds one motion per body region; other orders are refused with that reason."""
    regions = [ACTIONS[a].region for a in actions]
    return len(set(regions)) == len(regions) and not {"crouch", "bow"} <= set(actions)


def read(text: str) -> list[str] | None:
    """The order the interpreter reads, or ``None`` when it refuses the instruction."""
    plan = interpret(text).plan
    return None if plan is None else [event.action for event in plan.events]


def shown(text: str) -> bool:
    """Whether the user gets a plan to approve."""
    plan = interpret(text).plan
    return plan is not None and not validate_plan(plan)


def score(items: list[dict]) -> dict:
    motions = [i for i in items if i["actions"]]
    possible = [i for i in motions if one_per_region(i["actions"])]
    others = [i for i in items if not i["actions"]]
    exact = lambda group: sum(read(i["text"]) == i["actions"] for i in group)  # noqa: E731
    part = lambda n, group: {"right": n, "of": len(group),  # noqa: E731
                             "share": round(n / len(group), 3) if group else None}  # fmt: skip
    kinds: dict[str, list[dict]] = defaultdict(list)
    for item in motions:
        kinds[item["kind"]].append(item)
    return {
        "order read exactly": part(exact(motions), motions),
        "order read exactly, plans the system supports": part(exact(possible), possible),
        "wrong plan shown to the user": sum(
            shown(i["text"]) and read(i["text"]) != i["actions"] for i in motions
        ),
        "refused when it should": part(sum(not shown(i["text"]) for i in others), others),
        "by number of motions": {k: part(exact(v), v) for k, v in kinds.items()},
    }


def halves(items: list[dict]) -> tuple[list[dict], list[dict]]:
    """Development and test half, balanced by kind."""
    development, test = [], []
    groups: dict[str, list[dict]] = defaultdict(list)
    for item in items:
        groups[item["kind"]].append(item)
    for kind in sorted(groups):
        group = groups[kind]
        random.Random(f"language-eval-v1/{kind}").shuffle(group)
        cut = len(group) // 2
        development += group[:cut]
        test += group[cut:]
    return development, test


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--final", action="store_true", help="also score the test half")
    parser.add_argument("--mistakes", action="store_true", help="list development mistakes")
    args = parser.parse_args()
    development, test = halves(json.loads(SENTENCES.read_text("utf-8")))
    report = {"development": score(development)}
    if args.final:
        report["test"] = score(test)
    names = {1: "one", 2: "two", 3: "three"}
    catalog = [
        {"text": text, "actions": list(variant.order), "kind": names[len(variant.order)]}
        for pair in load_catalog().pairs
        for variant in pair.variants
        for text in (variant.instruction_en, *variant.paraphrases_en)
    ]
    report["catalog"] = score(catalog)
    print(json.dumps(report, indent=1))
    if args.mistakes:
        for item in development + catalog:
            got = read(item["text"])
            if got != item["actions"]:
                print(f"\n{item['text']}\n  want {item['actions']}\n  got  {got}"
                      f"  {interpret(item['text']).reason}")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
