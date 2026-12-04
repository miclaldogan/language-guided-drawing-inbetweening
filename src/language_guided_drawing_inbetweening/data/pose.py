"""Pose windows: the data of the first model stage.

Stage one turns a start pose, an end pose and a motion plan into the sixteen poses in
between. A pose is the nine landmarks of :data:`STAGE_POINTS` (nose, ears, shoulders,
wrists, hips), each with x and y. Ankles are left out: most recordings are framed above the
knee. Every window is expressed in its own frame of reference: the origin is the hip midpoint
of the first frame and the unit is the torso length of the first frame, so a sample does not
depend on where the performer stood or how far away the camera was. The y axis points down,
as in the image.

Two sources produce the same :class:`PoseWindow`: landmark files of recorded clips, and the
synthetic puppet, which stands in until recordings exist.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ..plan import (
    ACTIONS,
    WINDOW_FRAMES,
    MotionPlan,
    PlanEvent,
    PlanSource,
    validate_plan,
)
from ..preprocessing import synthetic as stage
from ..preprocessing.signals import MIN_VISIBILITY, POSE_POINTS, Observation
from .catalog import Catalog
from .manifest import Participant, Split, SplitManifest
from .split import window_split

STAGE_POINTS = tuple(name for name in POSE_POINTS if not name.endswith("_ankle"))
NUM_JOINTS = len(STAGE_POINTS)
POSE_DIM = NUM_JOINTS * 2
_PAIRS = [
    (STAGE_POINTS.index(f"left_{part}"), STAGE_POINTS.index(f"right_{part}"))
    for part in ("ear", "shoulder", "wrist", "hip")
]


@dataclass(frozen=True)
class PoseWindow:
    window_id: str
    participant_id: str
    scenario_id: str
    split: Split
    poses: np.ndarray  # (WINDOW_FRAMES, NUM_JOINTS, 2), normalised
    plan: MotionPlan  # measured: order and spans


def to_array(observations: Sequence[Observation]) -> np.ndarray | None:
    """Landmarks of consecutive frames as ``(T, J, 2)``; ``None`` if a frame cannot be used.

    A landmark hidden on one side of the body takes the position of its visible partner,
    which is what a side-on view shows anyway. A frame with a joint missing on both sides, or
    no detection at all, makes the whole window unusable. Ankles are not looked at.
    """
    frames = np.zeros((len(observations), NUM_JOINTS, 2), dtype=np.float32)
    for t, obs in enumerate(observations):
        if obs.pose is None or any(name not in obs.pose for name in STAGE_POINTS):
            return None
        points = [obs.pose[name] for name in STAGE_POINTS]
        seen = [point[2] >= MIN_VISIBILITY for point in points]
        for left, right in _PAIRS:
            if not seen[left] and not seen[right]:
                return None
            if not seen[left]:
                points[left] = points[right]
            elif not seen[right]:
                points[right] = points[left]
        if not seen[STAGE_POINTS.index("nose")]:
            return None
        frames[t] = [(point[0], point[1]) for point in points]
    return frames


def normalize(frames: np.ndarray) -> np.ndarray:
    """Move the first frame's hip midpoint to the origin and scale by its torso length."""
    index = STAGE_POINTS.index
    first = frames[0]
    shoulders = (first[index("left_shoulder")] + first[index("right_shoulder")]) / 2
    hips = (first[index("left_hip")] + first[index("right_hip")]) / 2
    torso = float(np.linalg.norm(shoulders - hips))
    if torso < 1e-6:
        raise ValueError("degenerate pose: shoulders and hips coincide")
    return ((frames - hips) / torso).astype(np.float32)


def to_observations(poses: np.ndarray) -> list[Observation]:
    """Back to observations, so the pipeline's own signals can measure generated motion."""
    return [
        Observation(
            pose={
                name: (float(x), float(y), 1.0)
                for name, (x, y) in zip(STAGE_POINTS, frame, strict=True)
            }
        )
        for frame in poses
    ]


def _ease(x: np.ndarray, sharpness: float) -> np.ndarray:
    """Between a straight ramp (0) and a smoothstep (1): people do not all move alike."""
    x = np.clip(x, 0.0, 1.0)
    return (1.0 - sharpness) * x + sharpness * x * x * (3.0 - 2.0 * x)


def _level_crossing(times: np.ndarray, values: np.ndarray, level: float) -> float:
    above = np.nonzero(values >= level)[0]
    i = int(above[0])
    if i == 0:
        return float(times[0])
    fraction = (level - values[i - 1]) / (values[i] - values[i - 1])
    return float(times[i - 1] + fraction * (times[i] - times[i - 1]))


