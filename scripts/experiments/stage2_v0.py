"""Stage two, first try: poses -> drawing frames, for the five pilot people.

Not a learned model. It shows what the two-stage idea gives with the simplest possible
second stage, so the pieces can be looked at together:

  keyframes   first and last frame of a 3 s window, person cut out (MediaPipe segmentation)
              and turned into line art (Informative Drawings, "anime style" weights)
  poses       stage one (plan_v2_seed0.pt) fills the 14 poses between the two keyframes
  warp        each keyframe drawing is bent to every generated pose with moving least
              squares (rigid) on the joints; elbows come from two-bone IK, legs follow the
              hips without turning. Start drawing warped forward, end drawing backward,
              blended with a smoothstep.

Compared, per person:  recorded (line art of the real frames) | cross-dissolve | warp.
Score: chamfer distance (px at 384x512) of each in-between to the recorded line art, inner
14 frames. The recording is hand-held, so camera motion is in both the poses and the target.

Everything is written to data/processed/stage2_v0/ (git-ignored); images stay on this computer.
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "data/interim/labels"  # labels and results, on this computer only
MC = ROOT / "model_cache"
sys.path.insert(0, str(MC / "repos/informative-drawings"))
from build_labels import window_plans  # noqa: E402
from train_plan_v2 import generate, progress  # noqa: E402

from language_guided_drawing_inbetweening.data.pose import STAGE_POINTS, normalize, to_array  # noqa: E402
from language_guided_drawing_inbetweening.models.pose_inbetween import PoseInbetweener  # noqa: E402
from language_guided_drawing_inbetweening.preprocessing.landmarks import load_observations  # noqa: E402

OUT = ROOT / "data/processed/stage2_v0"
CW, CH = 384, 512  # crop size (line art is made at this size)
T = 16
PILOT1 = "data/raw/2026-12-02-pilot"

# (label, pilot dir, clip, real_windows index or None, start frame at 15 fps, events if unlabelled)
PICKS = [
    (
        "person 1 (pilot 1)",
        PILOT1,
        10,
        None,
        85,
        [{"action": "straighten", "region": "torso", "span": [0.11, 0.49], "complete": True}],
    ),
    ("person 2 (pilot 2)", None, None, 236, None, None),
    ("person 3 (pilot 3)", None, None, 470, None, None),
    ("person 4 (pilot 3, test)", None, None, 329, None, None),
    ("person 5 (pilot 3, test)", None, None, 384, None, None),
]


# ---------- video, segmentation, extra landmarks ----------
def read_frames(path, times):
    cap = cv2.VideoCapture(str(path))
    out, k = [], 0
    while k < len(times):
        ok, f = cap.read()
        if not ok:
            break
        if cap.get(cv2.CAP_PROP_POS_MSEC) / 1000 >= times[k] - 1e-3:
            out.append(f)
            k += 1
    cap.release()
    while len(out) < len(times):
        out.append(out[-1])
    return out


class Segmenter:
    def __init__(self):
        import mediapipe as mp
        from mediapipe.tasks import python as P
        from mediapipe.tasks.python import vision as V

        self.mp = mp
        self.pose = V.PoseLandmarker.create_from_options(
            V.PoseLandmarkerOptions(
                base_options=P.BaseOptions(
                    model_asset_path=str(MC / "mediapipe/pose_landmarker_heavy.task")
                ),
                running_mode=V.RunningMode.IMAGE,
                output_segmentation_masks=True,
            )
        )

    def __call__(self, bgr):
        r = self.pose.detect(
            self.mp.Image(
                image_format=self.mp.ImageFormat.SRGB,
                data=np.ascontiguousarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)),
            )
        )
        h, w = bgr.shape[:2]
        if not r.pose_landmarks:
            return np.zeros((h, w), np.float32), None
        m = np.squeeze(r.segmentation_masks[0].numpy_view()).astype(np.float32)
        p = np.array([[q.x * w, q.y * h, q.visibility] for q in r.pose_landmarks[0]])
        return cv2.resize(m, (w, h)), p


# ---------- line art ----------
class LineArt:
    def __init__(self):
        from model import Generator

        self.net = Generator(3, 1, 3)
        self.net.load_state_dict(
            torch.load(MC / "informative_drawings/model.pth", map_location="cpu", weights_only=True)
        )
        self.net.eval()
        torch.set_num_threads(16)

    def __call__(self, bgr):
        with torch.inference_mode():
            x = (
                torch.from_numpy(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                .permute(2, 0, 1)[None]
                .float()
                / 255
            )
            return (self.net(x)[0, 0].clamp(0, 1) * 255).byte().numpy()


# ---------- warp ----------
def mls_rigid(p, q, shape, alpha=1.0):
    """Backward map for cv2.remap: for each output pixel (where points q are) the source pixel
    (where points p are), rigid moving least squares (Schaefer et al. 2006)."""
    h, w = shape
    gy, gx = np.mgrid[0:h, 0:w].astype(np.float64)
    v = np.stack([gx, gy], -1).reshape(-1, 1, 2)
    src, dst = q[None].astype(np.float64), p[None].astype(np.float64)  # map output -> source
    wgt = 1.0 / (np.sum((src - v) ** 2, -1) ** alpha + 1e-6)  # (N, K)
    ws = wgt.sum(1, keepdims=True)
    ps = (wgt[..., None] * src).sum(1) / ws
    qs = (wgt[..., None] * dst).sum(1) / ws
    ph, qh = src - ps[:, None], dst - qs[:, None]
    d = v[:, 0] - ps
    perp = lambda a: np.stack([-a[..., 1], a[..., 0]], -1)
    # f_r(v) = sum_i w_i * qh_i @ [ph_i; -ph_i_perp] @ [d, -d_perp]
    s = (qh * ph).sum(-1)
    t = (qh * -perp(ph)).sum(-1)  # (N, K)
    dp = -perp(d)
    fr = (wgt * s).sum(1)[:, None] * d + (wgt * t).sum(1)[:, None] * dp
    n = np.linalg.norm(fr, axis=-1, keepdims=True) + 1e-9
    f = np.linalg.norm(d, axis=-1, keepdims=True) * fr / n + qs
    f = f.reshape(h, w, 2).astype(np.float32)
    return f[..., 0], f[..., 1]


def ik(s, w, a, b, side):
    """Elbow for shoulder s, wrist w, upper arm a, forearm b, bending to `side` (+1/-1)."""
    v = w - s
    d = float(np.clip(np.linalg.norm(v), abs(a - b) + 1e-3, a + b - 1e-3))
    u = v / (np.linalg.norm(v) + 1e-9)
    ang = np.arccos(np.clip((a * a + d * d - b * b) / (2 * a * d), -1, 1))
    c, sn = np.cos(side * ang), np.sin(side * ang)
    return s + a * np.array([c * u[0] - sn * u[1], sn * u[0] + c * u[1]])


IDX = {n: k for k, n in enumerate(STAGE_POINTS)}
BONES = [
    ("left_shoulder", "left_hip"),
    ("right_shoulder", "right_hip"),
    ("left_shoulder", "right_shoulder"),
    ("left_hip", "right_hip"),
]


def handles(j9, key, pose_t):
    """Control points for a keyframe (j9 = its 9 joints, key = its 33 MediaPipe landmarks) and
    the same points moved to a target pose pose_t (9 joints)."""
    src, dst = list(j9), list(pose_t)
    for side, (sh, el, wr) in (("left", (11, 13, 15)), ("right", (12, 14, 16))):
        S, W_ = j9[IDX[f"{side}_shoulder"]], j9[IDX[f"{side}_wrist"]]
        E = key[el, :2] if key is not None else (S + W_) / 2
        a, b = max(np.linalg.norm(E - S), 1.0), max(np.linalg.norm(W_ - E), 1.0)
        side_sign = np.sign(np.cross(W_ - S, E - S)) or 1.0
        Et = ik(pose_t[IDX[f"{side}_shoulder"]], pose_t[IDX[f"{side}_wrist"]], a, b, side_sign)
        src += [E, (S + E) / 2, (E + W_) / 2]
        dst += [
            Et,
            (pose_t[IDX[f"{side}_shoulder"]] + Et) / 2,
            (Et + pose_t[IDX[f"{side}_wrist"]]) / 2,
        ]
    for a, b in BONES:
        src.append((j9[IDX[a]] + j9[IDX[b]]) / 2)
        dst.append((pose_t[IDX[a]] + pose_t[IDX[b]]) / 2)
    # legs: follow the hip midpoint, do not turn with the torso
    hip_s = (j9[IDX["left_hip"]] + j9[IDX["right_hip"]]) / 2
    hip_t = (pose_t[IDX["left_hip"]] + pose_t[IDX["right_hip"]]) / 2
    torso = np.linalg.norm((j9[IDX["left_shoulder"]] + j9[IDX["right_shoulder"]]) / 2 - hip_s)
    legs = [key[k, :2] for k in (25, 26, 27, 28) if key is not None and key[k, 2] > 0.5]
    if not legs:
        legs = [hip_s + [0, torso * f] for f in (0.8, 1.6)]
    for L in legs:
        src.append(L)
        dst.append(L + hip_t - hip_s)
    return np.array(src, np.float32), np.array(dst, np.float32)


def warp(img, src, dst):
    mx, my = mls_rigid(src, dst, img.shape[:2])
    return cv2.remap(img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=255)


def chamfer(a, b):
    ea, eb = a < 128, b < 128
    if ea.sum() < 10 or eb.sum() < 10:
        return np.nan
    da = cv2.distanceTransform((~eb).astype(np.uint8), cv2.DIST_L2, 3)
    db = cv2.distanceTransform((~ea).astype(np.uint8), cv2.DIST_L2, 3)
    return float((da[ea].mean() + db[eb].mean()) / 2)


# ---------- main ----------
def window(pick, R, wins):
    label, pdir, clip, idx, start, events = pick
    if idx is not None:
        pilot, clip_name, start = str(R["pilot"][idx]), str(R["clip"][idx]), int(R["start"][idx])
        video = ROOT / "data/raw" / pilot / f"{clip_name}.mp4"
        lm = ROOT / "data/interim/landmarks_pilot" / pilot / f"{clip_name}.jsonl"
        events = wins[idx]["events"]
    else:
        import glob

        video = Path(sorted(glob.glob(str(ROOT / pdir / "*.mp4")))[clip - 1])
        lm = ROOT / "data/interim/landmarks_pilot/2026-12-02-pilot" / (video.stem + ".jsonl")
    obs = load_observations(lm)
    raw = to_array(obs[start : start + 46 : 3])
    assert raw is not None, f"{label}: window not usable"
    return label, video, start, raw, events


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    R = np.load(ROOT / "data/interim/external/real_windows.npz")
    wins = window_plans(
        json.loads((HERE / "clips_refined.json").read_text()),
        ROOT / "data/interim/external/real_windows.npz",
    )
    model = PoseInbetweener()
    model.load_state_dict(torch.load(ROOT / "data/processed/plan_v2_demo/plan_v2_seed0.pt"))
    model.eval()
    seg, art = Segmenter(), LineArt()
    columns, report = [], []
    for pick in PICKS:
        label, video, start, raw, events = window(pick, R, wins)
        frames = read_frames(video, [(start + 3 * k) / 15 for k in range(T)])
        H0 = frames[0].shape[0]
        X = normalize(raw)
        G = progress(events)
        gen = generate(model, X[None], G[None])[0]
        lin = generate(None, X[None], G[None])[0]
        # back to pixels: normalize() used the first frame's hips and torso length
        hips = (raw[0, IDX["left_hip"]] + raw[0, IDX["right_hip"]]) / 2
        torso = np.linalg.norm(
            (raw[0, IDX["left_shoulder"]] + raw[0, IDX["right_shoulder"]]) / 2 - hips
        )
        px = lambda P: (P * torso + hips) * H0
        masks, keys = zip(*[seg(f) for f in frames])
        # one crop for the whole window, 3:4, around everything the person covers
        ys, xs = np.nonzero(np.maximum.reduce([m > 0.5 for m in masks]))
        allj = np.concatenate([px(X).reshape(-1, 2), px(gen).reshape(-1, 2)])
        x0, x1 = min(xs.min(), allj[:, 0].min()), max(xs.max(), allj[:, 0].max())
        y0, y1 = min(ys.min(), allj[:, 1].min()), max(ys.max(), allj[:, 1].max())
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        hh = max((y1 - y0) * 1.1, (x1 - x0) * 1.1 * CH / CW)
        ww = hh * CW / CH
        A = np.array(
            [[CW / ww, 0, CW / 2 - cx * CW / ww], [0, CH / hh, CH / 2 - cy * CH / hh]], np.float32
        )
        tc = lambda pts: pts @ A[:, :2].T + A[:, 2]
        lines = []
        for f, m in zip(frames, masks):
            c = cv2.warpAffine(f, A, (CW, CH), borderValue=(255, 255, 255))
            mm = cv2.GaussianBlur(cv2.warpAffine(m, A, (CW, CH)), (0, 0), 1.5)[..., None]
            cut = (c * mm + 255 * (1 - mm)).astype(np.uint8)
            la = art(cut).astype(np.float32)
            near = cv2.dilate((mm[..., 0] > 0.3).astype(np.uint8), np.ones((9, 9)))
            lines.append(np.where(near > 0, la, 255).astype(np.uint8))
        k0 = keys[0].copy() if keys[0] is not None else None
        k1 = keys[-1].copy() if keys[-1] is not None else None
        for k in (k0, k1):
            if k is not None:
                k[:, :2] = tc(k[:, :2])
        J = tc(px(X).reshape(-1, 2)).reshape(T, -1, 2)
        Pg = tc(px(gen).reshape(-1, 2)).reshape(T, -1, 2)
        Pl = tc(px(lin).reshape(-1, 2)).reshape(T, -1, 2)

        def render(P):
            out = []
            for t in range(T):
                if t == 0:
                    out.append(lines[0])
                    continue
                if t == T - 1:
                    out.append(lines[-1])
                    continue
                a = warp(lines[0], *handles(J[0], k0, P[t]))
                b = warp(lines[-1], *handles(J[-1], k1, P[t]))
                s = t / (T - 1)
                s = s * s * (3 - 2 * s)
                out.append(((1 - s) * a + s * b).astype(np.uint8))
            return out

        warp_gen, warp_lin = render(Pg), render(Pl)
        s_ = np.linspace(0, 1, T)
        dissolve = [
            ((1 - s) * lines[0].astype(np.float32) + s * lines[-1]).astype(np.uint8) for s in s_
        ]
        sc = {
            name: float(np.nanmean([chamfer(v[t], lines[t]) for t in range(1, T - 1)]))
            for name, v in (
                ("cross-dissolve", dissolve),
                ("warp, straight-line poses", warp_lin),
                ("warp, stage-one poses", warp_gen),
            )
        }
        sc["pose error (torso lengths): straight line"] = float(
            np.linalg.norm(lin - X, axis=-1)[1:-1].mean()
        )
        sc["pose error (torso lengths): stage one"] = float(
            np.linalg.norm(gen - X, axis=-1)[1:-1].mean()
        )
        report.append(
            {
                "person": label,
                "video": video.name,
                "start_s": round(start / 15, 2),
                "plan": [(e["action"], e["span"]) for e in events],
                **{k: round(v, 3) for k, v in sc.items()},
            }
        )
        print(report[-1], flush=True)
        columns.append((label, lines, dissolve, warp_gen, Pg))
        np.savez_compressed(
            OUT / f"window_{len(columns) - 1}.npz",
            lines=np.stack(lines),
            dissolve=np.stack(dissolve),
            warp_gen=np.stack(warp_gen),
            warp_lin=np.stack(warp_lin),
            gen=Pg,
            lin=Pl,
            rec=J,
            label=label,
            plan=json.dumps([(e["action"], e["span"]) for e in events]),
        )
    (OUT / "scores.json").write_text(json.dumps(report, indent=1) + "\n")
    write_video(columns)


def cell(img, text=None, pose=None):
    c = cv2.cvtColor(
        cv2.resize(img, (CW // 2 + 48, CH // 2 + 64), interpolation=cv2.INTER_AREA),
        cv2.COLOR_GRAY2BGR,
    )
    if pose is not None:
        q = pose * (c.shape[1] / CW)
        for p in q:
            cv2.circle(c, tuple(np.int32(p)), 3, (40, 90, 220), -1, cv2.LINE_AA)
    if text:
        cv2.putText(c, text, (6, 18), 0, 0.45, (30, 30, 30), 1, cv2.LINE_AA)
    cv2.rectangle(c, (0, 0), (c.shape[1] - 1, c.shape[0] - 1), (200, 200, 200), 1)
    return c


def write_video(columns, up=3):
    rows = ("recorded (line art)", "cross-dissolve", "stage 1 + warp")
    frames = []
    for t in range(T):
        grid = []
        for r, name in enumerate(rows):
            grid.append(
                np.hstack(
                    [
                        cell(
                            col[1 + r][t], col[0] if r == 0 else name, col[4][t] if r == 2 else None
                        )
                        for col in columns
                    ]
                )
            )
        g = np.vstack(grid)
        bar = np.full((30, g.shape[1], 3), 255, np.uint8)
        cv2.putText(
            bar,
            f"frame {t + 1}/16   rows: recorded | cross-dissolve | stage 1 poses + skeleton warp (red dots = generated joints)",
            (8, 20),
            0,
            0.5,
            (30, 30, 30),
            1,
            cv2.LINE_AA,
        )
        frames.append(np.vstack([bar, g]))
    h, w = frames[0].shape[:2]
    v = cv2.VideoWriter(str(OUT / "stage2_v0.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 5, (w, h))
    for _ in range(3):
        for f in frames:
            v.write(f)
        for _ in range(3):
            v.write(frames[-1])
    v.release()
    cv2.imwrite(
        str(OUT / "stage2_v0_sheet.jpg"), np.vstack([frames[0], frames[5], frames[10], frames[15]])
    )
    print("written to", OUT)


if __name__ == "__main__":
    main()
