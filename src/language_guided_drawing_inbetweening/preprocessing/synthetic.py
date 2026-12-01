"""Synthetic recordings for developing and testing the pipeline without any participant.

A stick-figure "puppet", seen side-on like the real performers, plays a scenario on the
metronome timeline of the capture protocol: neutral, the events in the scripted order, a held
end pose, back to neutral, repeated. The puppet has a real skeleton in stage metres, so the
same joint positions drive both the drawing and the pose landmarks. Its signals are therefore
computed by the pipeline's own signal definitions, and the true event times are known exactly.

Pose models do not find a body in the puppet, so its signals are written directly, in the
file format the pipeline reads. These clips exercise the plumbing only and say nothing about
how the pipeline behaves on people.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from ..plan import ACTIONS
from .events import MeasuredEvent
from .signals import MIN_RAW_RANGE, Observation, compute_signals

# Stage, in metres: x runs forward (toward the right edge of the frame), y runs up.
VIEW_WIDTH, VIEW_HEIGHT = 4.5, 4.5 * 9 / 16  # what a 16:9 camera sees
FLOOR = 0.12  # height of the floor line above the bottom edge of the frame
M0 = 1.5  # start mark, a third of the way in
WALK, HOP, STEP_BACK, BOX_HEIGHT = 1.2, 0.6, 0.5, 0.2

THIGH = SHANK = 0.45
TORSO, NECK, HEAD_RADIUS, ARM = 0.55, 0.08, 0.11, 0.6


@dataclass(frozen=True)
class Timeline:
    times_s: np.ndarray
    progress: dict[str, np.ndarray]  # action -> 0 (neutral) .. 1 (end state)
    truth: list[list[MeasuredEvent]]  # per repetition, in performed order


def _smoothstep(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def scenario_timeline(
    order: Sequence[str],
    *,
    fps: float = 30.0,
    reps: int = 2,
    beat_s: float = 0.8,
    lead_beats: float = 1.0,
    hold_beats: float = 1.0,
    return_beats: float = 2.0,
    tail_s: float = 0.4,
    event_beats: float = 1.0,
) -> Timeline:
    """Progress curves for ``reps`` repetitions of the events in ``order``.

    Each action gets as many beats as the vocabulary gives it. ``event_beats`` scales how much
    of its slot an event actually uses; values below 1 make hurried events.
    """
    slots = [ACTIONS[action].beats for action in order]
    rep_s = (lead_beats + sum(slots) + hold_beats + return_beats) * beat_s
    times = np.arange(0.0, reps * rep_s + tail_s, 1.0 / fps)
    progress = {action: np.zeros_like(times) for action in order}
    truth: list[list[MeasuredEvent]] = []
    for rep in range(reps):
        origin = rep * rep_s
        back = origin + (lead_beats + sum(slots) + hold_beats) * beat_s
        events = []
        for position, action in enumerate(order):
            start = origin + (lead_beats + sum(slots[:position])) * beat_s
            end = start + slots[position] * event_beats * beat_s
            rise = _smoothstep((times - start) / (end - start))
            fall = _smoothstep((times - back) / (return_beats * beat_s))
            inside = (times >= origin) & (times < origin + rep_s)
            progress[action] = np.where(inside, rise * (1.0 - fall), progress[action])
            events.append(MeasuredEvent(action, start, end))
        truth.append(events)
    return Timeline(times, progress, truth)


@dataclass(frozen=True)
class Body:
    """One synthetic performer: limb proportions and how far they carry each action."""

    leg: float = 1.0  # multiplies thigh and shank
    torso: float = 1.0
    arm: float = 1.0
    reach: float = 1.0  # multiplies distances travelled and angles reached


DEFAULT_BODY = Body()


def skeleton(
    progress: Mapping[str, float], body: Body = DEFAULT_BODY
) -> dict[str, tuple[float, float]]:
    """Joint positions in stage metres for one instant."""
    get = lambda action: float(progress.get(action, 0.0))  # noqa: E731
    walk, hop, up = get("walk_forward"), get("hop_forward"), get("step_up")
    leg, torso, arm, reach = (
        (THIGH + SHANK) * body.leg,
        TORSO * body.torso,
        ARM * body.arm,
        body.reach,
    )

    feet_x = M0 + reach * (WALK * walk + HOP * (hop + up) - STEP_BACK * get("step_back"))
    feet_y = FLOOR + BOX_HEIGHT * up + 0.25 * math.sin(math.pi * hop)
    stride = 0.22 * math.sin(2 * math.pi * walk)  # two steps: the legs scissor twice

    crouch = get("crouch")
    hip = (feet_x - 0.08 * crouch, feet_y + leg * (1.0 - 0.6 * min(reach, 1.1) * crouch))

    lean = math.radians(60.0 * reach * get("bow"))
    shoulder = (hip[0] + torso * math.sin(lean), hip[1] + torso * math.cos(lean))
    head = (
        shoulder[0] + (NECK + HEAD_RADIUS) * math.sin(lean),
        shoulder[1] + (NECK + HEAD_RADIUS) * math.cos(lean),
    )
    gaze = math.radians(reach * (35.0 * get("look_up") - 40.0 * get("head_down"))) - lean
    nose = (
        head[0] + 1.25 * HEAD_RADIUS * math.cos(gaze),
        head[1] + 1.25 * HEAD_RADIUS * math.sin(gaze),
    )
    ear = (
        head[0] - 0.3 * HEAD_RADIUS * math.cos(gaze),
        head[1] - 0.3 * HEAD_RADIUS * math.sin(gaze),
    )

    def wrist(angle_deg: float) -> tuple[float, float]:
        angle = math.radians(angle_deg)  # 0 hangs down, 90 reaches forward, 180 points up
        return shoulder[0] + arm * math.sin(angle), shoulder[1] - arm * math.cos(angle)

    both = min(reach, 1.0) * 180.0 * get("arms_up") + reach * 90.0 * get("arms_forward")
    return {
        "nose": nose,
        "ear": ear,
        "head": head,
        "shoulder": shoulder,
        "hip": hip,
        "left_wrist": wrist(both),
        "right_wrist": wrist(both + reach * 115.0 * get("point_ahead")),
        "left_ankle": (feet_x - stride, feet_y),
        "right_ankle": (feet_x + stride, feet_y),
    }


def observation(progress: Mapping[str, float], body: Body = DEFAULT_BODY) -> Observation:
    """The puppet's joints as a pose observation (image heights, y down, fully visible)."""
    joints = skeleton(progress, body)
    at = lambda name: (joints[name][0] / VIEW_HEIGHT, 1.0 - joints[name][1] / VIEW_HEIGHT, 1.0)  # noqa: E731
    return Observation(
        pose={
            "nose": at("nose"),
            "left_ear": at("ear"),
            "right_ear": at("ear"),
            "left_shoulder": at("shoulder"),
            "right_shoulder": at("shoulder"),
            "left_wrist": at("left_wrist"),
            "right_wrist": at("right_wrist"),
            "left_hip": at("hip"),
            "right_hip": at("hip"),
            "left_ankle": at("left_ankle"),
            "right_ankle": at("right_ankle"),
        }
    )


