"""Observation-to-signal definitions: orientation, units, missing data and serialisation."""

from __future__ import annotations

import math

import numpy as np
import pytest

from language_guided_drawing_inbetweening.plan import ACTIONS
from language_guided_drawing_inbetweening.preprocessing.landmarks import (
    load_observations,
    save_observations,
)
from language_guided_drawing_inbetweening.preprocessing.signals import (
    MIN_RAW_RANGE,
    POSE_POINTS,
    SIGNALS,
    Observation,
    compute_signals,
)
from language_guided_drawing_inbetweening.preprocessing.synthetic import observation

NEUTRAL = observation({})
TRAVEL = {"walk_forward", "hop_forward", "step_back"}


def test_every_action_has_a_signal_and_a_minimum_range():
    assert set(SIGNALS) == set(MIN_RAW_RANGE) == set(ACTIONS)
    assert set(NEUTRAL.pose) == set(POSE_POINTS)


@pytest.mark.parametrize("action", sorted(ACTIONS))
def test_signal_grows_toward_its_end_state_and_clears_the_minimum_range(action):
    values = [SIGNALS[action](observation({action: amount})) for amount in (0.0, 0.5, 1.0)]
    assert values[0] < values[1] < values[2]
    assert values[2] - values[0] > 1.5 * MIN_RAW_RANGE[action]


def test_signals_use_physical_units():
    """Angles in degrees, lengths in torso lengths, travel in image heights."""
    assert SIGNALS["bow"](observation({"bow": 1.0})) == pytest.approx(60.0)
    assert SIGNALS["look_up"](observation({"look_up": 1.0})) == pytest.approx(35.0)
    assert SIGNALS["head_down"](observation({"head_down": 1.0})) == pytest.approx(40.0)
    assert SIGNALS["arms_up"](NEUTRAL) == pytest.approx(0.0, abs=1e-6)
    assert SIGNALS["arms_forward"](observation({"arms_forward": 1.0})) == pytest.approx(90.0)
    assert SIGNALS["arms_up"](observation({"arms_up": 1.0})) == pytest.approx(180.0)
    assert SIGNALS["point_ahead"](observation({"point_ahead": 1.0})) == pytest.approx(115.0)
    assert SIGNALS["crouch"](observation({"crouch": 1.0})) - SIGNALS["crouch"](
        NEUTRAL
    ) == pytest.approx(0.98, abs=0.01)  # hips drop by about one torso length
    walked = SIGNALS["walk_forward"](observation({"walk_forward": 1.0})) - SIGNALS["walk_forward"](
        NEUTRAL
    )
    assert walked == pytest.approx(1.2 / (4.5 * 9 / 16))  # 120 cm in a 2.53 m high frame


def test_actions_of_one_scene_do_not_leak_into_each_other():
    """In every catalog scene, performing one action must leave the others' signals flat."""
    from language_guided_drawing_inbetweening.data import load_catalog

    for variant in load_catalog().variants:
        for moving in variant.order:
            moved = observation({moving: 1.0})
            for other in variant.order:
                if other == moving:
                    continue
                leak = abs(SIGNALS[other](moved) - SIGNALS[other](NEUTRAL))
                # Travel is read from the hips, which sit back a little in a squat: allowed up
                # to 40 % of the minimum range (about 15 % of a hop), still far below the
                # half-way crossing that decides the order.
                share = 0.4 if moving == "crouch" and other in TRAVEL else 0.25
                assert leak < share * MIN_RAW_RANGE[other], (variant.id, moving, other)


def test_travel_signals_share_one_axis_with_opposite_signs():
    back = observation({"step_back": 1.0})
    assert SIGNALS["step_back"](back) == -SIGNALS["walk_forward"](back)
    assert SIGNALS["step_back"](back) > SIGNALS["step_back"](NEUTRAL)


def test_arm_angle_is_linear_in_the_swing_and_does_not_wrap_past_vertical():
    quarter = SIGNALS["arms_up"](observation({"arms_up": 0.25}))
    assert quarter == pytest.approx(45.0)
    past_vertical = dict(observation({"arms_up": 1.0}).pose)
    for name in ("left_wrist", "right_wrist"):
        x, y, v = past_vertical[name]
        past_vertical[name] = (x - 0.02, y, v)  # arms tipped slightly behind the head
    assert 180.0 < SIGNALS["arms_up"](Observation(pose=past_vertical)) < 190.0


def test_pointing_uses_the_near_arm_only():
    pointing = observation({"point_ahead": 1.0})
    assert SIGNALS["point_ahead"](pointing) == pytest.approx(115.0)
    assert SIGNALS["arms_forward"](pointing) < 60.0  # the wrist midpoint swings far less


def test_one_hidden_side_falls_back_to_the_visible_one():
    hidden = dict(NEUTRAL.pose)
    for name in ("left_shoulder", "left_hip", "left_ankle", "left_wrist", "left_ear"):
        x, y, _ = hidden[name]
        hidden[name] = (x + 0.5, y, 0.1)  # far side: wrong position, low confidence
    half = Observation(pose=hidden)
    for action in ACTIONS:
        assert SIGNALS[action](half) == pytest.approx(SIGNALS[action](NEUTRAL)), action


def test_missing_detections_become_nan():
    empty = Observation()
    assert all(math.isnan(SIGNALS[action](empty)) for action in ACTIONS)
    no_feet = Observation(pose={k: v for k, v in NEUTRAL.pose.items() if "ankle" not in k})
    assert all(SIGNALS[a](no_feet) == pytest.approx(SIGNALS[a](NEUTRAL)) for a in ACTIONS)
    no_hips = Observation(pose={k: v for k, v in NEUTRAL.pose.items() if "hip" not in k})
    assert math.isnan(SIGNALS["walk_forward"](no_hips)) and math.isnan(SIGNALS["crouch"](no_hips))
    assert not math.isnan(SIGNALS["look_up"](no_hips))

    series = compute_signals([NEUTRAL, empty, NEUTRAL], ["bow", "crouch"])
    assert series["bow"].shape == (3,) and math.isnan(series["bow"][1])
    assert not np.isnan(series["crouch"][[0, 2]]).any()


def test_observations_round_trip_through_the_landmark_file(tmp_path):
    observations = [observation({"crouch": 0.5, "point_ahead": 1.0}), Observation()]
    path = tmp_path / "landmarks" / "PT01_PR07-A_T1.jsonl"
    save_observations(path, observations)
    assert load_observations(path) == observations
