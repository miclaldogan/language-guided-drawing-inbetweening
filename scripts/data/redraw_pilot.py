"""Redraw the pilot clips as hand-drawn animation: pen strokes, flat colour, on twos.

python scripts/data/redraw_pilot.py --clips data/raw/2026-12-02-pilot --out data/processed/drawn \
    [--only 9 13] [--shard 0/4]

One drawing every second sampled frame (7.5 drawings per second, each held for two frames), as
in limited animation. Writes ``ink/`` (lines on paper), ``colour/`` and ``drawn.mp4``
(recording | ink | colour) per clip, plus ``hero.mp4`` (colour only).
"""

from __future__ import annotations

import argparse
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

from language_guided_drawing_inbetweening.stylization.illustrate import illustrate

from process_pilot import CACHE, draw, load_generator

W, H = 1280, 800
FPS = 15
INK = np.array([50, 42, 38], np.float32)
_rng = np.random.default_rng(0)
GRAIN = cv2.GaussianBlur(_rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 0.8)
PAPER = np.array([228, 240, 246], np.float32)[None, None] + GRAIN[..., None] * 5


def read_crops(path: Path):
    """Central 8:5 crops at 7.5 per second, by timestamp."""
    cap = cv2.VideoCapture(str(path))
    wanted, frames = 0.0, []
    while True:
        ok, frame = cap.read()
        if not ok:
            return frames
        if cap.get(cv2.CAP_PROP_POS_MSEC) / 1000 + 1e-3 >= wanted:
            h, w = frame.shape[:2]
            cw = int(h * 1.6)
            x0 = (w - cw) // 2
            frames.append(np.ascontiguousarray(frame[:, x0 : x0 + cw]))
            wanted += 2 / FPS


def segment(frames):
    options = vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(
            model_asset_path=str(CACHE / "mediapipe" / "pose_landmarker_heavy.task")
        ),
        running_mode=vision.RunningMode.VIDEO,
        output_segmentation_masks=True,
    )
    masks, heads = [], []
    with vision.PoseLandmarker.create_from_options(options) as pose:
        for i, frame in enumerate(frames):
            image = mp.Image(
                image_format=mp.ImageFormat.SRGB,
                data=np.ascontiguousarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)),
            )
            result = pose.detect_for_video(image, int(i * 2000 / FPS))
            if not result.pose_landmarks:
                masks.append(np.zeros((H, W), np.float32))
                heads.append(None)
                continue
            mask = np.squeeze(result.segmentation_masks[0].numpy_view()).astype(np.float32)
            masks.append(cv2.resize(mask, (W, H)).astype(np.float16))
            m = result.pose_landmarks[0]
            at = lambda k, m=m: np.array([m[k].x * W, m[k].y * H])  # noqa: E731
            centre = np.mean([at(0), at(7), at(8)], axis=0)
            size = max(np.linalg.norm((at(11) + at(12)) / 2 - centre), 40)
            regions = [(*centre, 1.05 * size)]
            for wrist, finger in ((15, 19), (16, 20)):
                if m[wrist].visibility > 0.6:
                    regions.append((*(0.35 * at(wrist) + 0.65 * at(finger)), 0.5 * size))
            heads.append(regions)
    return masks, heads


def render(net, frame, mask, regions, seed: int):
    """Recording, ink-on-paper and coloured versions of one frame."""
    big = cv2.resize(frame, (W, H), interpolation=cv2.INTER_CUBIC)
    lines, flat, solid = illustrate(
        big, mask.astype(np.float32), regions, lambda image: draw(net, image), seed
    )
    lines = np.clip(lines * (0.93 + 0.1 * GRAIN), 0, 1)[..., None]
    inside = cv2.GaussianBlur(solid, (0, 0), 1.0)[..., None]
    bw = PAPER * (1 - lines) + INK * lines
    col = PAPER * (1 - inside) + (0.9 * flat + 0.1 * PAPER) * inside
    col = col * (1 - lines) + INK * lines
    return big, *(np.clip(v, 0, 255).astype(np.uint8) for v in (bw, col))


def process(video: Path, out: Path, net) -> None:
    started = time.time()
    frames = read_crops(video)
    masks, heads = segment(frames)
    for kind in ("ink", "colour"):
        (out / kind).mkdir(parents=True, exist_ok=True)

    encode = lambda name, width: subprocess.Popen(  # noqa: E731
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
         "-s", f"{width}x{H}", "-r", str(FPS / 2), "-i", "-", "-r", "30", "-c:v", "libx264",
         "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out / name)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    triple, hero = encode("drawn.mp4", W * 3), encode("hero.mp4", W)
    for i, (frame, mask, regions) in enumerate(zip(frames, masks, heads, strict=True)):
        big, bw, col = render(net, frame, mask, regions, seed=i)
        cv2.imwrite(str(out / "ink" / f"{i:04d}.png"), bw)
        cv2.imwrite(str(out / "colour" / f"{i:04d}.png"), col)
        triple.stdin.write(np.hstack([big, bw, col]).tobytes())
        hero.stdin.write(col.tobytes())
    for process_ in (triple, hero):
        process_.stdin.close()
        process_.wait()
    (out / "done").touch()
    print(f"{out.name} {len(frames)} drawings {time.time() - started:.0f}s", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clips", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", type=int, nargs="+")
    parser.add_argument("--shard", default="0/1")
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    torch.set_num_threads(args.threads)
    cv2.setNumThreads(args.threads)
    part, parts = map(int, args.shard.split("/"))
    net = load_generator()
    chosen = [
        (n, v)
        for n, v in enumerate(sorted(args.clips.glob("*.mp4")), start=1)
        if not args.only or n in args.only
    ]
    for k, (number, video) in enumerate(chosen):
        if k % parts == part and not (args.out / f"c{number:02d}" / "done").exists():
            process(video, args.out / f"c{number:02d}", net)
    return 0


if __name__ == "__main__":
    sys.exit(main())