def _knee(hip: tuple[float, float], ankle: tuple[float, float]) -> tuple[float, float]:
    """Knee of a two-segment leg, bending forward."""
    dx, dy = ankle[0] - hip[0], ankle[1] - hip[1]
    reach = min(math.hypot(dx, dy), THIGH + SHANK - 1e-6)
    bend = math.sqrt(max(THIGH**2 - (reach / 2) ** 2, 0.0))
    mid = ((hip[0] + ankle[0]) / 2, (hip[1] + ankle[1]) / 2)
    return mid[0] - bend * dy / reach, mid[1] + bend * dx / reach


def render_frame(progress: Mapping[str, float], width: int, height: int) -> np.ndarray:
    """Draw the puppet for one instant, facing the right edge of the frame."""
    joints = skeleton(progress)
    scale = width / VIEW_WIDTH
    px = lambda p: (int(round(p[0] * scale)), int(round(height - p[1] * scale)))  # noqa: E731
    ink, thick = (55, 55, 55), max(2, round(0.035 * scale))

    canvas = np.full((height, width, 3), 232, np.uint8)
    cv2.rectangle(canvas, px((0, FLOOR)), (width, height), (150, 170, 190), -1)
    if "step_up" in progress:
        cv2.rectangle(
            canvas, px((M0 + HOP - 0.25, FLOOR + BOX_HEIGHT)), px((M0 + HOP + 0.25, FLOOR)),
            (120, 140, 160), -1,
        )  # fmt: skip

    hip, shoulder = joints["hip"], joints["shoulder"]
    for side in ("left_ankle", "right_ankle"):
        ankle = joints[side]
        knee = _knee(hip, ankle)
        cv2.line(canvas, px(hip), px(knee), ink, thick)
        cv2.line(canvas, px(knee), px(ankle), ink, thick)
        cv2.line(canvas, px(ankle), px((ankle[0] + 0.16, ankle[1])), ink, thick)
    cv2.line(canvas, px(hip), px(shoulder), ink, thick)
    for side in ("left_wrist", "right_wrist"):
        cv2.line(canvas, px(shoulder), px(joints[side]), ink, thick)
        cv2.circle(canvas, px(joints[side]), round(0.045 * scale), ink, -1)

    head, radius = joints["head"], round(HEAD_RADIUS * scale)
    cv2.line(canvas, px(shoulder), px(head), ink, thick)
    cv2.circle(canvas, px(head), radius, (205, 215, 235), -1)
    cv2.circle(canvas, px(head), radius, ink, max(2, thick // 2))
    cv2.line(canvas, px(head), px(joints["nose"]), ink, max(2, thick // 2))
    return canvas


def write_clip(
    path: Path, timeline: Timeline, *, width: int = 640, height: int = 360, fps: int = 30
) -> None:
    """Encode the puppet performance as H.264 by piping raw frames to ffmpeg."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError("ffmpeg is not installed or not on PATH")
    path.parent.mkdir(parents=True, exist_ok=True)
    process = subprocess.Popen(
        [ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
         "-s", f"{width}x{height}",
         "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", str(path)],
        stdin=subprocess.PIPE, stderr=subprocess.PIPE,
    )  # fmt: skip
    assert process.stdin is not None
    for i in range(len(timeline.times_s)):
        state = {action: float(curve[i]) for action, curve in timeline.progress.items()}
        process.stdin.write(render_frame(state, width, height).tobytes())
    process.stdin.close()
    if process.wait() != 0:
        raise RuntimeError(process.stderr.read().decode().strip())  # type: ignore[union-attr]


def sample_signals(
    timeline: Timeline, timestamps_s: Sequence[float], *, noise: float = 0.0, seed: int = 0
) -> dict[str, list[float]]:
    """The puppet's signals at the given timestamps, measured from its own skeleton.

    ``noise`` is the standard deviation of added jitter as a fraction of each action's
    expected swing.
    """
    rng = np.random.default_rng(seed)
    sampled = {
        action: np.interp(timestamps_s, timeline.times_s, curve)
        for action, curve in timeline.progress.items()
    }
    observations = [
        observation({action: float(values[i]) for action, values in sampled.items()})
        for i in range(len(timestamps_s))
    ]
    signals = compute_signals(observations, list(timeline.progress))
    return {
        action: [
            round(float(v), 5)
            for v in values + rng.normal(0.0, noise * 2.5 * MIN_RAW_RANGE[action], len(values))
        ]
        for action, values in signals.items()
    }


def write_signals(
    path: Path, timestamps_s: Sequence[float], signals: dict[str, list[float]]
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"timestamps_s": list(timestamps_s), "signals": signals}), encoding="utf-8"
    )
