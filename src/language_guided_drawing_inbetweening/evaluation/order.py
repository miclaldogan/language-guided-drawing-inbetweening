"""Was the motion performed in the requested order, and when?

The measurement runs on poses, real or generated, with the same per-action signals the data
pipeline uses. In a window every action goes once from its start value to its end value, so
its progress is the signal rescaled to run from 0 at the first frame to 1 at the last. An
action "happens" where that progress crosses one half; the order of those crossings is the
performed order. The 10 % and 90 % crossings give the span, comparable with the plan's.

Nothing here looks at pixels. Measuring order on drawings needs a pose detector that works on
line art, which is a separate, still open, question.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ..data.pose import to_observations
from ..plan import MotionPlan
from ..preprocessing.signals import compute_signals

# Crossings closer together than this fraction of the window count as simultaneous.
TIE = 0.02


@dataclass(frozen=True)
class MeasuredAction:
    action: str
    middle: float  # fraction of the window at which progress crosses one half
    span: tuple[float, float]  # 10 % and 90 % crossings


def _crossing(progress: np.ndarray, level: float) -> float:
    """First crossing of ``level`` as a fraction of the window, linearly interpolated."""
    above = np.nonzero(progress >= level)[0]
    if len(above) == 0:
        return 1.0
    i = int(above[0])
    if i == 0:
        return 0.0
    step = progress[i] - progress[i - 1]
    fraction = (level - progress[i - 1]) / step if step > 1e-12 else 0.0
    return float((i - 1 + fraction) / (len(progress) - 1))


def measure(poses: np.ndarray, actions: Sequence[str]) -> list[MeasuredAction] | None:
    """Timing of each action in a pose window, or ``None`` if an action does not happen."""
    signals = compute_signals(to_observations(poses), list(actions))
    measured = []
    for action in actions:
        values = signals[action]
        swing = values[-1] - values[0]
        if not np.isfinite(values).all() or abs(swing) < 1e-6:
            return None
        progress = (values - values[0]) / swing
        measured.append(
            MeasuredAction(
                action,
                _crossing(progress, 0.5),
                (_crossing(progress, 0.1), _crossing(progress, 0.9)),
            )
        )
    return measured


def performed_order(poses: np.ndarray, actions: Sequence[str]) -> tuple[str, ...] | None:
    """Actions sorted by when they happen; ``None`` when two of them cannot be told apart."""
    measured = measure(poses, actions)
    if measured is None:
        return None
    ranked = sorted(measured, key=lambda item: item.middle)
    gaps = [b.middle - a.middle for a, b in zip(ranked, ranked[1:], strict=False)]
    if any(gap < TIE for gap in gaps):
        return None
    return tuple(item.action for item in ranked)


def follows_plan(poses: np.ndarray, plan: MotionPlan) -> bool:
    """True when the motion performs the plan's actions in the plan's order."""
    return performed_order(poses, plan.action_order) == plan.action_order


def timing_error(poses: np.ndarray, plan: MotionPlan) -> float | None:
    """Mean absolute difference between measured and planned event midpoints (window fractions)."""
    measured = measure(poses, plan.action_order)
    if measured is None or any(event.span is None for event in plan.events):
        return None
    planned = {event.action: sum(event.span) / 2 for event in plan.events}  # type: ignore[arg-type]
    return float(np.mean([abs(sum(m.span) / 2 - planned[m.action]) for m in measured]))
