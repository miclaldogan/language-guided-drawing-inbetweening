"""B1: pretrained first-last-frame video models on held-out pilot windows, no training.

b1_pack.py pack     choose test windows, write first/last frames, prompts and recorded poses
                    -> data/processed/b1/inputs.zip (+ windows.json)
b1_pack.py score    read data/processed/b1/results.zip (frames from Colab), run MediaPipe,
                    compare with the recording -> data/processed/b1/scores.json

The prompt is written from the hand-labelled plan by a fixed template (the NLG step of the
plan), so "text" vs "no text" isolates what the plan adds. Test people only,
never used to train anything.
"""

import json
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "data/interim/labels"  # labels and results, on this computer only
OUT = ROOT / "data/processed/b1"
RAW = {"pilot2": ROOT / "data/raw/2026-12-03-pilot2", "pilot3": ROOT / "data/raw/2026-12-03-pilot3"}
SIZE = (832, 480)  # Wan 480p, 16:9 like the recordings
FPS = 15
N = 20
TEST = tuple(json.loads((HERE / "test_people.json").read_text()))

PHRASE = {
    "walk": "walks forward",
    "run": "runs forward",
    "step_up": "steps up onto the step",
    "step_back": "steps back",
    "sit_down": "sits down",
    "stand_up": "stands up",
    "bend_down": "bends down",
    "crouch": "crouches",
    "bow": "bows",
    "straighten": "straightens up",
    "turn_away": "turns away from the camera",
    "turn_to_camera": "turns to face the camera",
    "look_up": "looks up",
    "look_level": "looks straight ahead again",
    "arms_up": "raises both arms",
    "arms_down": "lowers the arms",
    "arms_forward": "stretches both arms forward",
    "arms_open": "opens the arms wide",
    "raise_hand": "raises one hand",
    "wave": "waves",
    "point": "points ahead",
    "reach": "reaches out with one hand",
    "gesture_talk": "talks with hand gestures",
    "handshake": "shakes hands",
    "hug": "hugs",
    "drink": "drinks from a bottle",
    "hands_together": "brings the hands together",
}
STYLE = "Realistic video, static camera, one person, natural smooth motion."


def sentence(events):
    """The plan, read back as one English sentence (template NLG)."""
    evs = sorted(events, key=lambda e: e["span"][0])
    parts = [PHRASE.get(e["action"], e["action"].replace("_", " ")) for e in evs]
    if not parts:
        return ""
    body = parts[0] if len(parts) == 1 else ", then ".join(parts)
    return f"A person {body}."


def frame(pilot, clip, t):
    cap = cv2.VideoCapture(str(RAW[pilot] / f"{clip}.mp4"))
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, img = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError(f"no frame {pilot}/{clip}@{t}")
    h, w = img.shape[:2]
    s = max(SIZE[0] / w, SIZE[1] / h)
    img = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    y, x = (img.shape[0] - SIZE[1]) // 2, (img.shape[1] - SIZE[0]) // 2
    return img[y : y + SIZE[1], x : x + SIZE[0]]


