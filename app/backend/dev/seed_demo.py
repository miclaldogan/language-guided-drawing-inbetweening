"""Fill a running local Cue with a demo account: python app/backend/dev/seed_demo.py DRAWINGS_DIR

Uses the API like a browser would. The drawings come from a folder outside Git; the in-betweens
are made by the worker. The account is printed at the end. Running it again changes nothing.
"""

import os
import sys
import time
import uuid
from pathlib import Path

import httpx

EMAIL, PASSWORD = "demo@example.com", os.environ.get("CUE_DEMO_PASSWORD", "cue demo 2026")
PAIRS = [
    (0, 8, None),
    (41, 44, "Bow."),
    (16, 19, "Reach forward."),
]

folder = Path(sys.argv[1])
api = httpx.Client(base_url="http://127.0.0.1:8000/api", timeout=30)
login = {"email": EMAIL, "password": PASSWORD}
if (
    api.post(
        "/auth/register", json=login | {"display_name": "Demo", "accept_terms": True}
    ).status_code
    == 409
):
    api.post("/auth/login", json=login).raise_for_status()


def upload(n, kind, title):
    files = {"file": ("drawing.png", (folder / f"{n:04d}.png").read_bytes(), "image/png")}
    r = api.post("/assets", data={"kind": kind, "title": title}, files=files)
    return r.raise_for_status().json()["id"]


if not api.get("/assets").json():
    for n, title in ((60, "Standing"), (38, "Arms out"), (28, "Deep bow")):
        upload(n, "start_drawing", title)
    for first, last, text in PAIRS:
        name = (text or "No instruction").rstrip(".")
        body = {
            "start_asset_id": upload(first, "start_drawing", f"{name}, start"),
            "end_asset_id": upload(last, "end_drawing", f"{name}, end"),
            "command_text": text,
            "plan": None,
        }
        if text:
            r = api.post("/plans/preview", json={"command_text": text})
            body["plan"] = r.raise_for_status().json()["plan"]
        r = api.post("/jobs", json=body, headers={"Idempotency-Key": str(uuid.uuid4())})
        job = r.raise_for_status().json()["job_id"]
        while api.get(f"/jobs/{job}").json()["status"] in ("queued", "running"):
            time.sleep(0.3)
print({k: v for k, v in api.get("/jobs/stats").json().items() if v}, EMAIL, PASSWORD, sep="\n")
