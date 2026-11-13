"""Find when each scripted motion happens in a recording.

Input is one raw signal per action, sampled at the extraction rate, where a larger value means
"closer to the action's end state" (see :mod:`.signals`). A clip contains the scenario several
times: neutral, the events in order, a held end pose, back to neutral.

Each signal is smoothed and rescaled so that the clip's neutral level is 0 and its end-state
level is 1. An event is a rise from ``low`` to ``high``; the detector re-arms once the signal
falls back below ``low``, which is what separates the repetitions. The ``k``-th rise of every
action belongs to repetition ``k``.

Nothing here knows about landmarks, so the logic is tested on synthetic curves. Whether the
proposed signals behave like this on real people is the open question for the S0 pilot.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from ..data.config import EventsConfig
from ..data.manifest import QualityFlag

# A held end pose may sag this far below ``high`` (normalised units) and still count as held.
HOLD_TOLERANCE = 0.25


@dataclass(frozen=True)
class MeasuredEvent:
    action: str
    start_s: float
    end_s: float

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s


@dataclass
class Repetition:
    rep: int  # 1-based
    events: list[MeasuredEvent]  # sorted by start time
    flags: list[QualityFlag] = field(default_factory=list)

    @property
    def order(self) -> tuple[str, ...]:
        return tuple(event.action for event in self.events)

    @property
    def start_s(self) -> float:
        return self.events[0].start_s

    @property
    def end_s(self) -> float:
        return max(event.end_s for event in self.events)


@dataclass
class ClipEvents:
    repetitions: list[Repetition]
    flags: list[QualityFlag] = field(default_factory=list)  # clip-level problems
    notes: list[str] = field(default_factory=list)


def normalize(signal: np.ndarray, config: EventsConfig) -> np.ndarray:
    """Smooth, then map the clip's neutral level to 0 and its end-state level to 1."""
    values = np.asarray(signal, dtype=np.float64)
    if config.smooth_frames > 1:
        pad = config.smooth_frames // 2
        padded = np.pad(values, pad, mode="edge")
        kernel = np.ones(config.smooth_frames) / config.smooth_frames
        values = np.convolve(padded, kernel, mode="valid")[: len(signal)]
    neutral = np.percentile(values, config.neutral_percentile)
    end = np.percentile(values, config.end_percentile)
    if end - neutral < 1e-9:
        return np.zeros_like(values)
    return (values - neutral) / (end - neutral)


def _crossing(times: np.ndarray, values: np.ndarray, index: int, level: float) -> float:
    """Time at which the segment ``index - 1 -> index`` crosses ``level`` (linear)."""
    before, after = values[index - 1], values[index]
    if after == before:
        return float(times[index])
    fraction = (level - before) / (after - before)
    return float(times[index - 1] + fraction * (times[index] - times[index - 1]))


def find_rises(times: np.ndarray, values: np.ndarray, low: float, high: float):
    """All ``low -> high`` rises as ``(start_s, end_s)``, with hysteresis."""
    rises: list[tuple[float, float]] = []
    last_low: int | None = 0 if values[0] < low else None  # last sample below ``low``
    armed = last_low is not None
    for i in range(1, len(values)):
        if values[i] < low:
            armed, last_low = True, i
        elif armed and values[i] >= high and last_low is not None:
            start = _crossing(times, values, last_low + 1, low)
            rises.append((start, _crossing(times, values, i, high)))
            armed = False
    return rises


def detect_events(
    signals: Mapping[str, Sequence[float]],
    timestamps_s: Sequence[float],
    expected_order: Sequence[str],
    expected_reps: int,
    config: EventsConfig,
    *,
    min_event_s: float,
    simultaneous_s: float,
    min_raw_range: Mapping[str, float] | None = None,
) -> ClipEvents:
    """Measure every repetition of a scenario.

    ``min_event_s`` is the shortest event the model can show and ``simultaneous_s`` the start
    gap below which two events cannot be told apart at the model's frame rate.
    ``min_raw_range`` guards against rescaling noise: an action whose raw signal moves less
    than its entry is treated as not performed.
    """
    times = np.asarray(timestamps_s, dtype=np.float64)
    result = ClipEvents(repetitions=[])
    missing = [action for action in expected_order if action not in signals]
    if missing:
        result.flags.append(QualityFlag.OTHER)
        result.notes.append(f"no signal for {', '.join(missing)}")
        return result

    normalized: dict[str, np.ndarray] = {}
    rises: dict[str, list[tuple[float, float]]] = {}
    for action in expected_order:
        raw = np.asarray(signals[action], dtype=np.float64)
        if len(raw) != len(times):
            raise ValueError(f"{action}: signal and timestamps differ in length")
        floor = (min_raw_range or {}).get(action, 0.0)
        if np.isnan(raw).any():
            result.flags.append(QualityFlag.FACE_NOT_DETECTED)
            result.notes.append(f"{action}: signal has gaps")
            raw = _fill_gaps(raw)
        if np.ptp(raw) < floor:
            normalized[action] = np.zeros_like(raw)
            rises[action] = []
        else:
            normalized[action] = normalize(raw, config)
            rises[action] = find_rises(times, normalized[action], config.low, config.high)

    counts = {action: len(found) for action, found in rises.items()}
    if any(count != expected_reps for count in counts.values()):
        result.flags.append(QualityFlag.WRONG_ACTION)
        detail = ", ".join(f"{action}: {count}" for action, count in counts.items())
        result.notes.append(f"expected {expected_reps} of each event, found {detail}")
    usable = min(counts.values(), default=0)

    for k in range(min(usable, expected_reps)):
        events = sorted(
            (MeasuredEvent(action, *rises[action][k]) for action in expected_order),
            key=lambda event: event.start_s,
        )
        repetition = Repetition(rep=k + 1, events=events)
        if repetition.order != tuple(expected_order):
            repetition.flags.append(QualityFlag.ORDER_MISMATCH)
        if any(event.duration_s < min_event_s - 1e-9 for event in events):
            repetition.flags.append(QualityFlag.EVENT_TOO_SHORT)
        starts = [event.start_s for event in events]
        if any(b - a < simultaneous_s - 1e-9 for a, b in zip(starts, starts[1:], strict=False)):
            repetition.flags.append(QualityFlag.SIMULTANEOUS_EVENTS)
        if not _endpoints_stable(times, normalized, repetition, config):
            repetition.flags.append(QualityFlag.ENDPOINT_UNSTABLE)
        result.repetitions.append(repetition)
    return result


def _fill_gaps(values: np.ndarray) -> np.ndarray:
    index = np.arange(len(values))
    good = ~np.isnan(values)
    if not good.any():
        return np.zeros_like(values)
    return np.interp(index, index[good], values[good])


def _endpoints_stable(
    times: np.ndarray,
    normalized: Mapping[str, np.ndarray],
    repetition: Repetition,
    config: EventsConfig,
) -> bool:
    """Neutral before the first event and every end state held after the last one."""
    lead = (times >= repetition.start_s - config.min_lead_s) & (times < repetition.start_s)
    hold = (times > repetition.end_s) & (times <= repetition.end_s + config.min_hold_s)
    if hold.sum() == 0 or times[-1] < repetition.end_s + config.min_hold_s - 1e-9:
        return False
    for values in normalized.values():
        if lead.any() and values[lead].max() >= config.low:
            return False
        if values[hold].min() < config.high - HOLD_TOLERANCE:
            return False
    return True
