"""Pose windows from the pilot recordings, for testing what 100STYLE teaches.

real_windows.py extract                 MediaPipe landmarks at 15 FPS for every pilot clip
real_windows.py windows OUT.npz         16-frame windows (every 3rd frame, 3 s), stride 1 s

Only windows where every frame has a usable full body (to_array) are kept. Images stay on
this computer; only landmark coordinates are written.
"""

import glob
import sys
from pathlib import Path

import cv2
import numpy as np

from language_guided_drawing_inbetweening.data.pose import normalize, to_array
from language_guided_drawing_inbetweening.preprocessing.landmarks import (
    LandmarkExtractor,
    load_observations,
    save_observations,
)

PILOTS = ["data/raw/2026-12-03-pilot2", "data/raw/2026-12-03-pilot3"]
LM = Path("data/interim/landmarks_pilot")
FPS = 15


def person(pilot, clip):
    """Rough performer label per clip, for person-disjoint splits (from looking at the clips)."""
    n = int(clip[1:])
    if pilot.endswith("pilot3"):
        if n <= 14:
            return "P3_blue"
        if n <= 26:
            return "P3_red"
        if n <= 32:
            return "pair"
        return "green"
    return "pilot2"


def extract():
    ex = LandmarkExtractor(Path("model_cache/mediapipe/pose_landmarker_full.task"))
    for pilot in PILOTS:
        for f in sorted(glob.glob(f"{pilot}/*.mp4")):
            out = LM / Path(pilot).name / (Path(f).stem + ".jsonl")
            if out.exists():
                continue
            c = cv2.VideoCapture(f)
            dur = c.get(7) / c.get(5)
            c.release()
            obs = ex.run(Path(f), [i / FPS for i in range(int(dur * FPS))])
            save_observations(out, obs)
            print(out, len(obs), flush=True)


def no_ankles(o):
    """Most clips are framed above the knee: ankles take the hip position, which the
    transfer test then ignores (it scores nose, ears, shoulders, wrists and hips only)."""
    if o.pose is None:
        return o
    from language_guided_drawing_inbetweening.preprocessing.signals import Observation

    p = dict(o.pose)
    for side in ("left", "right"):
        h = p[f"{side}_hip"]
        p[f"{side}_ankle"] = (h[0], h[1], 1.0 if h[2] >= 0.5 else 0.0)
    return Observation(pose=p)


def windows(out):
    P, meta = [], []
    for pilot in PILOTS:
        for f in sorted((LM / Path(pilot).name).glob("*.jsonl")):
            obs = load_observations(f)
            for t0 in range(0, len(obs) - 45, FPS):
                fr = to_array(obs[t0 : t0 + 46 : 3])  # nine points, ankles ignored
                if fr is None:
                    continue
                try:
                    P.append(normalize(fr))
                except ValueError:
                    continue
                meta.append((Path(pilot).name, f.stem, person(pilot, f.stem), t0))
    np.savez_compressed(
        out,
        poses=np.stack(P),
        pilot=np.array([m[0] for m in meta]),
        clip=np.array([m[1] for m in meta]),
        person=np.array([m[2] for m in meta]),
        start=np.array([m[3] for m in meta]),
    )
    from collections import Counter

    print(len(P), "windows", Counter(m[2] for m in meta))


if __name__ == "__main__":
    extract() if sys.argv[1] == "extract" else windows(sys.argv[2])
