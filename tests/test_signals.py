"""Observation-to-signal definitions: orientation, missing data and serialisation."""

from __future__ import annotations

import math

import numpy as np

from language_guided_drawing_inbetweening.plan import ACTIONS
from language_guided_drawing_inbetweening.preprocessing.landmarks import (
    load_observations,
    save_observations,
)
from language_guided_drawing_inbetweening.preprocessing.signals import (
    MIN_RAW_RANGE,
    SIGNALS,
    Observation,
    compute_signals,
    head_angles,
)


def _rotation(
    yaw_deg: float = 0.0, pitch_deg: float = 0.0, scale: float = 1.0
) -> list[list[float]]:
    yaw, pitch = math.radians(yaw_deg), math.radians(pitch_deg)
    ry = np.array(
        [[math.cos(yaw), 0, math.sin(yaw)], [0, 1, 0], [-math.sin(yaw), 0, math.cos(yaw)]]
    )
    rx = np.array(
        [[1, 0, 0], [0, math.cos(pitch), -math.sin(pitch)], [0, math.sin(pitch), math.cos(pitch)]]
    )
    matrix = np.eye(4)
    matrix[:3, :3] = ry @ rx * scale
    matrix[:3, 3] = [1.0, -2.0, -40.0]
    return matrix.tolist()


NEUTRAL_POSE = {
    "left_shoulder": (0.62, 0.60, 0.99),
    "right_shoulder": (0.38, 0.60, 0.99),
    "left_wrist": (0.66, 0.82, 0.9),
    "right_wrist": (0.34, 0.82, 0.9),
}


def _pose(**changes) -> Observation:
    return Observation(pose={**NEUTRAL_POSE, **changes})


def test_every_action_has_a_signal_and_a_minimum_range():
    assert set(SIGNALS) == set(MIN_RAW_RANGE) == set(ACTIONS)


def test_head_angles_recover_yaw_and_pitch_regardless_of_scale():
    yaw, pitch = head_angles(_rotation(25.0, -10.0, scale=7.5))
    assert (round(yaw, 3), round(pitch, 3)) == (25.0, -10.0)


def test_head_signals_are_oriented_toward_their_end_state():
    left, up = (
        Observation(head_matrix=_rotation(yaw_deg=30)),
        Observation(head_matrix=_rotation(pitch_deg=-20)),
    )
    assert SIGNALS["head_turn_left"](left) == -SIGNALS["head_turn_right"](left) > 0
    assert (
        SIGNALS["head_tilt_up"](up)
        > 0
        > SIGNALS["head_tilt_up"](Observation(head_matrix=_rotation(pitch_deg=20)))
    )


def test_blendshape_signals_average_their_components():
    obs = Observation(
        blendshapes={"mouthSmileLeft": 0.8, "mouthSmileRight": 0.4, "eyeBlinkLeft": 1.0}
    )
    assert SIGNALS["smile"](obs) == 0.6000000000000001
    assert SIGNALS["eyes_close"](obs) == 0.5  # a missing score counts as zero
    assert SIGNALS["gaze_left"](obs) == 0.0


def test_arm_and_torso_signals_grow_toward_the_end_state():
    neutral = _pose()
    raised = _pose(right_wrist=(0.33, 0.55, 0.9))
    on_chest = _pose(right_wrist=(0.50, 0.70, 0.9))
    pointing = _pose(right_wrist=(0.08, 0.60, 0.9))
    leaning = _pose(left_shoulder=(0.65, 0.62, 0.99), right_shoulder=(0.35, 0.62, 0.99))
    for action, moved in (
        ("right_hand_raise", raised),
        ("right_hand_to_chest", on_chest),
        ("right_hand_point_right", pointing),
        ("lean_forward", leaning),
    ):
        swing = SIGNALS[action](moved) - SIGNALS[action](neutral)
        assert swing > MIN_RAW_RANGE[action], action


def test_missing_or_unreliable_detections_become_nan():
    empty = Observation()
    assert all(math.isnan(SIGNALS[action](empty)) for action in ACTIONS)
    hidden = _pose(right_wrist=(0.3, 0.5, 0.1))
    assert math.isnan(SIGNALS["right_hand_raise"](hidden))
    assert not math.isnan(SIGNALS["lean_forward"](hidden))  # shoulders are still visible

    series = compute_signals([_pose(), empty, _pose()], ["lean_forward", "smile"])
    assert series["lean_forward"].shape == (3,) and math.isnan(series["lean_forward"][1])
    assert np.isnan(series["smile"]).all()


def test_observations_round_trip_through_the_landmark_file(tmp_path):
    observations = [
        Observation(blendshapes={"jawOpen": 0.25}, head_matrix=_rotation(10), pose=NEUTRAL_POSE),
        Observation(),
    ]
    path = tmp_path / "landmarks" / "PT01_PR01-A_T1.jsonl"
    save_observations(path, observations)
    assert load_observations(path) == observations
