"""Stage one on the pilot recordings with the hand labels (vocabulary v2, refined times).

The model is the repository's PoseInbetweener, unchanged. Its plan input is one progress
curve per body region (travel, level, torso, head, arms): 0 before the region's events in the
window, 1 after them; a region with two events in the window climbs in two steps. Actions
enter only through their region and timing, exactly as in v1.

Split by person: test = the two people seen only in pilot 3 (test_people.json, and every clip
they appear in); train = the other two. Nothing is tuned on the test people;
the settings are the repository defaults. Training windows are mirrored left/right.

Measures, on the test windows:
  joint error   mean distance to the recorded joints, torso lengths, inner 14 frames
  timing error  per labelled region: |motion progress - plan progress|, averaged over frames
                (motion progress = how much of the region's movement in the window has
                happened by each frame). The recording itself scores this too: that is how
                well labels and motion agree, the best a model can be expected to reach.
  control       the plan's events moved 3 frames earlier vs 3 frames later: how far does the
                generated movement move? Following the plan exactly gives 6 frames.

python train_plan_v2.py [SEEDS]
"""

import json
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "data/interim/labels"  # labels and results, on this computer only
from build_labels import window_plans  # noqa: E402

from language_guided_drawing_inbetweening.models.pose_inbetween import PoseInbetweener  # noqa: E402

torch.set_num_threads(16)
REGIONS = ("travel", "level", "torso", "head", "arms")
T = 16
TEST_PEOPLE = tuple(json.loads((HERE / "test_people.json").read_text()))
# joints: nose, l_ear, r_ear, l_sh, r_sh, l_wr, r_wr, l_hip, r_hip
MIRROR = [0, 2, 1, 4, 3, 6, 5, 8, 7]
PART = {  # joints whose movement shows the region, and what they are measured against
    "travel": ([7, 8], None),
    "level": ([7, 8], None),
    "torso": ([3, 4], [7, 8]),
    "head": ([0, 1, 2], [3, 4]),
    "arms": ([5, 6], [3, 4]),
}


