"""Pilot footage to sketch drawings: frames, person mask, pose, learned line art, preview video.

python scripts/data/process_pilot.py --clips data/raw/2026-12-02-pilot --out data/processed/pilot \
    [--only 9 13] [--shard 0/5]

Unlike the XDoG stage, this one isolates the performer with the pose model's segmentation mask
(the pilot was filmed hand-held in a cluttered room) and draws with the pretrained "Informative
Drawings" generator. Both models were trained elsewhere; nothing is fitted on these clips.

Per clip ``cNN`` it writes ``real/``, ``line/`` (PNG, 15 FPS, 512x320), ``pose.jsonl``,
``stats.json`` and ``preview.mp4`` (recording | pose | drawing).
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
import torch
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from language_guided_drawing_inbetweening.data import load_catalog
from language_guided_drawing_inbetweening.data.catalog import REPO_ROOT
from language_guided_drawing_inbetweening.data.config import load_pipeline_config
from language_guided_drawing_inbetweening.preprocessing.frames import extract_frames, load_index
from language_guided_drawing_inbetweening.preprocessing.landmarks import (
    _POSE_INDEX,
    save_observations,
)
from language_guided_drawing_inbetweening.preprocessing.probe import probe_video, sha256_file
from language_guided_drawing_inbetweening.preprocessing.signals import MIN_VISIBILITY, Observation
from language_guided_drawing_inbetweening.stylization.temporal import (
    FarnebackFlow,
    compute_flows,
    flicker_score,
    stabilize,
)
from language_guided_drawing_inbetweening.stylization.xdog import ink_ratio, to_gray01

CACHE = REPO_ROOT / "model_cache"
BONES = (
    ("nose", "left_ear"), ("left_shoulder", "right_shoulder"), ("left_shoulder", "left_wrist"),
    ("right_shoulder", "right_wrist"), ("left_shoulder", "left_hip"),
    ("right_shoulder", "right_hip"), ("left_hip", "right_hip"), ("left_hip", "left_ankle"),
    ("right_hip", "right_ankle"), ("left_ear", "left_shoulder"),
)  # fmt: skip


def load_generator():
    sys.path.insert(0, str(CACHE / "repos" / "informative-drawings"))
    from model import Generator

    net = Generator(3, 1, 3)
    weights = CACHE / "informative_drawings" / "model.pth"
    net.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
    return net.eval()


def draw(net, bgr: np.ndarray) -> np.ndarray:
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    x = torch.from_numpy(rgb).permute(2, 0, 1).float()[None] / 255
    with torch.no_grad():
        y = net(x)[0, 0].numpy()
    return (np.clip(y, 0, 1) * 255).astype(np.uint8)


def soft_mask(mask: np.ndarray) -> np.ndarray:
    m = np.clip((cv2.GaussianBlur(mask, (0, 0), 1.5) - 0.3) / 0.3, 0, 1)
    return cv2.dilate(m, np.ones((5, 5)))


def ink(drawing: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Keep the performer's lines, deepen faint pencil strokes, leave the page white."""
    dark = (255.0 - drawing) * mask
    return (255 - np.clip(dark * 1.25, 0, 255)).astype(np.uint8)


def pose_panel(frame: np.ndarray, obs: Observation) -> np.ndarray:
    panel = (frame * 0.35 + 255 * 0.65).astype(np.uint8)
    if obs.pose is None:
        return panel
    height = frame.shape[0]
    at = lambda n: (int(obs.pose[n][0] * height), int(obs.pose[n][1] * height))  # noqa: E731
    seen = lambda n: obs.pose[n][2] >= MIN_VISIBILITY  # noqa: E731
    for a, b in BONES:
        if seen(a) and seen(b):
            cv2.line(panel, at(a), at(b), (60, 46, 122), 3, cv2.LINE_AA)
    for name in obs.pose:
        if seen(name):
            cv2.circle(panel, at(name), 5, (40, 120, 240), -1, cv2.LINE_AA)
    return panel


