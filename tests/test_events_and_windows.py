"""Event timing and window placement, checked against synthetic ground truth."""

from __future__ import annotations

import numpy as np
import pytest

from language_guided_drawing_inbetweening.data import QualityFlag
from language_guided_drawing_inbetweening.plan import PlanSource, validate_plan
from language_guided_drawing_inbetweening.preprocessing.events import (
    Repetition,
    detect_events,
    find_rises,
    normalize,
)
from language_guided_drawing_inbetweening.preprocessing.synthetic import (
    sample_signals,
    scenario_timeline,
)
from language_guided_drawing_inbetweening.preprocessing.windows import (
    WindowRejection,
    WindowSelection,
    effective_frame_s,
    min_event_s,
    select_window,
    window_duration_s,
)

from pipeline_helpers import CATALOG, CONFIG

PROCESSING = CATALOG.processing
FPS = PROCESSING.sample_fps
ORDER = ("gaze_left", "head_turn_left")


def _detect(order=ORDER, expected=None, noise=0.0, min_raw_range=None, **timeline_args):
    timeline = scenario_timeline(order, **timeline_args)
    stamps = np.arange(0, timeline.times_s[-1], 1 / FPS)
    signals = sample_signals(timeline, stamps, noise=noise, seed=3)
    measured = detect_events(
        signals, stamps, expected or order, 2, CONFIG.events,
        min_event_s=min_event_s(PROCESSING), simultaneous_s=effective_frame_s(PROCESSING),
        min_raw_range=min_raw_range,
    )  # fmt: skip
    return timeline, stamps, measured


def test_processing_constants():
    assert window_duration_s(PROCESSING) == pytest.approx(3.0)
    assert effective_frame_s(PROCESSING) == pytest.approx(0.2)
    assert min_event_s(PROCESSING) == pytest.approx(0.4)


def test_find_rises_uses_hysteresis_and_interpolates():
    times = np.arange(10, dtype=float)
    values = np.array([0, 0, 0.5, 1, 1, 0.5, 0.9, 1, 0, 1.0])
    # The dip to 0.5 does not re-arm the detector; only the fall below `low` does.
    assert find_rises(times, values, 0.2, 0.8) == [
        pytest.approx((1.4, 2.6)),
        pytest.approx((8.2, 8.8)),
    ]
    assert find_rises(times, np.ones(10), 0.2, 0.8) == []  # never neutral: nothing to measure


def test_normalize_maps_neutral_to_zero_and_end_state_to_one():
    raw = np.r_[np.full(20, 4.0), np.linspace(4, 10, 10), np.full(20, 10.0)]
    scaled = normalize(raw, CONFIG.events)
    assert scaled[:15] == pytest.approx(0.0, abs=0.02)
    assert scaled[-15:] == pytest.approx(1.0, abs=0.02)
    assert normalize(np.full(30, 7.0), CONFIG.events).tolist() == [0.0] * 30


@pytest.mark.parametrize("noise", [0.0, 0.02])
def test_measured_events_match_ground_truth(noise):
    timeline, _, measured = _detect(noise=noise)
    assert measured.flags == [] and len(measured.repetitions) == 2
    for repetition, truth in zip(measured.repetitions, timeline.truth, strict=True):
        assert repetition.order == ORDER and repetition.flags == []
        for event, expected in zip(repetition.events, truth, strict=True):
            # The detector marks the 10 % and 90 % levels, which lie inside the true ramp.
            assert expected.start_s < event.start_s < event.end_s < expected.end_s
            assert event.start_s - expected.start_s < 0.3
            assert expected.end_s - event.end_s < 0.3


def test_three_event_scenario():
    order = CATALOG.variant("PR03-A").order if len(CATALOG.variant("PR03-A").order) == 3 else None
    order = order or next(v.order for v in CATALOG.variants if len(v.order) == 3)
    _, _, measured = _detect(order=order)
    assert [rep.order for rep in measured.repetitions] == [order, order]


def test_wrong_order_is_flagged_not_relabelled():
    _, _, measured = _detect(order=ORDER[::-1], expected=ORDER)
    assert all(rep.flags == [QualityFlag.ORDER_MISMATCH] for rep in measured.repetitions)
    assert measured.repetitions[0].order == ORDER[::-1]  # reports what was actually performed


def test_fast_event_is_flagged_too_short():
    _, _, measured = _detect(event_beats=0.3)
    assert all(QualityFlag.EVENT_TOO_SHORT in rep.flags for rep in measured.repetitions)