def ease(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def progress(events, shift=0.0):
    grid = np.zeros((T, len(REGIONS)), np.float32)
    t = np.linspace(0, 1, T)
    for r, name in enumerate(REGIONS):
        evs = [e for e in events if e["region"] == name]
        for e in evs:
            a, b = e["span"][0] + shift, e["span"][1] + shift
            b = max(b, a + 1 / (T - 1))
            grid[:, r] += ease((t - a) / (b - a)) / len(evs)
    return grid


def motion_progress(P, region):
    """Cumulative movement of the region's joints, 0 at the first frame and 1 at the last."""
    joints, ref = PART[region]
    x = P[:, joints].mean(1) - (P[:, ref].mean(1) if ref else 0)
    step = np.linalg.norm(np.diff(x, axis=0), axis=-1)
    if step.sum() < 1e-6:
        return None
    return np.concatenate([[0], np.cumsum(step)]) / step.sum()


def timing_error(P, events):
    errs = []
    g = progress(events)
    for r, name in enumerate(REGIONS):
        if not any(e["region"] == name for e in events):
            continue
        m = motion_progress(P, name)
        if m is not None:
            errs.append(np.abs(m - g[:, r]).mean())
    return np.mean(errs) if errs else None


def midpoint(curve):
    i = int(np.argmax(curve >= 0.5))
    if i == 0:
        return 0.0
    return i - 1 + (0.5 - curve[i - 1]) / max(curve[i] - curve[i - 1], 1e-9)


def fit(X, G, condition, seed, init=None, epochs=300, lr=2e-3, batch=64):
    torch.manual_seed(seed)
    g = torch.Generator().manual_seed(seed)
    model = PoseInbetweener()
    if init:
        model.load_state_dict(torch.load(init))
    X = torch.from_numpy(X.reshape(len(X), T, -1))
    G = torch.from_numpy(G)
    if condition == "endpoints":
        G = torch.zeros_like(G)
    steps = epochs * ((len(X) + batch - 1) // batch)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    sch = torch.optim.lr_scheduler.OneCycleLR(opt, lr, total_steps=steps)
    model.train()
    for _ in range(epochs):
        for idx in torch.randperm(len(X), generator=g).split(batch):
            y, p = X[idx], G[idx]
            if condition == "shuffled":
                p = p[torch.randperm(len(idx), generator=g)]
            out = model(y[:, 0], y[:, -1], p)
            v = (out[:, 1:] - out[:, :-1]) - (y[:, 1:] - y[:, :-1])
            loss = ((out - y) ** 2).mean() + (v**2).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            sch.step()
    return model.eval()


@torch.no_grad()
def generate(model, X, G):
    Y = torch.from_numpy(X.reshape(len(X), T, -1))
    if model is None:
        t = torch.linspace(0, 1, T).view(1, -1, 1)
        out = Y[:, :1] + t * (Y[:, -1:] - Y[:, :1])
    else:
        out = model(Y[:, 0], Y[:, -1], torch.from_numpy(G))
    return out.numpy().reshape(X.shape)


def score(P, X, wins):
    joint = float(np.linalg.norm(P - X, axis=-1)[:, 1:-1].mean())
    tim = [timing_error(p, w["events"]) for p, w in zip(P, wins) if w["events"]]
    tim = [x for x in tim if x is not None]
    return round(joint, 4), round(float(np.mean(tim)), 4)


def control(model, X, wins, k=3):
    """Shift each fully visible event's region by -k / +k frames; how far does the motion move?"""
    moved = []
    for x, w in zip(X, wins):
        for e in w["events"]:
            a, b = e["span"]
            if not e["complete"] or a < (k + 1) / (T - 1) or b > 1 - (k + 1) / (T - 1):
                continue
            same = [f for f in w["events"] if f["region"] == e["region"]]
            if len(same) != 1:
                continue
            mids = []
            for s in (-k, k):
                G = progress(w["events"], shift=s / (T - 1))[None]
                p = generate(model, x[None], G)[0] if model else generate(None, x[None], G)[0]
                m = motion_progress(p, e["region"])
                mids.append(None if m is None else midpoint(m))
            if None not in mids:
                moved.append(mids[1] - mids[0])
    return round(float(np.mean(moved)), 2), len(moved)


def main(seeds=3):
    R = np.load(ROOT / "data/interim/external/real_windows.npz")
    clips = json.loads((HERE / "clips_refined.json").read_text())
    wins = window_plans(clips, ROOT / "data/interim/external/real_windows.npz")
    X = R["poses"].astype(np.float32)
    G = np.stack([progress(w["events"]) for w in wins])
    test = np.array([any(p in w["person"] for p in TEST_PEOPLE) for w in wins])
    Xtr, Gtr = X[~test], G[~test]
    Xtr = np.concatenate([Xtr, Xtr[:, :, MIRROR] * np.array([-1, 1], np.float32)])
    Gtr = np.concatenate([Gtr, Gtr])
    Xte, Gte = X[test], G[test]
    wte = [w for w, t in zip(wins, test) if t]
    print(
        f"train {int((~test).sum())} windows (x2 mirrored), test {int(test.sum())} windows "
        f"({sum(bool(w['events']) for w in wte)} with labelled events)"
    )

    report = {
        "train_windows": int((~test).sum()),
        "test_windows": int(test.sum()),
        "seeds": seeds,
        "results": {},
    }
    report["results"]["recording itself"] = {"timing": score(Xte, Xte, wte)[1]}
    j, tm = score(generate(None, Xte, Gte), Xte, wte)
    report["results"]["linear"] = {"joint": j, "timing": tm, "control": control(None, Xte, wte)}
    init = ROOT / "data/interim/external/style100_transfer_9pt_pretrained.pt"
    runs = [("endpoints", None), ("shuffled", None), ("plan", None)] + (
        [("plan", init)] if init.exists() else []
    )
    for cond, ini in runs:
        name = cond + (" (100STYLE init)" if ini else "")
        J, Tm, C, Cnp = [], [], [], []
        for seed in range(seeds):
            m = fit(Xtr, Gtr, cond, seed, init=ini)
            j, tm = score(generate(m, Xte, Gte), Xte, wte)
            J.append(j)
            Tm.append(tm)
            C.append(control(m, Xte, wte)[0])
            if cond == "plan" and not ini:
                Cnp.append(score(generate(m, Xte, np.zeros_like(Gte)), Xte, wte))
        report["results"][name] = {
            "joint": [round(np.mean(J), 4), round(np.std(J), 4)],
            "timing": [round(np.mean(Tm), 4), round(np.std(Tm), 4)],
            "control_frames": [round(np.mean(C), 2), round(np.std(C), 2)],
        }
        if Cnp:
            report["results"]["plan, given no plan"] = {
                "joint": round(np.mean([c[0] for c in Cnp]), 4),
                "timing": round(np.mean([c[1] for c in Cnp]), 4),
            }
        print(name, report["results"][name], flush=True)
    (HERE / "train_plan_v2.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report["results"], indent=1))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 3)
