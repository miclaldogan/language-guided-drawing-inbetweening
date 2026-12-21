"""Snap hand-labelled event times to the pose signal where one exists.

Hand labels come from 0.5 s contact sheets and can be off by a second or two. For actions
with a body-relative signal the span is moved to where the signal actually changes: the
largest rise in the expected direction within +-1 s of the label (+-0.5 s for hip drop), from its 10 % to its 90 %
point. Signals do not depend on which way the person faces (the pilots face both ways):

  head pitch    angle of the ear->nose line above horizontal
  torso lean    |angle of the hip->shoulder line from vertical|
  arm elevation angle between shoulder->wrist and straight down (0 down, 90 level, 180 up)
  hip drop      hip height in the frame in torso lengths (a hand-held camera adds noise)

Walking, turning and hand gestures keep their hand-labelled times: the camera follows the
person, so travel cannot be read from the image, and a wave or a turn has no single ramp.
An event is snapped only if the rise is clear (MIN_RISE); otherwise it stays as labelled and
is marked "manual". Writes clips_refined.json and a report.
"""

import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "data/interim/labels"  # labels and results, on this computer only
sys.path.insert(0, str(ROOT / "src"))
from language_guided_drawing_inbetweening.preprocessing.landmarks import load_observations  # noqa: E402
from language_guided_drawing_inbetweening.preprocessing.signals import MIN_VISIBILITY  # noqa: E402

FPS = 15
SEARCH = {
    "head": 1.0,
    "torso": 1.0,
    "arms": 1.0,
    "hip": 0.5,
}  # hip drop is noisy with a hand-held camera
MIN_RISE = {"head": 8.0, "torso": 12.0, "arms": 35.0, "hip": 0.35}


def mid(p, *names):
    pts = [p[n] for n in names if n in p and p[n][2] >= MIN_VISIBILITY]
    if not pts:
        return None
    return np.mean([q[0] for q in pts]), np.mean([q[1] for q in pts])


def signals(obs):
    out = {k: np.full(len(obs), np.nan) for k in ("head", "torso", "arms", "hip")}
    for t, o in enumerate(obs):
        p = o.pose
        if p is None:
            continue
        sh, hp = mid(p, "left_shoulder", "right_shoulder"), mid(p, "left_hip", "right_hip")
        nose, ear = mid(p, "nose"), mid(p, "left_ear", "right_ear")
        wr = mid(p, "left_wrist", "right_wrist")
        if nose and ear:
            out["head"][t] = math.degrees(
                math.atan2(ear[1] - nose[1], abs(nose[0] - ear[0]) + 1e-6)
            )
        if sh and hp:
            L = math.hypot(sh[0] - hp[0], sh[1] - hp[1])
            if L > 1e-6:
                out["torso"][t] = abs(math.degrees(math.atan2(sh[0] - hp[0], hp[1] - sh[1])))
                out["hip"][t] = hp[1] / L
                if wr:
                    v = (wr[0] - sh[0], wr[1] - sh[1])
                    n = math.hypot(*v)
                    if n > 1e-6:
                        out["arms"][t] = math.degrees(math.acos(max(-1, min(1, v[1] / n))))
    for k, s in out.items():  # fill short gaps, smooth over 5 frames
        ok = np.isfinite(s)
        if ok.sum() > 5:
            s[~ok] = np.interp(np.flatnonzero(~ok), np.flatnonzero(ok), s[ok])
            out[k] = np.convolve(np.pad(s, 2, mode="edge"), np.ones(5) / 5, "valid")
        else:
            out[k] = np.full(len(s), np.nan)
    return out


# action -> list of (signal, direction); the best-fitting candidate wins
SIGNAL = {
    "look_up": [("head", 1)],
    "look_level": [("head", -1)],
    "bow": [("torso", 1)],
    "straighten": [("torso", -1)],
    "bend_down": [("torso", 1), ("hip", 1)],
    "crouch": [("hip", 1)],
    "sit_down": [("hip", 1)],
    "stand_up": [("hip", -1), ("torso", -1)],
    "arms_up": [("arms", 1)],
    "arms_forward": [("arms", 1)],
    "raise_hand": [("arms", 1)],
    "arms_down": [("arms", -1)],
}


