"""Per-frame pose observations to one raw signal per action.

An observation is what a pose model reports for one frame: a handful of body landmarks. The
performer is filmed side-on, so the two sides of the body overlap; each signal therefore uses
the midpoint of a left/right pair and falls back to whichever side is visible. Signals follow
the proposals in :mod:`..plan.vocabulary` and are oriented so that larger means closer to the
action's end state. Missing detections become ``NaN``.

Coordinates are in units of the image height with the origin at the top left, so horizontal
and vertical distances are comparable. Heights are expressed in torso lengths (shoulder
midpoint to hip midpoint) and limb positions as angles, which makes them independent of how
far the camera stands.

All of this is a hypothesis until it has been checked against the S0 recordings.
``FORWARD_SIGN`` encodes the staging assumption that the performer faces the right edge of an
unmirrored frame.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from ..plan import ACTIONS

FORWARD_SIGN = 1.0  # TODO(S0): confirm on one recorded walk

POSE_POINTS = (
    "nose", "left_ear", "right_ear", "left_shoulder", "right_shoulder", "left_wrist",
    "right_wrist", "left_hip", "right_hip", "left_ankle", "right_ankle",
)  # fmt: skip
MIN_VISIBILITY = 0.5

# Smallest raw swing that counts as "the action happened"; below it the clip's signal is
# treated as flat instead of being stretched to full scale. Provisional values: about 40 % of
# the swing expected from the catalog's stage marks and a 2.5 m high frame.
MIN_RAW_RANGE: dict[str, float] = {
    "walk_forward": 0.20,  # image heights; 120 cm is about 0.47
    "hop_forward": 0.10,  # 60 cm is about 0.24
    "step_back": 0.08,  # 50 cm is about 0.20
    "step_up": 0.035,  # a 20 cm box is about 0.08
    "crouch": 0.4,  # torso lengths
    "bow": 25.0,  # degrees
    "look_up": 12.0,
    "head_down": 12.0,
    "arms_up": 70.0,  # degrees of arm elevation; overhead is 180
    "arms_forward": 35.0,  # level is 90
    "point_ahead": 45.0,
}

Point = tuple[float, float]


@dataclass(frozen=True)
class Observation:
    """Landmarks of one frame: name -> (x, y, visibility), x and y in image heights."""

    pose: dict[str, tuple[float, float, float]] | None = None

    def to_json(self) -> dict:
        return {"pose": self.pose}

    @classmethod
    def from_json(cls, data: dict) -> Observation:
        pose = data.get("pose")
        return cls(pose={name: tuple(point) for name, point in pose.items()} if pose else None)


def _mid(obs: Observation, *names: str) -> Point | None:
    """Mean of the named landmarks that are visible, or ``None`` when none is."""
    if obs.pose is None:
        return None
    seen = [obs.pose[n] for n in names if n in obs.pose and obs.pose[n][2] >= MIN_VISIBILITY]
    if not seen:
        return None
    return sum(p[0] for p in seen) / len(seen), sum(p[1] for p in seen) / len(seen)


def _torso(obs: Observation) -> tuple[Point, Point, float] | None:
    """Shoulder midpoint, hip midpoint and the torso length between them."""
    shoulder = _mid(obs, "left_shoulder", "right_shoulder")
    hip = _mid(obs, "left_hip", "right_hip")
    if shoulder is None or hip is None:
        return None
    length = math.hypot(shoulder[0] - hip[0], shoulder[1] - hip[1])
    return (shoulder, hip, length) if length > 1e-6 else None


# The lower-body signals read the hips, not the ankles: most recordings are framed above the
# knee, and the stage-one pose format has no ankles. Within one fixed shot the hip midpoint
# travels with the feet, rises onto a box with them and drops in a squat.


def _travel(sign: float) -> Callable[[Observation], float]:
    def signal(obs: Observation) -> float:
        hips = _mid(obs, "left_hip", "right_hip")
        return math.nan if hips is None else sign * FORWARD_SIGN * hips[0]

    return signal


def _step_up(obs: Observation) -> float:
    hips = _mid(obs, "left_hip", "right_hip")
    return math.nan if hips is None else -hips[1]  # image y grows downward


def _crouch(obs: Observation) -> float:
    """How far the hips have dropped in the frame, in torso lengths; only its change within a
    shot means anything."""
    torso = _torso(obs)
    if torso is None:
        return math.nan
    _, hip, length = torso
    return hip[1] / length  # image y grows downward: a lower hip is a deeper crouch


def _bow(obs: Observation) -> float:
    torso = _torso(obs)
    if torso is None:
        return math.nan
    shoulder, hip, _ = torso
    return math.degrees(math.atan2(FORWARD_SIGN * (shoulder[0] - hip[0]), hip[1] - shoulder[1]))


def _head_pitch(sign: float) -> Callable[[Observation], float]:
    def signal(obs: Observation) -> float:
        nose, ear = _mid(obs, "nose"), _mid(obs, "left_ear", "right_ear")
        if nose is None or ear is None:
            return math.nan
        up = math.degrees(math.atan2(ear[1] - nose[1], FORWARD_SIGN * (nose[0] - ear[0])))
        return sign * up

    return signal


def _arm_angle(*wrists: str) -> Callable[[Observation], float]:
    """Elevation of the shoulder-to-wrist line: 0 hangs down, 90 reaches forward, 180 is up.

    An angle rather than a wrist height, because a height changes slowly at both ends of the
    swing and would make a raised arm look like a much shorter event than it is. Arms that go
    a little past vertical read as slightly more than 180 instead of wrapping around.
    """

    def signal(obs: Observation) -> float:
        torso, wrist = _torso(obs), _mid(obs, *wrists)
        if torso is None or wrist is None:
            return math.nan
        shoulder = torso[0]
        angle = math.degrees(
            math.atan2(FORWARD_SIGN * (wrist[0] - shoulder[0]), wrist[1] - shoulder[1])
        )
        return angle + 360.0 if angle < -90.0 else angle

    return signal


SIGNALS: dict[str, Callable[[Observation], float]] = {
    "walk_forward": _travel(1.0),
    "hop_forward": _travel(1.0),
    "step_back": _travel(-1.0),
    "step_up": _step_up,
    "crouch": _crouch,
    "bow": _bow,
    "look_up": _head_pitch(1.0),
    "head_down": _head_pitch(-1.0),
    "arms_up": _arm_angle("left_wrist", "right_wrist"),
    "arms_forward": _arm_angle("left_wrist", "right_wrist"),
    "point_ahead": _arm_angle("right_wrist"),
}
assert set(SIGNALS) == set(ACTIONS), "every vocabulary action needs exactly one signal"


def compute_signals(
    observations: Sequence[Observation], actions: Sequence[str]
) -> dict[str, np.ndarray]:
    return {
        action: np.array([SIGNALS[action](obs) for obs in observations], dtype=np.float64)
        for action in actions
    }
