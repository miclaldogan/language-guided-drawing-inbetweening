"""Put Wan 2.1 results made on a cloud GPU into a local account as finished examples.

    python app/backend/dev/seed_examples.py data/processed/b1 [EMAIL]
    python app/backend/dev/seed_examples.py --clip data/processed/ten/v1 [EMAIL]

The first form reads the B1 experiment output: windows.json, inputs.zip (first and last frame
of each window) and results.zip (the 33 generated frames of each window, with and without the
sentence). The second reads one longer clip: NN.png frames and log.json in the folder, first.jpg,
last.jpg and clip.json (name, sentence, made_at) next to it. Both are outside Git: they show
recorded people.

Each example becomes a finished animation of the account (demo@example.com by default) with its
two pictures, its sentence and plan, a video of every generated frame and 16 of them for the frame
player. ``inference_params.example`` marks them so the studio can say where they were made. No
credits are spent. Running it again changes nothing.

Needs the local database of run_local.sh (it reads app/backend/.env).
"""

import hashlib
import io
import json
import subprocess
import sys
import tempfile
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import numpy as np
import psycopg
from psycopg.types.json import Jsonb

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from cue_api.media import LocalMediaStore, new_storage_key  # noqa: E402
from language_guided_drawing_inbetweening.plan import SCHEMA_VERSION, interpret  # noqa: E402

MODEL = ("wan2.1-flf2v-14b", "720p")
REPO = "Wan-AI/Wan2.1-FLF2V-14B-720P-diffusers"
MADE_ON = "Google Colab, NVIDIA L4 (24 GB)"
SIZE = (768, 480)  # the 832x480 output cut to the studio's 8:5
# B1, shown first to last. "text" used the sentence, "plain" only a generic style prompt.
PICKS = [
    ("w01", "text"),
    ("w02", "text"),
    ("w13", "text"),
    ("w03", "text"),
    ("w04", "text"),
    ("w14", "text"),
    ("w11", "text"),
    ("w01", "plain"),
    ("w02", "plain"),
]
B1_FPS = 11  # the windows are 3 s of recording, 33 frames
B1_STEPS = 20
B1_SECONDS = 512  # measured on the L4 for a 20-step window; no per-window log was kept
B1_MADE = datetime(2026, 12, 9, 12, 40, tzinfo=timezone(timedelta(hours=3)))

ADD_MODEL = """
INSERT INTO model_version (name, version_label, weights_sha256, supports_plan, is_active)
VALUES (%s, %s, %s, false, false) ON CONFLICT (name, version_label) DO NOTHING
"""
ADD_ASSET = """
INSERT INTO media_asset (owner_id, kind, storage_key, content_type, byte_size, width, height,
                         sha256, title, created_at)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
"""
ADD_JOB = """
INSERT INTO animation_job (id, owner_id, idempotency_key, status, command_text, plan,
                           plan_schema_version, plan_approved_at, seed, inference_params,
                           start_asset_id, end_asset_id, video_asset_id, frames_asset_id,
                           frame_count, model_version_id, created_at, started_at, finished_at,
                           style)
VALUES (%s, %s, %s, 'done', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'real')
"""


def env() -> dict[str, str]:
    pairs = (
        line.split("=", 1) for line in (BACKEND / ".env").read_text().splitlines() if "=" in line
    )
    return {k.strip(): v.strip() for k, v in pairs}


def page(image: np.ndarray) -> np.ndarray:
    """Centre-cut to 8:5 and resize to SIZE."""
    h, w = image.shape[:2]
    cut = min(w, round(h * 8 / 5))
    x = (w - cut) // 2
    return cv2.resize(image[:, x : x + cut], SIZE, interpolation=cv2.INTER_AREA)


def decode(data: bytes) -> np.ndarray:
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)


def png(image: np.ndarray) -> bytes:
    return cv2.imencode(".png", image)[1].tobytes()


def mp4(frames: list[np.ndarray], fps: int) -> bytes:
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "clip.mp4"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s",
             f"{SIZE[0]}x{SIZE[1]}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "17",
             "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(target)],
            input=b"".join(f.tobytes() for f in frames), check=True, timeout=300,
        )  # fmt: skip
        return target.read_bytes()


def frames_zip(frames: list[np.ndarray]) -> tuple[bytes, int]:
    picked = np.linspace(0, len(frames) - 1, 16).round().astype(int)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for n, i in enumerate(picked, start=1):
            archive.writestr(f"{n:03d}.png", png(frames[i]))
    return buffer.getvalue(), len(picked)


def job_id(name: str, cond: str) -> uuid.UUID:
    """Fixed per example, so the one with the sentence and the one without can link each other."""
    return uuid.uuid5(uuid.NAMESPACE_URL, f"cue-example/{name}/{cond}")


