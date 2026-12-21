"""100STYLE motion capture -> stage-one pose windows (16 frames, 3 s, eleven landmarks).

Same window as the recordings: 16 frames taken every 3rd frame of a 15 FPS stream, so
3 s at an effective 5 FPS. Each window is seen by one fixed camera at a random yaw around
the performer (front, side, back and everything between) with a little pitch, and is
normalised exactly like recorded windows (ankle midpoint of the first frame at the origin,
torso length of the first frame as the unit, y down).

python style100_poses.py OUT.npz [STRIDE_S]
"""

import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from style100_render import CUTS, DESC, ROOT, coco, fk, parse

MOTIONS = {
    "FW": "walks forward",
    "BW": "walks backward",
    "SW": "steps sideways",
    "FR": "runs forward",
    "BR": "runs backward",
    "SR": "runs sideways",
    "ID": "stands in place",
    "TR1": "changes between gaits",
}
# POSE_POINTS order: nose, l_ear, r_ear, l_sh, r_sh, l_wrist, r_wrist, l_hip, r_hip, l_ankle, r_ankle
PICK = [0, 3, 4, 5, 6, 9, 10, 11, 12, 15, 16]
WIN, STEP = 16, 12  # 60 FPS mocap: every 12th frame = 5 FPS, 16 frames = 3 s


def view(K, yaw, pitch):
    """Orthographic camera: rotate about the vertical axis, tilt, drop depth; y points down."""
    c, s = np.cos(yaw), np.sin(yaw)
    x = K[..., 0] * c - K[..., 2] * s
    z = K[..., 0] * s + K[..., 2] * c
    y = K[..., 1]
    cp, sp = np.cos(pitch), np.sin(pitch)
    y2 = y * cp - z * sp
    return np.stack([x, -y2], -1)


def normalize(f):
    a = (f[0, 9] + f[0, 10]) / 2
    t = np.linalg.norm((f[0, 3] + f[0, 4]) / 2 - (f[0, 7] + f[0, 8]) / 2)
    return (f - a) / t


def main(out, stride_s=1.0):
    rng = np.random.default_rng(0)
    poses, meta = [], []
    for style in sorted(CUTS):
        for mot, verb in MOTIONS.items():
            a, b = CUTS[style].get(f"{mot}_START", "N/A"), CUTS[style].get(f"{mot}_STOP", "N/A")
            path = f"{ROOT}/{style}/{style}_{mot}.bvh"
            if a == "N/A" or not os.path.exists(path):
                continue
            names, par, off, chan, data, dt = parse(path)
            assert abs(dt - 1 / 60) < 1e-4, (path, dt)
            a, b = int(a), min(int(b), len(data))
            if b - a < WIN * STEP:
                continue
            P = fk(names, par, off, chan, data[a:b])
            K, _ = coco(names, P)
            K = K[:, PICK]
            for t0 in range(0, len(K) - (WIN - 1) * STEP, int(stride_s * 60)):
                yaw = rng.uniform(0, 2 * np.pi)
                pitch = np.radians(rng.uniform(-5, 15))
                f = view(K[t0 : t0 + (WIN - 1) * STEP + 1 : STEP], yaw, pitch)
                poses.append(normalize(f).astype(np.float32))
                meta.append((style, mot, round(float(np.degrees(yaw)), 1), a + t0))
    poses = np.stack(poses)
    np.savez_compressed(
        out,
        poses=poses,
        style=np.array([m[0] for m in meta]),
        motion=np.array([m[1] for m in meta]),
        yaw=np.array([m[2] for m in meta], np.float32),
        start=np.array([m[3] for m in meta]),
    )
    json.dump(
        {
            "source": "100STYLE (Ian Mason et al., Zenodo 8127870), CC BY 4.0",
            "windows": len(poses),
            "styles": len(set(m[0] for m in meta)),
            "motions": MOTIONS,
            "descriptions": DESC,
            "frames": WIN,
            "fps": 5,
            "stride_s": stride_s,
        },
        open(out.replace(".npz", ".json"), "w"),
        indent=1,
    )
    print(len(poses), "windows from", len(set(m[0] for m in meta)), "styles ->", out)


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 1.0)