def pack():
    R = np.load(ROOT / "data/interim/external/real_windows.npz")
    wins = json.loads((HERE / "windows.json").read_text())
    cand = []
    for i, w in enumerate(wins):
        if w["person"] not in TEST or not w["events"]:
            continue
        complete = [e for e in w["events"] if e["complete"]]
        if not complete:
            continue
        motion = float(np.abs(np.diff(R["poses"][i], axis=0)).sum())
        ends = float(np.linalg.norm(R["poses"][i][0] - R["poses"][i][-1]))
        # Prefer several complete events and windows whose ends are alike (the plan matters most).
        cand.append((len(complete), motion / (1 + 3 * ends), i))
    cand.sort(reverse=True)
    from collections import Counter

    chosen, per_clip, per_person = [], Counter(), Counter()
    for _, _, i in cand:  # half per person, at most two windows per clip
        w = wins[i]
        if per_person[w["person"]] >= N // len(TEST) or per_clip[(w["pilot"], w["clip"])] >= 2:
            continue
        chosen.append(i)
        per_clip[(w["pilot"], w["clip"])] += 1
        per_person[w["person"]] += 1
    print(dict(per_person))
    OUT.mkdir(parents=True, exist_ok=True)
    meta = []
    with zipfile.ZipFile(OUT / "inputs.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for k, i in enumerate(chosen):
            w, start = wins[i], int(R["start"][i])
            name = f"w{k:02d}"
            for tag, t in (("first", start / FPS), ("last", (start + 45) / FPS)):
                z.writestr(
                    f"{name}/{tag}.jpg",
                    cv2.imencode(
                        ".jpg", frame(w["pilot"], w["clip"], t), [cv2.IMWRITE_JPEG_QUALITY, 95]
                    )[1].tobytes(),
                )
            text = sentence(w["events"])
            meta.append(
                {
                    "name": name,
                    "index": i,
                    "person": w["person"],
                    "pilot": w["pilot"],
                    "clip": w["clip"],
                    "start_s": w["start_s"],
                    "events": w["events"],
                    "prompt": f"{text} {STYLE}",
                    "plain_prompt": STYLE,
                    "sentence": text,
                }
            )
        z.writestr("windows.json", json.dumps(meta, indent=1))
    (OUT / "windows.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(len(meta), "windows ->", OUT / "inputs.zip")
    for m in meta:
        print(m["name"], m["person"], m["clip"], m["start_s"], "|", m["sentence"])


def score():
    from train_plan_v2 import timing_error

    from language_guided_drawing_inbetweening.data.pose import normalize, to_array
    from language_guided_drawing_inbetweening.preprocessing.landmarks import LandmarkExtractor

    R = np.load(ROOT / "data/interim/external/real_windows.npz")
    meta = json.loads((OUT / "windows.json").read_text())
    ex = LandmarkExtractor(ROOT / "model_cache/mediapipe/pose_landmarker_full.task")
    z = zipfile.ZipFile(OUT / "results.zip")
    names = z.namelist()
    rows = []
    done = {n.split("/")[0] for n in names}
    for m in [m for m in meta if m["name"] in done]:
        rec = R["poses"][m["index"]]
        row = {"name": m["name"], "person": m["person"], "sentence": m["sentence"]}
        # Baseline: straight line between the recorded end poses.
        lin = np.stack([rec[0] + (rec[-1] - rec[0]) * t for t in np.linspace(0, 1, 16)])
        row["straight_line"] = _err(lin, rec, m["events"], timing_error)
        for cond in sorted(
            {n.split("/")[1] for n in names if n.startswith(m["name"] + "/") and n.count("/") == 2}
        ):
            frames = sorted(
                n for n in names if n.startswith(f"{m['name']}/{cond}/") and n.endswith(".png")
            )
            pick = [frames[round(j)] for j in np.linspace(0, len(frames) - 1, 16)]
            imgs = [
                cv2.imdecode(np.frombuffer(z.read(f), np.uint8), cv2.IMREAD_COLOR) for f in pick
            ]
            pose = ex._open()
            try:
                obs = [ex.observe(im, 1000 + 200 * j, pose) for j, im in enumerate(imgs)]
            finally:
                pose.close()
            arr = to_array(obs)
            if arr is None:
                row[cond] = {"failed": "pose not found in every frame"}
                continue
            try:
                gen = normalize(arr)
            except ValueError as exc:
                row[cond] = {"failed": str(exc)}
                continue
            row[cond] = _err(gen, rec, m["events"], timing_error)
        rows.append(row)
        print(json.dumps(row))
    (OUT / "scores.json").write_text(json.dumps(rows, indent=1) + "\n")


def _err(P, rec, events, timing_error):
    joint = float(np.linalg.norm(P[1:-1] - rec[1:-1], axis=-1).mean())
    return {
        "joint_error": round(joint, 4),
        "timing_error": round(float(timing_error(P, events)), 4),
    }


if __name__ == "__main__":
    {"pack": pack, "score": score}[sys.argv[1]]()
