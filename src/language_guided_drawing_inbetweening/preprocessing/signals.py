"""Per-frame observations to one raw signal per action.

An observation is what a landmark model reports for one frame: face blendshape scores, the
head's rigid transform and a few pose landmarks. Each action's signal follows the proposal in
:mod:`..plan.vocabulary` and is oriented so that larger means closer to the end state.
Missing detections become ``NaN``.

All of this is a hypothesis until it has been checked against the S0 recordings. In
particular the two sign constants below encode an assumed axis convention (image x to the
viewer's right, y up, z toward the camera, unmirrored footage) and must be confirmed by
looking at one head turn and one head tilt.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from ..plan import ACTIONS

YAW_SIGN_SUBJECT_LEFT = 1.0  # TODO(S0): confirm on a recorded head turn
PITCH_SIGN_CHIN_UP = -1.0  # TODO(S0): confirm on a recorded head tilt

POSE_POINTS = ("left_shoulder", "right_shoulder", "left_wrist", "right_wrist")
MIN_VISIBILITY = 0.5

# Smallest raw swing that counts as "the action happened"; below it the clip's signal is
# treated as flat instead of being stretched to full scale. Provisional values.
MIN_RAW_RANGE: dict[str, float] = {
    "gaze_left": 0.15,
    "head_turn_left": 10.0,
    "head_turn_right": 10.0,
    "head_tilt_up": 8.0,
    "smile": 0.2,
    "surprise": 0.15,
    "brow_furrow": 0.15,
    "eyes_close": 0.3,
    "right_hand_raise": 0.4,
    "right_hand_to_chest": 0.3,
    "right_hand_point_right": 0.4,
    "lean_forward": 0.03,
}


@dataclass(frozen=True)
class Observation:
    blendshapes: dict[str, float] | None = None
    head_matrix: Sequence[Sequence[float]] | None = None  # 4x4 rigid transform, row-major
    pose: dict[str, tuple[float, float, float]] | None = None  # name -> (x, y, visibility)

    def to_json(self) -> dict:
        return {"blendshapes": self.blendshapes, "head_matrix": self.head_matrix, "pose": self.pose}

    @classmethod
    def from_json(cls, data: dict) -> Observation:
        pose = data.get("pose")
        return cls(
            blendshapes=data.get("blendshapes"),
            head_matrix=data.get("head_matrix"),
            pose={name: tuple(point) for name, point in pose.items()} if pose else None,
        )


def head_angles(matrix: Sequence[Sequence[float]]) -> tuple[float, float]:
    """Yaw (about the vertical axis) and pitch (about the side-to-side axis) in degrees."""
    r = np.asarray(matrix, dtype=np.float64)[:3, :3]
    r = r / np.linalg.norm(r, axis=0, keepdims=True)  # drop any uniform scale
    yaw = math.degrees(math.atan2(r[0, 2], r[2, 2]))
    pitch = math.degrees(math.asin(float(np.clip(-r[1, 2], -1.0, 1.0))))
    return yaw, pitch


def _blend(*names: str) -> Callable[[Observation], float]:
    def signal(obs: Observation) -> float:
        if obs.blendshapes is None:
            return math.nan
        return sum(obs.blendshapes.get(name, 0.0) for name in names) / len(names)

    return signal


def _yaw(sign: float) -> Callable[[Observation], float]:
    def signal(obs: Observation) -> float:
        return math.nan if obs.head_matrix is None else sign * head_angles(obs.head_matrix)[0]

    return signal


def _pitch_up(obs: Observation) -> float:
    if obs.head_matrix is None:
        return math.nan
    return PITCH_SIGN_CHIN_UP * head_angles(obs.head_matrix)[1]


def _points(obs: Observation, *names: str):
    """Requested pose points and the shoulder width, or ``None`` when any is unreliable."""
    if obs.pose is None:
        return None
    needed = {*names, "left_shoulder", "right_shoulder"}
    if any(name not in obs.pose or obs.pose[name][2] < MIN_VISIBILITY for name in needed):
        return None
    left, right = obs.pose["left_shoulder"], obs.pose["right_shoulder"]
    width = math.hypot(left[0] - right[0], left[1] - right[1])
    if width <= 1e-6:
        return None
    return [obs.pose[name] for name in names], width


def _hand_raise(obs: Observation) -> float:
    found = _points(obs, "right_wrist", "right_shoulder")
    if found is None:
        return math.nan
    (wrist, shoulder), width = found
    return (shoulder[1] - wrist[1]) / width  # image y grows downward


def _hand_to_chest(obs: Observation) -> float:
    found = _points(obs, "right_wrist", "left_shoulder", "right_shoulder")
    if found is None:
        return math.nan
    (wrist, left, right), width = found
    chest = ((left[0] + right[0]) / 2, (left[1] + right[1]) / 2 + 0.5 * width)
    return -math.hypot(wrist[0] - chest[0], wrist[1] - chest[1]) / width


def _point_right(obs: Observation) -> float:
    found = _points(obs, "right_wrist", "right_shoulder")
    if found is None:
        return math.nan
    (wrist, shoulder), width = found
    return (shoulder[0] - wrist[0]) / width  # the subject's right is the viewer's left


def _lean(obs: Observation) -> float:
    found = _points(obs)
    return math.nan if found is None else found[1]


SIGNALS: dict[str, Callable[[Observation], float]] = {
    "gaze_left": _blend("eyeLookOutLeft", "eyeLookInRight"),
    "head_turn_left": _yaw(YAW_SIGN_SUBJECT_LEFT),
    "head_turn_right": _yaw(-YAW_SIGN_SUBJECT_LEFT),
    "head_tilt_up": _pitch_up,
    "smile": _blend("mouthSmileLeft", "mouthSmileRight"),
    "surprise": _blend(
        "browInnerUp",
        "browOuterUpLeft",
        "browOuterUpRight",
        "jawOpen",
        "eyeWideLeft",
        "eyeWideRight",
    ),  # fmt: skip
    "brow_furrow": _blend("browDownLeft", "browDownRight"),
    "eyes_close": _blend("eyeBlinkLeft", "eyeBlinkRight"),
    "right_hand_raise": _hand_raise,
    "right_hand_to_chest": _hand_to_chest,
    "right_hand_point_right": _point_right,
    "lean_forward": _lean,
}
assert set(SIGNALS) == set(ACTIONS), "every vocabulary action needs exactly one signal"


def compute_signals(
    observations: Sequence[Observation], actions: Sequence[str]
) -> dict[str, np.ndarray]:
    return {
        action: np.array([SIGNALS[action](obs) for obs in observations], dtype=np.float64)
        for action in actions
    }
