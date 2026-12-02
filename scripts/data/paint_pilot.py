"""Draw a pilot clip as graphite over dry gouache, and measure the result.

python scripts/data/paint_pilot.py --clips data/raw/2026-12-02-pilot --out data/processed/painted \
    --only 10 [--limit 12]

7.5 drawings per second, each held for two frames. Per clip: ``drawing/`` (PNG), ``film.mp4``
(drawing), ``compare.mp4`` (recording | drawing) and ``metrics.json``:

* joint error: the pose model run on the recording and on the drawing, distance as % of height;
* boil: change between consecutive drawings left after motion compensation, inside the body, for
  strokes carried by the motion and for strokes placed afresh in every drawing.
"""

from __future__ import annotations

import argparse
import json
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

from language_guided_drawing_inbetweening.stylization.illustrate import zoom_crop
from language_guided_drawing_inbetweening.stylization.painterly import SketchPainter, segment_body

from process_pilot import CACHE, draw, load_generator
from redraw_pilot import FPS, H, W, read_crops, segment

JOINTS = {
    "nose": 0, "ear": 8, "shoulder_l": 11, "shoulder_r": 12, "elbow_l": 13, "elbow_r": 14,
    "wrist_l": 15, "wrist_r": 16, "hip_l": 23, "hip_r": 24,
}  # fmt: skip