def test_missing_repetition_and_unperformed_action_are_reported():
    timeline = scenario_timeline(ORDER)
    stamps = np.arange(0, timeline.times_s[-1], 1 / FPS)
    signals = sample_signals(timeline, stamps)
    half = len(stamps) // 2
    signals["head_turn_left"][half:] = [signals["head_turn_left"][0]] * (len(stamps) - half)
    kwargs = dict(min_event_s=0.4, simultaneous_s=0.2)
    measured = detect_events(signals, stamps, ORDER, 2, CONFIG.events, **kwargs)
    assert QualityFlag.WRONG_ACTION in measured.flags
    assert "head_turn_left: 1" in measured.notes[0]
    assert len(measured.repetitions) == 1  # the complete repetition is still usable

    rng = np.random.default_rng(0)
    signals["head_turn_left"] = list(rng.normal(0, 0.2, len(stamps)))  # jitter, no real turn
    guarded = detect_events(
        signals, stamps, ORDER, 2, CONFIG.events, min_raw_range={"head_turn_left": 10.0}, **kwargs
    )
    assert guarded.repetitions == [] and "head_turn_left: 0" in guarded.notes[0]


def test_missing_signal_and_detection_gaps():
    timeline = scenario_timeline(ORDER)
    stamps = np.arange(0, timeline.times_s[-1], 1 / FPS)
    signals = sample_signals(timeline, stamps)
    kwargs = dict(min_event_s=0.4, simultaneous_s=0.2)
    only_gaze = {"gaze_left": signals["gaze_left"]}
    assert detect_events(only_gaze, stamps, ORDER, 2, CONFIG.events, **kwargs).repetitions == []

    signals["gaze_left"][5:8] = [float("nan")] * 3
    gappy = detect_events(signals, stamps, ORDER, 2, CONFIG.events, **kwargs)
    assert QualityFlag.FACE_NOT_DETECTED in gappy.flags and len(gappy.repetitions) == 2


def test_end_pose_must_be_held():
    _, _, measured = _detect(hold_beats=0.0, return_beats=0.5)
    assert all(QualityFlag.ENDPOINT_UNSTABLE in rep.flags for rep in measured.repetitions)


def test_window_covers_the_chain_and_yields_a_valid_measured_plan():
    _, stamps, measured = _detect()
    for repetition in measured.repetitions:
        choice = select_window(repetition, stamps, PROCESSING, CONFIG.windows)
        assert isinstance(choice, WindowSelection)
        assert len(choice.frame_indices) == 16
        assert set(np.diff(choice.frame_indices)) == {PROCESSING.frame_step}
        assert choice.timestamps_s[-1] - choice.timestamps_s[0] == pytest.approx(3.0)
        assert choice.timestamps_s[0] <= repetition.start_s - 0.2
        assert choice.timestamps_s[-1] >= repetition.end_s + 0.2
        assert choice.plan.source is PlanSource.MEASURED
        assert choice.plan.action_order == ORDER
        assert validate_plan(choice.plan) == [] and choice.flags == []
        spans = [event.span for event in choice.plan.events]
        assert all(0 < start < end < 1 for start, end in spans)
        # The chain is centred: equal slack before the first and after the last event.
        assert spans[0][0] == pytest.approx(1 - spans[-1][1], abs=0.08)


def test_windows_of_the_two_repetitions_do_not_overlap():
    _, stamps, measured = _detect()
    first, second = (
        select_window(rep, stamps, PROCESSING, CONFIG.windows) for rep in measured.repetitions
    )
    assert first.frame_indices[-1] < second.frame_indices[0]


def test_window_rejections():
    from language_guided_drawing_inbetweening.preprocessing.events import MeasuredEvent

    stamps = np.arange(0, 12, 1 / FPS)
    long_chain = Repetition(
        1, [MeasuredEvent("gaze_left", 1.0, 2.5), MeasuredEvent("smile", 2.6, 4.2)]
    )
    rejected = select_window(long_chain, stamps, PROCESSING, CONFIG.windows)
    assert isinstance(rejected, WindowRejection) and "does not fit" in rejected.reason

    at_start = Repetition(
        1, [MeasuredEvent("gaze_left", 0.05, 0.8), MeasuredEvent("smile", 0.9, 1.6)]
    )
    rejected = select_window(at_start, stamps, PROCESSING, CONFIG.windows)
    assert isinstance(rejected, WindowRejection)
    assert rejected.flag is QualityFlag.ENDPOINT_UNSTABLE

    short_clip = select_window(at_start, stamps[:30], PROCESSING, CONFIG.windows)
    assert isinstance(short_clip, WindowRejection) and "shorter" in short_clip.reason
