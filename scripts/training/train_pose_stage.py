"""Stage one experiment: train the pose inbetweener under every condition and compare.

python scripts/training/train_pose_stage.py --synthetic            # puppet data, no recordings
python scripts/training/train_pose_stage.py --data-root data        # recorded windows + landmarks
python scripts/training/train_pose_stage.py --data-root data --final  # also score the test set

Validation scores are for development. The test set, including the held-out order pairs, is
scored only with ``--final``; do not tune anything on what that prints. Needs the "train" extra.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import torch

from language_guided_drawing_inbetweening.data import Participant, Sex, Split, load_catalog
from language_guided_drawing_inbetweening.data.pose import (
    recorded_pose_windows,
    synthetic_pose_windows,
)
from language_guided_drawing_inbetweening.data.split import freeze, make_split
from language_guided_drawing_inbetweening.training.pose_stage import (
    CONDITIONS,
    TrainConfig,
    evaluate,
    linear_generator,
    model_generator,
    reversed_plan,
    train,
)


def synthetic_windows(catalog, seed: int):
    design = catalog.design
    people = [
        Participant(
            participant_id=f"PT{n:02d}",
            sex=Sex.FEMALE if n <= design.participants_by_sex.female else Sex.MALE,
            consent_ref="synthetic",
            consent_scope=("pipeline-test",),
        )
        for n in range(1, design.participants + 1)
    ]
    split = freeze(make_split(people, catalog, seed))
    return synthetic_pose_windows(catalog, people, split, seed)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--synthetic", action="store_true")
    source.add_argument("--data-root", type=Path)
    parser.add_argument("--final", action="store_true", help="also score the test set")
    parser.add_argument("--epochs", type=int, default=TrainConfig.epochs)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path, default=Path("artifacts/pose_stage"))
    args = parser.parse_args()

    catalog = load_catalog()
    if args.synthetic:
        windows = synthetic_windows(catalog, args.seed)
        data = "synthetic puppet"
    else:
        windows, skipped = recorded_pose_windows(args.data_root, catalog.processing.sample_fps)
        for line in skipped:
            print(f"skipped  {line}", file=sys.stderr)
        data = str(args.data_root)
    by_split = {split: [w for w in windows if w.split is split] for split in Split}
    if not by_split[Split.TRAIN] or not by_split[Split.VAL]:
        print("need training and validation windows", file=sys.stderr)
        return 1

    held_out = set(catalog.design.held_out_pairs)
    subsets = {"val": by_split[Split.VAL]}
    if args.final:
        test = by_split[Split.TEST]
        subsets["test: trained pairs"] = [
            w for w in test if w.scenario_id.split("-")[0] not in held_out
        ]
        subsets["test: held-out pairs"] = [
            w for w in test if w.scenario_id.split("-")[0] in held_out
        ]

    config = TrainConfig(epochs=args.epochs, seed=args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    generators = {"linear": (linear_generator, None)}
    for condition in CONDITIONS:
        print(f"training {condition} ...", flush=True)
        model = train(windows, condition, config)
        torch.save(model.state_dict(), args.out / f"{condition}.pt")
        generators[condition] = (model_generator(model, use_plan=condition != "endpoints"), None)
        if condition == "plan":
            generators["plan, given the reversed plan"] = (
                model_generator(model),
                lambda window: reversed_plan(window.plan),
            )
            generators["plan, given no plan"] = (model_generator(model, use_plan=False), None)

    report = {
        "data": data,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "config": {"epochs": config.epochs, "seed": config.seed},
        "windows": {split.value: len(items) for split, items in by_split.items()},
        "scores": {},
    }
    for subset, items in subsets.items():
        if not items:
            continue
        print(f"\n{subset} ({len(items)} windows)")
        print(f"{'condition':32s} {'joint error':>11s} {'order':>7s} {'timing':>7s}")
        report["scores"][subset] = {}
        for name, (generate, plan_of) in generators.items():
            scores = (
                evaluate(items, generate, plan_of=plan_of) if plan_of else evaluate(items, generate)
            )
            report["scores"][subset][name] = scores.as_dict()
            timing = "-" if scores.timing_error is None else f"{scores.timing_error:.3f}"
            print(
                f"{name:32s} {scores.joint_error:11.3f} {scores.order_accuracy:7.1%} {timing:>7s}"
            )
    (args.out / "report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(f"\nreport and weights written to {args.out}")
    if args.synthetic:
        print("Synthetic data: this checks the method and the code, not real performance.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