def learned_lines(net, big: np.ndarray, solid: np.ndarray, regions) -> np.ndarray:
    """Pencil coverage 0..1; head and hands are drawn from an enlarged crop."""
    small = cv2.resize(big, (768, 480), interpolation=cv2.INTER_AREA)
    line = cv2.resize(draw(net, small), (W, H), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    for n, (x, y, r) in enumerate(regions):
        zoomed = zoom_crop(big, (x, y, r), 448 if n == 0 else 256)
        if zoomed is None:
            continue
        crop, (x0, y0), (kx, ky) = zoomed
        soft = cv2.GaussianBlur(crop, (0, 0), 2.5).astype(np.float32)
        sharp = np.clip(1.6 * crop.astype(np.float32) - 0.6 * soft, 0, 255).astype(np.uint8)
        w, h = round(crop.shape[1] / kx), round(crop.shape[0] / ky)
        local = cv2.resize(draw(net, sharp), (w, h), interpolation=cv2.INTER_AREA)
        window = slice(y0, y0 + h), slice(x0, x0 + w)
        t = np.clip((r - np.hypot(xx[window] - x, yy[window] - y)) / (0.25 * r), 0, 1)
        line[window] = line[window] * (1 - t) + local * t
    near = cv2.GaussianBlur(cv2.dilate(solid, np.ones((5, 5))), (0, 0), 1.5)
    return np.clip((255 - line) / 255 * near, 0, 1)


def flow_between(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Optical flow from ``a`` to ``b`` at full size."""
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    gray = [cv2.cvtColor(cv2.resize(v, (W // 2, H // 2)), cv2.COLOR_BGR2GRAY) for v in (a, b)]
    return cv2.resize(dis.calc(*gray, None), (W, H)) * 2


def landmarker():
    return vision.PoseLandmarker.create_from_options(
        vision.PoseLandmarkerOptions(
            base_options=mp_python.BaseOptions(
                model_asset_path=str(CACHE / "mediapipe" / "pose_landmarker_heavy.task")
            )
        )
    )


def joints(model, bgr: np.ndarray):
    rgb = np.ascontiguousarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
    found = model.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)).pose_landmarks
    if not found:
        return None
    return {n: (found[0][k].x * W, found[0][k].y * H, found[0][k].visibility)
            for n, k in JOINTS.items()}  # fmt: skip


def boil(drawings, flows, solids) -> float:
    """Mean absolute change (0..1) that the recording's own motion does not explain."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    total = []
    for i in range(1, len(drawings)):
        back = flows[i][1]
        x, y = xx + back[..., 0], yy + back[..., 1]
        before = cv2.remap(drawings[i - 1], x, y, cv2.INTER_LINEAR)
        body = cv2.erode(solids[i].astype(np.uint8), np.ones((15, 15))) > 0
        body &= cv2.remap(solids[i - 1], x, y, cv2.INTER_LINEAR) > 0.9
        if body.any():
            total.append(np.abs(drawings[i].astype(np.float32) - before)[body].mean() / 255)
    return float(np.mean(total)) if total else float("nan")


def encode(path: Path, frames, width: int) -> None:
    process = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s",
         f"{width}x{H}", "-r", str(FPS / 2), "-i", "-", "-r", "30", "-c:v", "libx264", "-crf",
         "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    for frame in frames:
        process.stdin.write(frame.tobytes())
    process.stdin.close()
    if process.wait():
        raise RuntimeError("ffmpeg failed")


def process(video: Path, out: Path, net, limit: int | None) -> dict:
    started = time.time()
    frames = read_crops(video)[:limit]
    masks, regions = segment(frames)
    (out / "drawing").mkdir(parents=True, exist_ok=True)
    painter, loose = SketchPainter((H, W)), []
    drawings, flows, solids, bigs = [], [], [], []
    spent = {"mask": 0.0, "line": 0.0, "flow": 0.0, "paint": 0.0}
    for i, frame in enumerate(frames):
        big = cv2.resize(frame, (W, H), interpolation=cv2.INTER_CUBIC)
        areas = regions[i] or []
        t0 = time.time()
        solid = segment_body(big, masks[i].astype(np.float32), areas)
        t1 = time.time()
        pen = learned_lines(net, big, solid, areas)
        t2 = time.time()
        flow = (flow_between(bigs[-1], big), flow_between(big, bigs[-1])) if bigs else None
        t3 = time.time()
        # The contour's small errors change only every third drawing: alive, not nervous.
        seed = i // 3
        drawing = painter.frame(big, solid, areas, pen, flow[0] if flow else None, seed)
        t4 = time.time()
        for key, value in zip(spent, (t1 - t0, t2 - t1, t3 - t2, t4 - t3), strict=True):
            spent[key] += value
        if i < 16:  # ablation: the same drawing with strokes placed afresh
            loose.append(SketchPainter((H, W), 100 + 10 * i).frame(big, solid, areas, pen, None, i))
        cv2.imwrite(str(out / "drawing" / f"{i:04d}.png"), drawing)
        drawings.append(drawing), flows.append(flow), solids.append(solid), bigs.append(big)
    encode(out / "film.mp4", drawings, W)
    encode(out / "compare.mp4",
           (np.hstack(v) for v in zip(bigs, drawings, strict=True)), 2 * W)  # fmt: skip

    errors: dict[str, list[float]] = {n: [] for n in JOINTS}
    worst, seen_real, seen_drawn = [], 0, 0
    with landmarker() as model:
        for big, drawing in zip(bigs, drawings, strict=True):
            real, drawn = joints(model, big), joints(model, drawing)
            seen_real += real is not None
            seen_drawn += drawn is not None
            if not (real and drawn):
                continue
            row = []
            for n in JOINTS:
                if min(real[n][2], drawn[n][2]) > 0.5:
                    d = 100 * float(np.hypot(*np.subtract(real[n][:2], drawn[n][:2]))) / H
                    errors[n].append(d)
                    row.append(d)
            worst.append(max(row) if row else float("nan"))
    every = np.array([d for v in errors.values() for d in v])
    n = len(loose)
    result = {
        "drawings": len(drawings),
        "pose_found": {"recording": seen_real, "drawing": seen_drawn},
        "joint_error_pct": {
            "mean": float(every.mean()), "median": float(np.median(every)),
            "p95": float(np.percentile(every, 95)), "max": float(every.max()),
            "share_within_3": float((every <= 3).mean()), "pairs": int(len(every)),
        },
        "per_joint_mean": {k: float(np.mean(v)) for k, v in errors.items() if v},
        "frame_worst": worst,
        "boil": {
            "drawings": n, "carried": boil(drawings[:n], flows, solids),
            "afresh": boil(loose, flows, solids), "recording": boil(bigs[:n], flows, solids),
        },
        "seconds_per_drawing": {k: v / len(drawings) for k, v in spent.items()},
        "seconds": time.time() - started,
    }  # fmt: skip
    (out / "metrics.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clips", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", type=int, nargs="+", required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--threads", type=int, default=10)
    args = parser.parse_args()
    torch.set_num_threads(args.threads)
    net = load_generator()
    for number, video in enumerate(sorted(args.clips.glob("*.mp4")), start=1):
        if number in args.only:
            result = process(video, args.out / f"c{number:02d}", net, args.limit)
            print(f"c{number:02d}", json.dumps({k: v for k, v in result.items()
                                                if k != "frame_worst"}))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
