"""Compare inbetweening baselines that need no training, on drawings made from the pilot clips.

python scripts/evaluation/compare_baselines.py

A window is sixteen drawings at 7.5 per second. A method sees the first and the last one and
makes the fourteen in between, which are compared with the drawings of the recording. ``line``
uses the line drawings of every processed clip with non-overlapping windows, reported for the
frozen test clips; ``painted`` uses clip c10 (the style was tuned on it, so it is not a test).
"""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict

import cv2
import numpy as np

from language_guided_drawing_inbetweening.data.catalog import REPO_ROOT
from language_guided_drawing_inbetweening.evaluation.inbetween_baselines import (
    cross_dissolve,
    flow_inbetween,
)

sys.path.insert(0, str(REPO_ROOT / "scripts/data"))
from paint_pilot import joints, landmarker  # noqa: E402

N, SIZE = 16, (512, 320)


def hold(start, end, frames=N):
    """The nearer keyframe: no in-betweening at all."""
    return [start] * (frames // 2) + [end] * (frames - frames // 2)


METHODS = {"hold": hold, "dissolve": cross_dissolve, "flow": flow_inbetween}


def ssim(a, b) -> float:
    a, b = (cv2.cvtColor(v, cv2.COLOR_BGR2GRAY).astype(np.float32) for v in (a, b))
    blur = lambda v: cv2.GaussianBlur(v, (11, 11), 1.5)  # noqa: E731
    ma, mb = blur(a), blur(b)
    va, vb, cov = blur(a * a) - ma**2, blur(b * b) - mb**2, blur(a * b) - ma * mb
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    s = (2 * ma * mb + c1) * (2 * cov + c2) / ((ma**2 + mb**2 + c1) * (va + vb + c2))
    return float(s.mean())


def psnr(a, b) -> float:
    mse = float(np.mean((a.astype(np.float32) - b.astype(np.float32)) ** 2))
    return 10 * np.log10(255**2 / max(mse, 1e-6))


def mean_of(metric, out, real) -> float:
    return float(np.mean([metric(a, b) for a, b in zip(out[1:-1], real[1:-1], strict=True)]))


def moving_error(out, real) -> float:
    """Mean absolute error (0..255) only where the recorded drawings change in this window."""
    change = np.max([np.abs(v.astype(int) - real[0]).max(-1) for v in real], axis=0) > 25
    if not change.any():
        return float("nan")
    errors = [np.abs(o.astype(int) - r)[change].mean()
              for o, r in zip(out[1:-1], real[1:-1], strict=True)]  # fmt: skip
    return float(np.mean(errors))


def run(windows, model=None) -> dict:
    rows = defaultdict(lambda: defaultdict(list))
    for _clip, real in windows:
        for name, method in METHODS.items():
            t = time.perf_counter()
            out = method(real[0], real[-1])
            row = rows[name]
            row["seconds"].append(time.perf_counter() - t)
            assert (out[0] == real[0]).all() and (out[-1] == real[-1]).all()
            row["psnr"].append(mean_of(psnr, out, real))
            row["ssim"].append(mean_of(ssim, out, real))
            row["moving"].append(moving_error(out, real))
            if model is None:
                continue
            errors = []
            for a, b in zip(out[1:-1:3], real[1:-1:3], strict=True):
                big = [cv2.resize(v, (1024, 640), interpolation=cv2.INTER_CUBIC) for v in (a, b)]
                made, target = joints(model, big[0]), joints(model, big[1])
                row["found"].append(made is not None)
                if made and target:
                    errors += [100 * np.hypot(*np.subtract(made[n][:2], target[n][:2])) / 640
                               for n in made if min(made[n][2], target[n][2]) > 0.5]  # fmt: skip
            row["joint"].append(np.mean(errors) if errors else float("nan"))
    result = {"windows": len(windows), "clips": len({c for c, _ in windows})}
    for name, row in rows.items():
        result[name] = {k: round(float(np.nanmean(v)), 4) for k, v in row.items()}
        result[name]["moving_by_window"] = [round(float(v), 2) for v in row["moving"]]
    return result


def windows_of(paths, step, stride):
    out = []
    for s in range(0, len(paths) - (N - 1) * step, stride):
        frames = [cv2.imread(str(p)) for p in paths[s : s + N * step : step]]
        out.append([cv2.resize(f, SIZE, interpolation=cv2.INTER_AREA)
                    if f.shape[1] != SIZE[0] else f for f in frames])  # fmt: skip
    return out


def main() -> int:
    split = json.loads((REPO_ROOT / "docs/dataset/PILOT_SPLIT.json").read_text("utf-8"))["split"]
    root, result = REPO_ROOT / "data/processed", {}
    for part in ("test", "validation", "development"):
        windows = [
            (clip, w)
            for clip in split[part]
            for w in windows_of(sorted((root / "pilot" / clip / "line").glob("*.png")), 2, 32)
        ]
        result[f"line/{part}"] = run(windows)
    paths = sorted((root / "painted/c10/drawing").glob("*.png"))
    with landmarker() as model:
        result["painted/c10"] = run([("c10", w) for w in windows_of(paths, 1, 4)], model)
    out = REPO_ROOT / "docs/experiments/baselines_pilot.json"
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    for key, value in result.items():
        print(key, value["windows"], "windows", value["clips"], "clips")
        for m in METHODS:
            if m in value:
                print("  ", m, {k: v for k, v in value[m].items() if k != "moving_by_window"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