class Seeder:
    def __init__(self, conn: psycopg.Connection, owner: uuid.UUID) -> None:
        self.conn, self.owner = conn, owner
        self.store = LocalMediaStore(BACKEND / "media")
        # The weights never came to this computer, so the digest names the repository.
        conn.execute(ADD_MODEL, (*MODEL, hashlib.sha256(REPO.encode()).hexdigest()))
        self.model = conn.execute(
            "SELECT id FROM model_version WHERE name = %s AND version_label = %s", MODEL
        ).fetchone()[0]

    def exists(self, key: uuid.UUID) -> bool:
        return bool(
            self.conn.execute("SELECT 1 FROM animation_job WHERE id = %s", (key,)).fetchone()
        )

    def add(self, key, ends, frames, text, params, created, seconds, fps, seed) -> bool:
        """One finished example; False when the sentence has no plan (the job needs both)."""
        plan = interpret(text).plan if text else None
        if text and plan is None:
            return False
        archive, count = frames_zip(frames)
        files = [
            ("start_drawing", "image/png", png(ends[0]), f"{params['name']} first frame"),
            ("end_drawing", "image/png", png(ends[1]), f"{params['name']} last frame"),
            ("result_video", "video/mp4", mp4(frames, fps), None),
            ("frames_archive", "application/zip", archive, None),
        ]
        keys = []
        try:
            with self.conn.transaction():
                ids = []
                for kind, content_type, data, title in files:
                    storage = new_storage_key(content_type)
                    self.store.put(storage, data)
                    keys.append(storage)
                    ids.append(self.conn.execute(
                        ADD_ASSET,
                        (self.owner, kind, storage, content_type, len(data), *SIZE,
                         hashlib.sha256(data).hexdigest(), title, created),
                    ).fetchone()[0])  # fmt: skip
                plan_json = Jsonb(plan.model_dump(mode="json")) if plan else None
                self.conn.execute(
                    ADD_JOB,
                    (key, self.owner, key, text, plan_json, SCHEMA_VERSION if plan else None,
                     created if plan else None, seed, Jsonb(params), *ids, count, self.model,
                     created, created, created + timedelta(seconds=round(seconds))),
                )  # fmt: skip
        except Exception:
            for storage in keys:
                self.store.delete(storage)
            raise
        return True


def b1(seeder: Seeder, folder: Path) -> int:
    windows = {w["name"]: w for w in json.loads((folder / "windows.json").read_text())}
    inputs = zipfile.ZipFile(folder / "inputs.zip")
    results = zipfile.ZipFile(folder / "results.zip")
    names = set(results.namelist())
    made = 0
    for k, (name, cond) in enumerate(PICKS):
        key = job_id(name, cond)
        if seeder.exists(key):
            continue
        w = windows[name]
        raw = sorted(n for n in names if n.startswith(f"{name}/{cond}/") and n.endswith(".png"))
        frames = [page(decode(results.read(n))) for n in raw]
        ends = [page(decode(inputs.read(f"{name}/{tag}.jpg"))) for tag in ("first", "last")]
        text = w["sentence"] if cond == "text" else None
        params = {
            "example": True,
            "name": name,
            "title": None if text else "The same two pictures, no sentence",
            "model": REPO,
            "made_on": MADE_ON,
            "steps": B1_STEPS,
            "frames": len(frames),
            "fps": B1_FPS,
            "size": "832×480",
            "prompt": w["prompt"] if text else w["plain_prompt"],
            "pair": next((str(job_id(n, c)) for n, c in PICKS if n == name and c != cond), None),
        }
        created = B1_MADE - timedelta(minutes=10 * k)
        if seeder.add(key, ends, frames, text, params, created, B1_SECONDS, B1_FPS, 0):
            made += 1
            print(f"{name} {cond}: {text or params['title']}")
        else:
            print(f"{name}: the sentence has no plan, skipped", file=sys.stderr)
    return made


def clip(seeder: Seeder, folder: Path) -> int:
    meta = json.loads((folder.parent / "clip.json").read_text())
    log = json.loads((folder / "log.json").read_text())
    key = job_id(meta["name"], folder.name)
    if seeder.exists(key):
        return 0
    frames = [page(cv2.imread(str(p))) for p in sorted(folder.glob("*.png"))]
    ends = [page(cv2.imread(str(folder.parent / f"{tag}.jpg"))) for tag in ("first", "last")]
    gpu = log["gpu"].replace("NVIDIA ", "")
    params = {
        "example": True,
        "name": meta["name"],
        "title": None,
        "model": REPO,
        "made_on": f"Google Colab, NVIDIA {gpu}",
        "steps": log["steps"],
        "frames": len(frames),
        "fps": log["fps"],
        "size": log["size"].replace("x", "×"),
        "prompt": log["prompt"],
        "pair": None,
    }
    made_at = datetime.fromisoformat(meta["made_at"])
    if not seeder.add(key, ends, frames, meta["sentence"], params, made_at, log["seconds"],
                      log["fps"], log["seed"]):  # fmt: skip
        print(f"{meta['name']}: the sentence has no plan, skipped", file=sys.stderr)
        return 0
    print(f"{meta['name']} {folder.name}: {meta['sentence']}")
    return 1


def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--clip"]
    folder, email = Path(args[0]), (args[1] if len(args) > 1 else "demo@example.com")
    url = f"postgresql://cue_migrator:{env()['CUE_MIGRATOR_PASSWORD']}@127.0.0.1:54329/cue"
    with psycopg.connect(url, autocommit=True) as conn:
        owner = conn.execute("SELECT id FROM app_user WHERE email = %s", (email,)).fetchone()
        if owner is None:
            print(f"No account {email}; run seed_demo.py first.", file=sys.stderr)
            return 1
        seeder = Seeder(conn, owner[0])
        made = clip(seeder, folder) if "--clip" in sys.argv else b1(seeder, folder)
        print(f"{made} examples added for {email}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
