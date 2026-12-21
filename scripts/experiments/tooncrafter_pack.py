"""Pack the stage-two inputs for ToonCrafter (run on Colab), and read its results back.

tooncrafter_pack.py pack     -> data/processed/stage2_tooncrafter/inputs.zip
tooncrafter_pack.py score    <- data/processed/stage2_tooncrafter/results.zip (from Colab)

ToonCrafter works at 512x320 (landscape). The 384x512 portrait crops of stage2_v0.py are
scaled to 240x320 and centred on a white 512x320 canvas; `score` cuts the same box out of
the outputs and scales it back, so all methods are scored against the same recorded line art.

Per window the zip holds (no photo, no ground-truth frame; line drawings only):
  start.png, end.png            line art of the first and last recorded frame
  guide_stage1/00..15.png       stage one poses + skeleton warp (stage2_v0) = sketch guidance
  guide_linear/00..15.png       same, with straight-line poses (does stage one help?)
  prompt.txt                    one sentence from the plan
"""

import json
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "data/interim/labels"  # labels and results, on this computer only
SRC = ROOT / "data/processed/stage2_v0"
OUT = ROOT / "data/processed/stage2_tooncrafter"
TW, TH = 512, 320
CW, CH = 384, 512
S = TH / CH  # 0.625
BW, BH = round(CW * S), TH  # 240 x 320
X0 = (TW - BW) // 2
T = 16
INK = 200  # line pixel threshold at 240x320 (thin lines turn grey when scaled down)
WORDS = {
    "straighten": "straightens up from a bow",
    "arms_up": "raises both arms",
    "raise_hand": "raises a hand to the face",
    "arms_open": "opens the arms",
    "arms_down": "lowers the arms",
}


def to_canvas(img):
    c = np.full((TH, TW), 255, np.uint8)
    c[:, X0 : X0 + BW] = cv2.resize(img, (BW, BH), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(c, cv2.COLOR_GRAY2BGR)


def from_canvas(img):
    g = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return g[:, X0 : X0 + BW].copy()


def small(img):
    """Every method is scored at ToonCrafter's resolution (240x320 box), so the trip through
    the canvas costs nothing extra for ToonCrafter."""
    return cv2.resize(img, (BW, BH), interpolation=cv2.INTER_AREA)


def png(img):
    return cv2.imencode(".png", img)[1].tobytes()


def pack():
    OUT.mkdir(parents=True, exist_ok=True)
    meta = []
    with zipfile.ZipFile(OUT / "inputs.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(SRC.glob("window_*.npz")):
            d = np.load(f)
            name = f.stem
            plan = json.loads(str(d["plan"]))
            what = " and then ".join(WORDS.get(a, a.replace("_", " ")) for a, _ in plan)
            prompt = f"a black and white line drawing of a person who {what}"
            z.writestr(f"{name}/start.png", png(to_canvas(d["lines"][0])))
            z.writestr(f"{name}/end.png", png(to_canvas(d["lines"][-1])))
            for key, folder in (("warp_gen", "guide_stage1"), ("warp_lin", "guide_linear")):
                for t in range(T):
                    z.writestr(f"{name}/{folder}/{t:02d}.png", png(to_canvas(d[key][t])))
            z.writestr(f"{name}/prompt.txt", prompt + "\n")
            meta.append({"window": name, "prompt": prompt})
        z.writestr(
            "meta.json",
            json.dumps({"canvas": [TW, TH], "box": [X0, 0, BW, BH], "windows": meta}, indent=1),
        )
    print(OUT / "inputs.zip", (OUT / "inputs.zip").stat().st_size // 1024, "KB")
    for m in meta:
        print(" ", m)


def chamfer(a, b):
    ea, eb = a < INK, b < INK
    if ea.sum() < 10 or eb.sum() < 10:
        return np.nan
    da = cv2.distanceTransform((~eb).astype(np.uint8), cv2.DIST_L2, 3)
    db = cv2.distanceTransform((~ea).astype(np.uint8), cv2.DIST_L2, 3)
    return float((da[ea].mean() + db[eb].mean()) / 2)


def score():
    z = zipfile.ZipFile(OUT / "results.zip")
    names = sorted({Path(n).parts[0] for n in z.namelist() if n.startswith("window_")})
    report, cols = [], []
    for name in names:
        d = np.load(SRC / f"{name}.npz")
        rec = np.stack([small(f) for f in d["lines"]])
        methods = {
            k: np.stack([small(f) for f in d[key]])
            for k, key in (("cross-dissolve", "dissolve"), ("warp (stage 1)", "warp_gen"))
        }
        for cond in sorted(
            {
                Path(n).parts[1]
                for n in z.namelist()
                if n.startswith(name + "/") and n.endswith(".png")
            }
        ):
            frames = [
                cv2.imdecode(
                    np.frombuffer(z.read(f"{name}/{cond}/{t:02d}.png"), np.uint8), cv2.IMREAD_COLOR
                )
                for t in range(T)
            ]
            methods["ToonCrafter " + cond] = np.stack([from_canvas(f) for f in frames])
        row = {"window": name, "label": str(d["label"])}
        for k, v in methods.items():
            row[k] = round(float(np.nanmean([chamfer(v[t], rec[t]) for t in range(1, T - 1)])), 3)
        report.append(row)
        print(row)
        cols.append((str(d["label"]), rec, methods))
    (OUT / "scores.json").write_text(json.dumps(report, indent=1) + "\n")
    video(cols)


def video(cols):
    rows = ["recorded"] + list(cols[0][2].keys())
    cw, ch = BW, BH
    frames = []
    for t in range(T):
        grid = []
        for r in rows:
            cells = []
            for label, rec, m in cols:
                img = rec[t] if r == "recorded" else m[r][t]
                c = cv2.cvtColor(
                    cv2.resize(img, (cw, ch), interpolation=cv2.INTER_AREA), cv2.COLOR_GRAY2BGR
                )
                cv2.putText(
                    c,
                    label if r == "recorded" else r,
                    (6, 18),
                    0,
                    0.42,
                    (30, 30, 30),
                    1,
                    cv2.LINE_AA,
                )
                cv2.rectangle(c, (0, 0), (cw - 1, ch - 1), (200, 200, 200), 1)
                cells.append(c)
            grid.append(np.hstack(cells))
        g = np.vstack(grid)
        bar = np.full((30, g.shape[1], 3), 255, np.uint8)
        cv2.putText(bar, f"frame {t + 1}/16", (8, 20), 0, 0.5, (30, 30, 30), 1, cv2.LINE_AA)
        frames.append(np.vstack([bar, g]))
    h, w = frames[0].shape[:2]
    v = cv2.VideoWriter(str(OUT / "compare.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 5, (w, h))
    for _ in range(3):
        for f in frames + [frames[-1]] * 3:
            v.write(f)
    v.release()
    cv2.imwrite(str(OUT / "compare_sheet.jpg"), np.vstack([frames[5], frames[10]]))
    print("written to", OUT)


if __name__ == "__main__":
    {"pack": pack, "score": score}[sys.argv[1]]()
