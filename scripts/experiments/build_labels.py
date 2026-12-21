"""Turn the hand-written clip notes into clip labels and per-window plans.

notes_pilot{2,3}.txt  one line per clip: clip | person | camera | people | summary | events
build_labels.py       -> clips.json (one record per clip) and windows.json (one per pose window)

Draft vocabulary v2 (daily actions seen in the pilots). Holds ("hold", "stand", "sit_still")
are not events: they are the time between events. Synonyms are merged; every action belongs
to one body region, like the v1 vocabulary.
"""

import json
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "data/interim/labels"  # labels and results, on this computer only

REGION = {
    # where the person is / which way they face
    "walk": "travel",
    "run": "travel",
    "step_up": "travel",
    "step_back": "travel",
    # how high the hips are
    "sit_down": "level",
    "stand_up": "level",
    "bend_down": "level",
    "crouch": "level",
    # torso
    "bow": "torso",
    "straighten": "torso",
    "turn_away": "torso",
    "turn_to_camera": "torso",
    # head
    "look_up": "head",
    "look_level": "head",
    # arms and hands
    "arms_up": "arms",
    "arms_down": "arms",
    "arms_forward": "arms",
    "arms_open": "arms",
    "raise_hand": "arms",
    "wave": "arms",
    "point": "arms",
    "reach": "arms",
    "gesture_talk": "arms",
    "handshake": "arms",
    "hug": "arms",
    "drink": "arms",
    "hands_together": "arms",
}
SYNONYM = {
    "arm_up": "arms_up",
    "arm_down": "arms_down",
    "lean_forward": "bow",
    "bow_return": "straighten",
    "hands_to_face": "raise_hand",
    "hand_to_head": "raise_hand",
    "hands_to_chest": "raise_hand",
    "reach_forward": "reach",
    "pick_up": "reach",
    "put_down": "reach",
    "pull_chair": "reach",
    "push_chair": "reach",
    "lift_to_look": "raise_hand",
    "drink_raise": "drink",
    "drink_lower": "drink",
}
HOLDS = {"hold", "stand", "sit_still", "settle", "hold_look", "bow_hold", "drink_hold"}


def parse(path, pilot):
    clips = []
    for line in path.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        clip, person, camera, people, summary, events = [p.strip() for p in line.split("|")]
        evs, notes = [], []
        for item in events.split(";"):
            item = item.strip()
            m = re.match(r"(\w+) ([\d.]+)-([\d.]+)(?: \((.*)\))?$", item)
            if not m:
                raise ValueError(f"{pilot}/{clip}: cannot read event {item!r}")
            name, a, b, note = m.group(1), float(m.group(2)), float(m.group(3)), m.group(4)
            if note:
                notes.append(f"{name}: {note}")
            if name in HOLDS:
                continue
            name = SYNONYM.get(name, name)
            if name not in REGION:
                raise ValueError(f"{pilot}/{clip}: unknown action {name}")
            evs.append({"action": name, "region": REGION[name], "start_s": a, "end_s": b})
        evs.sort(key=lambda e: (e["start_s"], e["end_s"]))
        clips.append(
            {
                "pilot": pilot,
                "clip": clip,
                "person": person,
                "camera": camera,
                "people": int(people),
                "summary": summary,
                "events": evs,
                "notes": notes,
                "labelled_by": "manual, from 0.5 s contact sheets",
                "label_version": "v2-draft",
            }
        )
    return clips


def window_plans(clips, real_npz, fps=15):
    """Events of each pose window, as fractions of the window (span clipped to it)."""
    R = np.load(real_npz)
    by = {(c["pilot"], c["clip"]): c for c in clips}
    out = []
    for pilot, clip, start in zip(R["pilot"], R["clip"], R["start"]):
        c = by[(str(pilot)[-6:], str(clip))]
        t0, t1 = int(start) / fps, (int(start) + 45) / fps
        evs = []
        for e in c["events"]:
            a, b = max(e["start_s"], t0), min(e["end_s"], t1)
            if b - a < 0.2:  # the event barely touches this window
                continue
            full = e["start_s"] >= t0 - 0.05 and e["end_s"] <= t1 + 0.05
            evs.append(
                {
                    **e,
                    "span": [round((a - t0) / (t1 - t0), 3), round((b - t0) / (t1 - t0), 3)],
                    "complete": full,
                }
            )
        regions = [e["region"] for e in evs]
        out.append(
            {
                "pilot": c["pilot"],
                "clip": c["clip"],
                "person": c["person"],
                "start_s": round(t0, 2),
                "events": evs,
                "one_event_per_region": len(regions) == len(set(regions)),
            }
        )
    return out


if __name__ == "__main__":
    clips = parse(HERE / "notes_pilot2.txt", "pilot2") + parse(HERE / "notes_pilot3.txt", "pilot3")
    (HERE / "clips.json").write_text(json.dumps(clips, indent=1, ensure_ascii=False) + "\n")
    wins = window_plans(clips, ROOT / "data/interim/external/real_windows.npz")
    (HERE / "windows.json").write_text(json.dumps(wins, indent=1) + "\n")
    from collections import Counter

    print(len(clips), "clips,", sum(len(c["events"]) for c in clips), "events")
    print("actions:", dict(Counter(e["action"] for c in clips for e in c["events"]).most_common()))
    n = len(wins)
    print(
        n,
        "windows;",
        sum(not w["events"] for w in wins),
        "with no event,",
        sum(w["one_event_per_region"] and w["events"] != [] for w in wins),
        "fit the v1 rule (one event per region),",
        sum(all(e["complete"] for e in w["events"]) and w["events"] != [] for w in wins),
        "with only complete events",
    )