def synthetic_pose_windows(
    catalog: Catalog,
    participants: Sequence[Participant],
    split: SplitManifest,
    seed: int,
    *,
    noise: float = 0.01,
) -> list[PoseWindow]:
    """Puppet performances of every catalog scene, with the planned counts and the real split.

    Each made-up participant has their own proportions and reach. Every repetition has its
    own timing: how long each action takes, how it accelerates, the pauses in between and
    where the chain sits in the window. ``noise`` is landmark jitter in torso lengths.
    """
    rng = random.Random(seed)
    jitter = np.random.default_rng(seed)
    processing, design = catalog.processing, catalog.design
    window_s = (WINDOW_FRAMES - 1) * processing.frame_step / processing.sample_fps
    frame_times = np.linspace(0.0, window_s, WINDOW_FRAMES)
    dense = np.linspace(0.0, window_s, 601)
    beat_s = 60.0 / catalog.recording.tempo_bpm

    windows: list[PoseWindow] = []
    for person in sorted(participants, key=lambda p: p.participant_id):
        body = stage.Body(
            leg=rng.uniform(0.9, 1.1),
            torso=rng.uniform(0.9, 1.1),
            arm=rng.uniform(0.9, 1.1),
            reach=rng.uniform(0.9, 1.08),
        )
        for variant in catalog.variants:
            group = window_split(split, person.participant_id, variant.id)
            if group is None:
                continue
            for take in range(1, design.takes_per_scenario + 1):
                for rep in range(1, design.reps_per_take + 1):
                    while True:
                        durations = [
                            ACTIONS[a].beats * beat_s * rng.uniform(0.85, 1.3)
                            for a in variant.order
                        ]
                        gaps = [rng.uniform(0.0, 0.2) for _ in variant.order[1:]]
                        total = sum(durations) + sum(gaps)
                        if total > window_s - 0.5:
                            scale = (window_s - 0.5) / total
                            durations = [d * scale for d in durations]
                            gaps = [g * scale for g in gaps]
                            total = window_s - 0.5
                        start = rng.uniform(0.2, window_s - total - 0.2)
                        curves, dense_curves, events = {}, {}, []
                        for position, action in enumerate(variant.order):
                            sharpness = rng.uniform(0.3, 1.0)
                            end = start + durations[position]
                            curves[action] = _ease((frame_times - start) / (end - start), sharpness)
                            dense_curve = _ease((dense - start) / (end - start), sharpness)
                            dense_curves[action] = dense_curve
                            events.append(
                                PlanEvent(
                                    order=position + 1,
                                    action=action,
                                    region=ACTIONS[action].region,
                                    span=(
                                        round(
                                            _level_crossing(dense, dense_curve, 0.1) / window_s, 4
                                        ),
                                        round(
                                            _level_crossing(dense, dense_curve, 0.9) / window_s, 4
                                        ),
                                    ),
                                )
                            )
                            start = end + (gaps[position] if position < len(gaps) else 0.0)
                        plan = MotionPlan(source=PlanSource.MEASURED, events=tuple(events))
                        if not validate_plan(plan):
                            break
                    observations = [
                        stage.observation({a: float(c[t]) for a, c in curves.items()}, body)
                        for t in range(WINDOW_FRAMES)
                    ]
                    poses = normalize(to_array(observations))
                    poses = poses + jitter.normal(0.0, noise, poses.shape).astype(np.float32)
                    clip_id = f"{person.participant_id}_{variant.id}_T{take}"
                    windows.append(
                        PoseWindow(
                            window_id=f"{clip_id}_R{rep}",
                            participant_id=person.participant_id,
                            scenario_id=variant.id,
                            split=group,
                            poses=poses,
                            plan=plan,
                        )
                    )
    return windows


def recorded_pose_windows(data_root, sample_fps: int) -> tuple[list[PoseWindow], list[str]]:
    """Pose windows of recorded clips: the window manifest joined with the landmark files.

    Returns the usable windows and one line per window that had to be left out.
    """
    from ..preprocessing.build import Layout
    from ..preprocessing.landmarks import load_observations
    from .io import read_jsonl
    from .manifest import WindowRecord

    layout = Layout(data_root)
    windows, skipped = [], []
    cache: dict[str, list[Observation]] = {}
    for record in read_jsonl(layout.windows_manifest, WindowRecord):
        if record.clip_id not in cache:
            path = layout.landmarks(record.clip_id)
            cache[record.clip_id] = load_observations(path) if path.is_file() else []
        observations = cache[record.clip_id]
        indices = [round(stamp * sample_fps) for stamp in record.source_timestamps_s]
        if not observations or indices[-1] >= len(observations):
            skipped.append(f"{record.window_id}: no landmarks")
            continue
        frames = to_array([observations[i] for i in indices])
        if frames is None:
            skipped.append(f"{record.window_id}: a landmark is missing in at least one frame")
            continue
        participant_id, scenario_id, _ = record.clip_id.split("_")
        windows.append(
            PoseWindow(
                window_id=record.window_id,
                participant_id=participant_id,
                scenario_id=scenario_id,
                split=record.split,
                poses=normalize(frames),
                plan=record.plan,
            )
        )
    return windows, skipped