def best_rise(s, lo, hi, direction):
    """Largest rise s[j]-s[i] (i<j) in the direction, within [lo, hi)."""
    x = direction * s[lo:hi]
    best, bi, bj, imin = 0.0, 0, 0, 0
    for j in range(1, len(x)):
        if x[j - 1] < x[imin]:
            imin = j - 1
        if x[j] - x[imin] > best:
            best, bi, bj = x[j] - x[imin], imin, j
    return best, lo + bi, lo + bj


def snap(event, sig, n):
    cands = []
    for name, d in SIGNAL[event["action"]]:
        s = sig[name]
        if not np.isfinite(s).all():
            continue
        lo = max(0, int((event["start_s"] - SEARCH[name]) * FPS))
        hi = min(n, int((event["end_s"] + SEARCH[name]) * FPS) + 1)
        if hi - lo < 4:
            continue
        rise, i, j = best_rise(s, lo, hi, d)
        cands.append((rise / MIN_RISE[name], rise, name, d, i, j))
    if not cands:
        return None
    score, rise, name, d, i, j = max(cands)
    if score < 1.0:
        return {"status": "manual", "why": f"no clear {name} change ({rise:.2f})"}
    x = d * sig[name][i : j + 1]
    a, b = x[0], x[-1]
    t10 = i + int(np.argmax(x >= a + 0.1 * (b - a)))
    t90 = i + int(np.argmax(x >= a + 0.9 * (b - a)))
    return {
        "status": "snapped",
        "signal": name,
        "rise": round(float(rise), 2),
        "start_s": round(t10 / FPS, 2),
        "end_s": round(max(t90, t10 + 1) / FPS, 2),
    }


if __name__ == "__main__":
    clips = json.loads((HERE / "clips.json").read_text())
    moved, kept, nosig = [], 0, 0
    for c in clips:
        obs = load_observations(
            ROOT / f"data/interim/landmarks_pilot/2026-12-03-{c['pilot']}/{c['clip']}.jsonl"
        )
        sig = signals(obs)
        for e in c["events"]:
            e["manual_start_s"], e["manual_end_s"] = e["start_s"], e["end_s"]
            if e["start_s"] <= 0.05:
                e["timing"] = "manual (state already present at the first frame)"
                kept += 1
                continue
            if e["action"] not in SIGNAL:
                e["timing"] = "manual (no body-relative signal)"
                nosig += 1
                continue
            r = snap(e, sig, len(obs))
            if r is None or r["status"] == "manual":
                e["timing"] = "manual" + (f" ({r['why']})" if r else "")
                kept += 1
                continue
            if (
                r["signal"] == "head"
                and min(r["end_s"], e["end_s"]) - max(r["start_s"], e["start_s"]) < 0.2
            ):
                # turning the head also changes the ear-nose line: only trust an overlapping change
                e["timing"] = "manual (head change outside the labelled span)"
                kept += 1
                continue
            e["start_s"], e["end_s"] = r["start_s"], r["end_s"]
            e["timing"] = f"snapped to {r['signal']} (rise {r['rise']})"
            moved.append(
                (
                    c["pilot"],
                    c["clip"],
                    e["action"],
                    e["manual_start_s"],
                    e["manual_end_s"],
                    e["start_s"],
                    e["end_s"],
                )
            )
        c["events"].sort(key=lambda e: (e["start_s"], e["end_s"]))
        c["label_version"] = "v2-draft, signal-refined"
    (HERE / "clips_refined.json").write_text(json.dumps(clips, indent=1, ensure_ascii=False) + "\n")
    shift = [abs((s + e) / 2 - (ms + me) / 2) for *_, ms, me, s, e in moved]
    print(
        f"{len(moved)} events snapped, {kept} kept manual (signal unclear), {nosig} have no signal"
    )
    print(
        f"midpoint shift: median {np.median(shift):.2f} s, mean {np.mean(shift):.2f} s, >1 s: {sum(x > 1 for x in shift)}"
    )
    for m in sorted(moved, key=lambda m: -abs((m[5] + m[6]) / 2 - (m[3] + m[4]) / 2))[:12]:
        print(f"  {m[0]} {m[1]} {m[2]:12s} {m[3]:.1f}-{m[4]:.1f} -> {m[5]:.1f}-{m[6]:.1f}")
