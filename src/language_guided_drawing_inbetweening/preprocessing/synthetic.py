"""Synthetic recordings for developing and testing the pipeline without any participant.

A stick-figure "puppet" performs a scenario on the metronome timeline of the capture protocol:
neutral, one event per beat in the scripted order, a held end pose, back to neutral, repeated.
Each action drives one visible part of the puppet and one signal, so the true event times are
known exactly and the measured ones can be compared with them.

The puppet is not a face: landmark models find nothing in it. Its signals are written
directly, in the same file format the landmark stage produces for real footage. These clips
exercise the plumbing only and say nothing about how the pipeline behaves on people.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from ..plan import ACTIONS
from .events import MeasuredEvent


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
    """Progress curves for ``reps`` repetitions of the events in ``order``."""
    rep_s = (lead_beats + len(order) + hold_beats + return_beats) * beat_s
    times = np.arange(0.0, reps * rep_s + tail_s, 1.0 / fps)
    progress = {action: np.zeros_like(times) for action in order}
    truth: list[list[MeasuredEvent]] = []
    for rep in range(reps):
        origin = rep * rep_s
        back = origin + (lead_beats + len(order) + hold_beats) * beat_s
        events = []
        for position, action in enumerate(order):
            start = origin + (lead_beats + position) * beat_s
            end = start + event_beats * beat_s
            rise = _smoothstep((times - start) / (end - start))
            fall = _smoothstep((times - back) / (return_beats * beat_s))
            inside = (times >= origin) & (times < origin + rep_s)
            progress[action] = np.where(inside, rise * (1.0 - fall), progress[action])
            events.append(MeasuredEvent(action, start, end))
        truth.append(events)
    return Timeline(times, progress, truth)


def render_frame(progress: dict[str, float], width: int, height: int) -> np.ndarray:
    """Draw the puppet for one instant. Subject's left is the viewer's right (unmirrored)."""
    get = lambda action: float(progress.get(action, 0.0))  # noqa: E731
    unit = height / 10.0
    canvas = np.full((height, width, 3), 232, np.uint8)
    cv2.rectangle(canvas, (0, int(height * 0.8)), (width, height), (150, 170, 190), -1)  # table

    lean = 1.0 + 0.12 * get("lean_forward")
    centre_x = width / 2 + unit * 0.9 * (get("head_turn_left") - get("head_turn_right"))
    centre_y = height * 0.36 - unit * 0.5 * get("head_tilt_up")
    radius = unit * 1.7 * lean
    point = lambda x, y: (int(round(x)), int(round(y)))  # noqa: E731

    shoulder_y = height * 0.62
    left_shoulder = (width / 2 + unit * 2.4 * lean, shoulder_y)
    right_shoulder = (width / 2 - unit * 2.4 * lean, shoulder_y)
    cv2.line(canvas, point(*left_shoulder), point(*right_shoulder), (60, 60, 60), 6)
    cv2.line(
        canvas, point(width / 2, shoulder_y), point(centre_x, centre_y + radius), (60, 60, 60), 6
    )

    # Right arm: rest on the table, or raised, on the chest, or pointing to the subject's right.
    rest = np.array([right_shoulder[0] - unit * 0.6, height * 0.8])
    targets = {
        "right_hand_raise": np.array([right_shoulder[0] - unit * 0.8, shoulder_y - unit * 0.6]),
        "right_hand_to_chest": np.array([width / 2, shoulder_y + unit * 1.0]),
        "right_hand_point_right": np.array([right_shoulder[0] - unit * 3.6, shoulder_y]),
    }
    wrist = rest.copy()
    for action, target in targets.items():
        wrist = wrist + get(action) * (target - rest)
    cv2.line(canvas, point(*right_shoulder), point(*wrist), (60, 60, 60), 6)
    cv2.circle(canvas, point(*wrist), int(unit * 0.35), (60, 60, 60), -1)
    cv2.line(
        canvas,
        point(*left_shoulder),
        point(left_shoulder[0] + unit * 0.6, height * 0.8),
        (60, 60, 60),
        6,
    )

    cv2.circle(canvas, point(centre_x, centre_y), int(radius), (205, 215, 235), -1)
    cv2.circle(canvas, point(centre_x, centre_y), int(radius), (40, 40, 40), 3)
    eye_open = 1.0 - 0.9 * get("eyes_close") + 0.4 * get("surprise")
    brow_y = centre_y - radius * (0.55 + 0.18 * get("surprise") - 0.12 * get("brow_furrow"))
    for side in (-1, 1):
        eye_x = centre_x + side * radius * 0.42
        eye_y = centre_y - radius * 0.15
        axes = (int(radius * 0.2), max(1, int(radius * 0.13 * eye_open)))
        cv2.ellipse(canvas, point(eye_x, eye_y), axes, 0, 0, 360, (250, 250, 250), -1)
        cv2.ellipse(canvas, point(eye_x, eye_y), axes, 0, 0, 360, (40, 40, 40), 2)
        pupil_x = eye_x + radius * 0.1 * get("gaze_left")
        if eye_open > 0.3:
            cv2.circle(canvas, point(pupil_x, eye_y), max(1, int(radius * 0.07)), (20, 20, 20), -1)
        inner = brow_y + radius * 0.1 * get("brow_furrow")
        cv2.line(
            canvas, point(eye_x - side * radius * 0.2, inner),
            point(eye_x + side * radius * 0.2, brow_y),
            (40, 40, 40), 3,
        )  # fmt: skip
    mouth_y = centre_y + radius * 0.5
    curve = int(radius * (0.06 + 0.2 * get("smile") + 0.25 * get("surprise")))
    cv2.ellipse(
        canvas,
        point(centre_x, mouth_y),
        (int(radius * 0.4), max(1, curve)),
        0,
        0,
        180,
        (40, 40, 40),
        3,
    )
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
    """Signals at the sampled timestamps, scaled to plausible raw ranges, with optional noise."""
    rng = np.random.default_rng(seed)
    signals = {}
    for action, curve in timeline.progress.items():
        values = np.interp(timestamps_s, timeline.times_s, curve)
        scale = 30.0 if ACTIONS[action].region == "head" else 1.0
        values = 0.05 * scale + 0.7 * scale * values + rng.normal(0.0, noise * scale, len(values))
        signals[action] = [round(float(v), 5) for v in values]
    return signals


def write_signals(
    path: Path, timestamps_s: Sequence[float], signals: dict[str, list[float]]
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"timestamps_s": list(timestamps_s), "signals": signals}), encoding="utf-8"
    )
