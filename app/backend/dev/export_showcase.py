"""Export one local account's example animations for the read-only showcase.

    python app/backend/dev/export_showcase.py OUT [EMAIL]

Writes OUT/data.json with the API's own answers (the account, its example animations and their
pictures, credits, styles, prices, the plan vocabulary) and OUT/media with each example's video,
frame archive, 16 frames and two pictures. Only animations marked as examples go out
(``inference_params.example``, see seed_examples.py); frames and pictures become JPEG.

The output shows recorded people: keep it out of Git and serve it only behind a sign-in.
Needs the stack of run_local.sh running; it opens a short session for the account and ends it.
"""

import io
import json
import sys
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np
import psycopg

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from cue_api.security import new_session_token  # noqa: E402

API = "http://127.0.0.1:8000/api"
JPEG = [cv2.IMWRITE_JPEG_QUALITY, 88]
OPEN_SESSION = """
INSERT INTO auth_session (user_id, token_hash, user_agent, ip, expires_at)
VALUES (%s, %s, 'export_showcase', '127.0.0.1', clock_timestamp() + interval '1 hour')
"""


def env() -> dict[str, str]:
    lines = (BACKEND / ".env").read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


class Client:
    def __init__(self, token: str):
        self.cookie = f"cue_session={token}"

    def raw(self, path: str) -> bytes:
        req = urllib.request.Request(API + path, headers={"Cookie": self.cookie})
        with urllib.request.urlopen(req, timeout=60) as res:
            return res.read()

    def json(self, path: str):
        return json.loads(self.raw(path))


def jpeg(data: bytes) -> bytes:
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("not a picture")
    return cv2.imencode(".jpg", image, JPEG)[1].tobytes()


def export(api: Client, out: Path) -> dict:
    media = out / "media"
    (media / "jobs").mkdir(parents=True, exist_ok=True)
    (media / "assets").mkdir(parents=True, exist_ok=True)

    jobs, cursor = [], None
    while True:
        page = api.json("/jobs?limit=24" + (f"&cursor={cursor}" if cursor else ""))
        jobs += page["items"]
        if not (cursor := page["next_cursor"]):
            break
    jobs = [j for j in jobs if j["inference_params"].get("example") and j["status"] == "done"]
    used = {i for j in jobs for i in (j["start_asset_id"], j["end_asset_id"])}
    assets = [a for a in api.json("/assets?trashed=false") if a["id"] in used]

    for j in jobs:
        jid = j["id"]
        (media / "jobs" / f"{jid}.mp4").write_bytes(api.raw(f"/jobs/{jid}/video"))
        frames = media / "jobs" / jid
        frames.mkdir(exist_ok=True)
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as z:
            for n in range(1, j["frame_count"] + 1):
                data = jpeg(api.raw(f"/jobs/{jid}/frames/{n}"))
                (frames / f"{n:03d}.jpg").write_bytes(data)
                z.writestr(f"{n:03d}.jpg", data)
        (media / "jobs" / f"{jid}.zip").write_bytes(archive.getvalue())
    for a in assets:
        picture = jpeg(api.raw(f"/assets/{a['id']}/content"))
        (media / "assets" / f"{a['id']}.jpg").write_bytes(picture)

    stats = {s: 0 for s in ("queued", "running", "done", "failed", "cancelled")}
    stats["done"], stats["drawings"] = len(jobs), len(assets)
    data = {
        "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "user": api.json("/auth/me"),
        "jobs": jobs,
        "assets": assets,
        "stats": stats,
        "billing": api.json("/billing"),
        "styles": api.json("/styles"),
        "vocabulary": api.json("/plans/vocabulary"),
    }
    (out / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
    return data


def main(args: list[str]) -> None:
    if not 1 <= len(args) <= 2:
        sys.exit(__doc__)
    out, email = Path(args[0]), (args[1] if len(args) > 1 else "demo@example.com")
    url = f"postgresql://cue_migrator:{env()['CUE_MIGRATOR_PASSWORD']}@127.0.0.1:54329/cue"
    token, digest = new_session_token()
    with psycopg.connect(url, autocommit=True) as conn:
        owner = conn.execute("SELECT id FROM app_user WHERE email = %s", (email,)).fetchone()
        if owner is None:
            sys.exit(f"no account {email}")
        conn.execute(OPEN_SESSION, (owner[0], digest))
        try:
            data = export(Client(token), out)
        finally:
            conn.execute("DELETE FROM auth_session WHERE token_hash = %s", (digest,))
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    n, pictures = len(data["jobs"]), len(data["assets"])
    print(f"{n} examples, {pictures} pictures, {size / 1e6:.1f} MB in {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
