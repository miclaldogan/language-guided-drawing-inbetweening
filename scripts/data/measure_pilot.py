"""Motion curves of the processed pilot clips, with the hand-held camera's motion removed.

python scripts/data/measure_pilot.py --root data/processed/pilot

The camera follows the performer, so walking hardly moves them inside the frame. The camera's
own motion is estimated from background corners (outside the performer's box) and added back:
``travel`` is the performer's position relative to the room, in image heights. Arms, torso and
head use the pipeline's pose signals. Writes ``curves.json`` per clip.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

from language_guided_drawing_inbetweening.preprocessing.frames import load_index
from language_guided_drawing_inbetweening.preprocessing.landmarks import load_observations
from language_guided_drawing_inbetweening.preprocessing.signals import MIN_VISIBILITY, SIGNALS

POSE_SIGNALS = {"arms": "arms_up", "torso": "bow", "head": "look_up"}


def background_shift(previous, current, box) -> tuple[float, float, bool]:
    """Camera-induced image shift between two gray frames, and whether it could be measured."""
    mask = np.full(previous.shape, 255, np.uint8)
    x0, y0, x1, y1 = box
    mask[y0:y1, x0:x1] = 0
    corners = cv2.goodFeaturesToTrack(previous, 300, 0.01, 6, mask=mask)
    if corners is None or len(corners) < 12:
        return 0.0, 0.0, False
    moved, ok, _ = cv2.calcOpticalFlowPyrLK(previous, current, corners, None, winSize=(21, 21))
    good = ok.ravel() == 1
    if good.sum() < 12:
        return 0.0, 0.0, False
    delta = (moved[good] - corners[good]).reshape(-1, 2)
    median = np.median(delta, axis=0)
    return float(median[0]), float(median[1]), True


def smooth(values: np.ndarray, width: int = 5) -> np.ndarray:
    pad = np.pad(values, width // 2, mode="edge")
    return np.convolve(pad, np.ones(width) / width, mode="valid")


def fill(values: np.ndarray) -> np.ndarray | None:
    good = np.isfinite(values)
    if good.mean() < 0.6:
        return None
    return np.interp(np.arange(len(values)), np.nonzero(good)[0], values[good])


def curves(clip: Path) -> dict:
    index = load_index(clip / "real")
    observations = load_observations(clip / "pose.jsonl")
    grays = [
        cv2.imread(str(clip / "real" / index.frame_name(i)), 0) for i in range(len(observations))
    ]
    height, width = grays[0].shape

    body_x = np.full(len(grays), np.nan)
    boxes = []
    for i, obs in enumerate(observations):
        box = (width // 3, 0, 2 * width // 3, height)
        if obs.pose:
            points = [(p[0] * height, p[1] * height) for p in obs.pose.values() if p[2] >= 0.3]
            if points:
                xs, ys = zip(*points, strict=True)
                box = (
                    max(int(min(xs)) - 45, 0), max(int(min(ys)) - 50, 0),
                    min(int(max(xs)) + 45, width), height,
                )  # fmt: skip
            shoulders = [obs.pose[n] for n in ("left_shoulder", "right_shoulder")]
            seen = [p[0] for p in shoulders if p[2] >= MIN_VISIBILITY]
            if seen:
                body_x[i] = np.mean(seen)
        boxes.append(box)

    camera, misses = [0.0], 0
    for i in range(1, len(grays)):
        dx, _, ok = background_shift(grays[i - 1], grays[i], boxes[i - 1])
        misses += not ok
        camera.append(camera[-1] + dx / height)
    out = {"fps": index.sample_fps, "camera_misses": misses}
    body = fill(body_x)
    if body is not None:
        travel = smooth(body - np.array(camera))
        out["travel"] = [round(float(v), 4) for v in travel - travel[0]]
    for name, signal in POSE_SIGNALS.items():
        values = fill(np.array([SIGNALS[signal](o) for o in observations]))
        if values is not None:
            out[name] = [round(float(v), 2) for v in smooth(values)]
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    for clip in sorted(args.root.glob("c[0-9][0-9]")):
        if not (clip / "stats.json").is_file():
            continue
        data = curves(clip)
        (clip / "curves.json").write_text(json.dumps(data), encoding="utf-8")
        swing = {k: round(float(np.ptp(v)), 2) for k, v in data.items() if isinstance(v, list)}
        print(clip.name, "camera misses", data["camera_misses"], swing)
    return 0


if __name__ == "__main__":
    sys.exit(main())