def process(video: Path, out: Path, net, catalog, config) -> dict:
    started = time.time()
    info = probe_video(video)
    sha = sha256_file(video)
    real = out / "real"
    real.parent.mkdir(parents=True, exist_ok=True)
    extract_frames(
        video, real, src_width=info.width, src_height=info.height, source_sha256=sha,
        processing=catalog.processing, config=config.extract,
    )  # fmt: skip
    index = load_index(real)
    names = [index.frame_name(i) for i in range(len(index.timestamps_s))]
    frames = [cv2.imread(str(real / name)) for name in names]

    options = vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(
            model_asset_path=str(CACHE / "mediapipe" / "pose_landmarker_heavy.task")
        ),
        running_mode=vision.RunningMode.VIDEO,
        output_segmentation_masks=True,
    )
    observations, masks = [], []
    with vision.PoseLandmarker.create_from_options(options) as pose:
        for i, frame in enumerate(frames):
            rgb = np.ascontiguousarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            result = pose.detect_for_video(image, int(i * 1000 / index.sample_fps))
            if not result.pose_landmarks:
                observations.append(Observation())
                masks.append(np.zeros(frame.shape[:2], np.float32))
                continue
            marks, aspect = result.pose_landmarks[0], frame.shape[1] / frame.shape[0]
            observations.append(
                Observation(
                    pose={
                        n: (
                            float(marks[k].x) * aspect,
                            float(marks[k].y),
                            float(marks[k].visibility),
                        )
                        for n, k in _POSE_INDEX.items()
                    }
                )
            )
            masks.append(np.squeeze(result.segmentation_masks[0].numpy_view()).astype(np.float32))

    raw = [ink(draw(net, f), soft_mask(m)) for f, m in zip(frames, masks, strict=True)]
    grays = [to_gray01(f) for f in frames]
    flow = FarnebackFlow()
    flows = compute_flows(grays, flow)
    lines = stabilize(raw, grays, flow, config.lineart.temporal, flows=flows)

    line_dir = out / "line"
    shutil.rmtree(line_dir, ignore_errors=True)
    line_dir.mkdir(parents=True)
    for name, line in zip(names, lines, strict=True):
        cv2.imwrite(str(line_dir / name), line)
    save_observations(out / "pose.jsonl", observations)
    write_preview(out / "preview.mp4", frames, observations, lines, index.sample_fps)

    found = [o for o in observations if o.pose]
    share = lambda *ns: round(  # noqa: E731
        sum(any(o.pose[n][2] >= MIN_VISIBILITY for n in ns) for o in found) / max(len(found), 1), 3
    )
    stats = {
        "source": video.name,
        "sha256": sha,
        "duration_s": info.duration_s,
        "source_size": [info.width, info.height],
        "source_fps": info.fps_nominal,
        "frames": len(frames),
        "pose_found": len(found),
        "visible": {
            "wrists": share("left_wrist", "right_wrist"),
            "hips": share("left_hip", "right_hip"),
            "ankles": share("left_ankle", "right_ankle"),
        },
        "ink_ratio": round(float(np.mean([ink_ratio(x, 200) for x in lines])), 4),
        "flicker_raw": round(flicker_score(raw, grays, flow, flows=flows), 5),
        "flicker_stabilized": round(flicker_score(lines, grays, flow, flows=flows), 5),
        "seconds": round(time.time() - started, 1),
    }
    (out / "stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    return stats


def write_preview(path: Path, frames, observations, lines, fps: int) -> None:
    height, width = frames[0].shape[:2]
    process = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
         "-s", f"{width * 3}x{height}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "20",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    for frame, obs, line in zip(frames, observations, lines, strict=True):
        row = np.hstack([frame, pose_panel(frame, obs), cv2.cvtColor(line, cv2.COLOR_GRAY2BGR)])
        process.stdin.write(row.tobytes())
    process.stdin.close()
    if process.wait():
        raise RuntimeError("ffmpeg failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clips", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", type=int, nargs="+")
    parser.add_argument("--shard", default="0/1", help="i/n: process every n-th clip")
    parser.add_argument("--threads", type=int, default=0)
    args = parser.parse_args()
    if args.threads:
        torch.set_num_threads(args.threads)
        cv2.setNumThreads(args.threads)
    part, parts = map(int, args.shard.split("/"))

    net, catalog, config = load_generator(), load_catalog(), load_pipeline_config()
    for number, video in enumerate(sorted(args.clips.glob("*.mp4")), start=1):
        if (args.only and number not in args.only) or number % parts != part:
            continue
        stats = process(video, args.out / f"c{number:02d}", net, catalog, config)
        print(
            f"c{number:02d} {stats['frames']} frames, pose {stats['pose_found']}, flicker"
            f" {stats['flicker_raw']:.4f} -> {stats['flicker_stabilized']:.4f},"
            f" {stats['seconds']:.0f}s",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
