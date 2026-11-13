"""Cut one model window out of each measured repetition.

A window is ``window_frames`` frames, each ``frame_step`` sampled frames apart (16 frames at an
effective 5 FPS, 3 s). It is placed so that the whole event chain lies inside it with the
chain centred, keeping at least ``min_margin_frames`` effective frames of neutral pose before
and of held end pose after. A chain that does not fit is not squeezed or re-timed: the
repetition is rejected, because re-timing would change the very thing the model is to learn.

The measured event times are then expressed as fractions of the window, which is exactly the
``span`` format of the motion plan, and the plan is checked with the product's own validator.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from ..data.catalog import Processing
from ..data.config import WindowsConfig
from ..data.manifest import QualityFlag
from ..plan import ACTIONS, IssueCode, MotionPlan, PlanEvent, PlanSource, validate_plan
from .events import Repetition


@dataclass
class WindowSelection:
    frame_indices: tuple[int, ...]  # indices into the sampled frames
    timestamps_s: tuple[float, ...]
    plan: MotionPlan
    flags: list[QualityFlag] = field(default_factory=list)


@dataclass(frozen=True)
class WindowRejection:
    reason: str
    flag: QualityFlag


def window_duration_s(processing: Processing) -> float:
    return (processing.window_frames - 1) * processing.frame_step / processing.sample_fps


def effective_frame_s(processing: Processing) -> float:
    return processing.frame_step / processing.sample_fps


def min_event_s(processing: Processing) -> float:
    """Shortest event that still covers ``min_event_frames`` effective frames."""
    return (processing.min_event_frames - 1) * effective_frame_s(processing)


def select_window(
    repetition: Repetition,
    timestamps_s: Sequence[float],
    processing: Processing,
    config: WindowsConfig,
) -> WindowSelection | WindowRejection:
    step, count = processing.frame_step, processing.window_frames
    span = (count - 1) * step  # sampled frames between the first and last window frame
    total = len(timestamps_s)
    if total <= span:
        return WindowRejection("clip is shorter than one window", QualityFlag.OTHER)

    fps = processing.sample_fps
    chain_start, chain_end = repetition.start_s, repetition.end_s
    margin_s = config.min_margin_frames * effective_frame_s(processing)
    if chain_end - chain_start + 2 * margin_s > window_duration_s(processing) + 1e-9:
        return WindowRejection(
            f"event chain lasts {chain_end - chain_start:.2f} s and does not fit the window",
            QualityFlag.OTHER,
        )

    # Centre the chain, then clamp to the footage and to the margins.
    centre = (chain_start + chain_end) / 2
    first = round((centre - window_duration_s(processing) / 2) * fps)
    earliest = max(0, _ceil((chain_end + margin_s) * fps) - span)
    latest = min(total - 1 - span, _floor((chain_start - margin_s) * fps))
    if earliest > latest:
        return WindowRejection(
            "not enough neutral or held footage around the events", QualityFlag.ENDPOINT_UNSTABLE
        )
    first = min(max(first, earliest), latest)

    indices = tuple(first + i * step for i in range(count))
    stamps = tuple(float(timestamps_s[i]) for i in indices)
    start, length = stamps[0], stamps[-1] - stamps[0]
    events = tuple(
        PlanEvent(
            order=order,
            action=event.action,
            region=ACTIONS[event.action].region,
            span=(
                round((event.start_s - start) / length, 4),
                round((event.end_s - start) / length, 4),
            ),
        )
        for order, event in enumerate(repetition.events, start=1)
    )
    plan = MotionPlan(source=PlanSource.MEASURED, events=events)

    flags = list(repetition.flags)
    for issue in validate_plan(plan):
        flag = {
            IssueCode.SPAN_TOO_SHORT: QualityFlag.EVENT_TOO_SHORT,
            IssueCode.SPAN_ORDER: QualityFlag.SIMULTANEOUS_EVENTS,
        }.get(issue.code, QualityFlag.OTHER)
        if flag not in flags:
            flags.append(flag)
    return WindowSelection(frame_indices=indices, timestamps_s=stamps, plan=plan, flags=flags)


def _ceil(value: float) -> int:
    return int(-(-value // 1)) if abs(value - round(value)) > 1e-9 else round(value)


def _floor(value: float) -> int:
    return int(value // 1) if abs(value - round(value)) > 1e-9 else round(value)
