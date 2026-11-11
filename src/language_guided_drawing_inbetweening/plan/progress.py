"""Render a motion plan into per-region progress curves.

The plan module consumes a ``len(REGION_ORDER) x num_frames`` grid of values in [0, 1]: 0 means
the region is still in the neutral pose, 1 means it has reached the action's end state.
Regions without an event stay at 0. Measured plans carry spans; plans without spans (scenario
labels, LLM output) are rendered with evenly spaced default spans.
"""

from __future__ import annotations

from .schema import WINDOW_FRAMES, MotionPlan
from .vocabulary import REGION_ORDER, Region

# Default timing leaves a short hold at both ends so that the endpoints are static poses.
DEFAULT_LEAD = 0.1


def default_spans(num_events: int, lead: float = DEFAULT_LEAD) -> list[tuple[float, float]]:
    """Split ``[lead, 1 - lead]`` into consecutive equal spans."""
    if num_events == 0:
        return []
    width = (1.0 - 2 * lead) / num_events
    return [(lead + i * width, lead + (i + 1) * width) for i in range(num_events)]


def _smoothstep(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * (3.0 - 2.0 * x)


def render_progress(plan: MotionPlan, num_frames: int = WINDOW_FRAMES) -> dict[Region, list[float]]:
    """Return one progress curve per region, in ``REGION_ORDER``."""
    if num_frames < 2:
        raise ValueError("num_frames must be at least 2")
    events = sorted(plan.events, key=lambda event: event.order)
    if events and any(event.span is None for event in events):
        spans = default_spans(len(events))
    else:
        spans = [event.span for event in events]  # type: ignore[misc]

    times = [i / (num_frames - 1) for i in range(num_frames)]
    curves = {region: [0.0] * num_frames for region in REGION_ORDER}
    for event, (start, end) in zip(events, spans, strict=True):
        curves[event.region] = [_smoothstep((t - start) / (end - start)) for t in times]
    return curves
