"""Train and evaluate the stage-one pose inbetweener under the controlled comparison.

Conditions, mirroring the comparison promised in the proposal:

- ``linear``     no learning: straight-line interpolation between the two poses.
- ``endpoints``  learned, sees the two poses only (plan input zeroed).
- ``plan``       learned, sees the two poses and the plan.
- ``shuffled``   identical to ``plan`` in architecture and capacity, but trained with plans
                 swapped between samples, so the plan input carries no information. It
                 separates "the plan helps" from "more inputs help".

Two questions are asked of every output. How far are the joints from the recorded motion?
And does the motion perform the plan's actions in the plan's order? The trained ``plan``
model is also driven with a reversed plan, to see whether it follows what it is told rather
than what it has seen.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass

import numpy as np
import torch

from ..data.manifest import Split
from ..data.pose import PoseWindow
from ..evaluation.order import follows_plan, timing_error
from ..models.pose_inbetween import PoseInbetweener, linear_inbetween, plan_progress
from ..plan import MotionPlan, PlanEvent, PlanSource

CONDITIONS = ("endpoints", "plan", "shuffled")


@dataclass(frozen=True)
class TrainConfig:
    epochs: int = 300
    batch_size: int = 64
    learning_rate: float = 2e-3
    velocity_weight: float = 1.0
    seed: int = 0


def reversed_plan(plan: MotionPlan) -> MotionPlan:
    """The same actions and time slots, performed in the opposite order."""
    events = sorted(plan.events, key=lambda event: event.order)
    spans = [event.span for event in events]
    return MotionPlan(
        source=PlanSource.CONTROL,
        events=tuple(
            PlanEvent(order=i + 1, action=event.action, region=event.region, span=spans[i])
            for i, event in enumerate(reversed(events))
        ),
    )


def _tensors(windows: Sequence[PoseWindow], use_plan: bool):
    poses = torch.from_numpy(np.stack([w.poses.reshape(len(w.poses), -1) for w in windows]))
    progress = torch.from_numpy(
        np.stack([plan_progress(w.plan if use_plan else None) for w in windows])
    )
    return poses, progress


def train(
    windows: Sequence[PoseWindow], condition: str, config: TrainConfig | None = None
) -> PoseInbetweener:
    """Fit one model on the training windows of ``windows``."""
    if condition not in CONDITIONS:
        raise ValueError(f"unknown condition: {condition}")
    config = config or TrainConfig()
    torch.manual_seed(config.seed)
    rng = random.Random(config.seed)

    train_set = [w for w in windows if w.split is Split.TRAIN]
    poses, progress = _tensors(train_set, use_plan=condition != "endpoints")
    model = PoseInbetweener()
    optimizer = torch.optim.AdamW(model.parameters(), lr=config.learning_rate, weight_decay=1e-4)
    steps = config.epochs * max(1, len(train_set) // config.batch_size + 1)
    schedule = torch.optim.lr_scheduler.OneCycleLR(
        optimizer, config.learning_rate, total_steps=steps
    )

    model.train()
    order = list(range(len(train_set)))
    for _ in range(config.epochs):
        rng.shuffle(order)
        for at in range(0, len(order), config.batch_size):
            index = torch.tensor(order[at : at + config.batch_size])
            target = poses[index]
            plan_input = progress[index]
            if condition == "shuffled":
                plan_input = plan_input[torch.randperm(len(index))]
            output = model(target[:, 0], target[:, -1], plan_input)
            loss = torch.mean((output - target) ** 2)
            velocity = (output[:, 1:] - output[:, :-1]) - (target[:, 1:] - target[:, :-1])
            loss = loss + config.velocity_weight * torch.mean(velocity**2)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            schedule.step()
    return model.eval()


@dataclass(frozen=True)
class Scores:
    windows: int
    joint_error: float  # mean distance to the recorded joints, in torso lengths
    order_accuracy: float  # share of windows performing the plan's order
    timing_error: float | None  # mean |measured - planned| event midpoint, window fractions

    def as_dict(self) -> dict:
        return asdict(self)


Generator = Callable[[PoseWindow, MotionPlan], np.ndarray]


def evaluate(
    windows: Sequence[PoseWindow],
    generate: Generator,
    *,
    plan_of: Callable[[PoseWindow], MotionPlan] = lambda window: window.plan,
) -> Scores:
    """Score a generator. ``plan_of`` chooses the plan it is given and judged against."""
    errors, correct, timing = [], [], []
    for window in windows:
        plan = plan_of(window)
        output = generate(window, plan)
        errors.append(float(np.linalg.norm(output - window.poses, axis=-1).mean()))
        correct.append(follows_plan(output, plan))
        gap = timing_error(output, plan)
        if gap is not None:
            timing.append(gap)
    return Scores(
        windows=len(windows),
        joint_error=round(float(np.mean(errors)), 4),
        order_accuracy=round(float(np.mean(correct)), 4),
        timing_error=round(float(np.mean(timing)), 4) if timing else None,
    )


def linear_generator(window: PoseWindow, _: MotionPlan) -> np.ndarray:
    return linear_inbetween(window.poses[0], window.poses[-1])


def model_generator(model: PoseInbetweener, use_plan: bool = True) -> Generator:
    def generate(window: PoseWindow, plan: MotionPlan) -> np.ndarray:
        return model.generate(window.poses[0], window.poses[-1], plan if use_plan else None)

    return generate
