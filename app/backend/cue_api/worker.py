"""Generation worker: claims queued jobs and writes the results.

    python -m cue_api.worker register     # once, with the schema owner account
    python -m cue_api.worker run          # with the worker login

With ``CUE_GPU_URL`` set it asks the GPU service (ToonCrafter, ``cue_api.gpu``) for the
in-between frames, sending the user's sentence as the prompt; when that service is not set or
does not answer, it runs the **flow baseline**, which needs no GPU. Neither follows the motion
plan yet (``supports_plan = false``). The job records the model that actually made the frames.
Every frame is then redrawn in the job's style with one ``Stylizer``, so palette and paper
stay the same across the clip. The trained
model replaces ``generate`` without touching the queue protocol: claim with ``SKIP LOCKED``,
heartbeat, conditional completion, so a job the user cancelled is never overwritten.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import logging
import os
import socket
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import cv2
import numpy as np
import psycopg
from psycopg.rows import dict_row

from language_guided_drawing_inbetweening.evaluation import inbetween_baselines
from language_guided_drawing_inbetweening.stylization.presets import Stylizer

from . import gpu
from .config import Settings, get_settings
from .media import LocalMediaStore, MediaStore, new_storage_key

log = logging.getLogger("cue.worker")
SIZE = (512, 320)  # output width, height
FRAMES = 16
MODEL = ("flow-baseline", "0.1")  # recorded at claim time; replaced if the GPU made the frames
DEFAULT_PROMPT = "a hand-drawn character moves smoothly"

CLAIM = """
UPDATE animation_job SET status = 'running', started_at = clock_timestamp(),
       heartbeat_at = clock_timestamp(), locked_by = %s,
       model_version_id = (SELECT id FROM model_version WHERE name = %s AND version_label = %s)
WHERE  id = (SELECT id FROM animation_job WHERE status = 'queued'
             ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED)
RETURNING id, owner_id, start_asset_id, end_asset_id, style, command_text
"""
INPUT = "SELECT storage_key FROM media_asset WHERE id = %s"
INSERT_RESULT = """
INSERT INTO media_asset (owner_id, kind, storage_key, content_type, byte_size, width, height,
                         sha256)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
"""
COMPLETE = """
UPDATE animation_job SET status = 'done', finished_at = clock_timestamp(),
       video_asset_id = %s, frames_asset_id = %s, frame_count = %s,
       model_version_id = (SELECT id FROM model_version WHERE name = %s AND version_label = %s)
WHERE  id = %s AND status = 'running' AND locked_by = %s
"""
FAIL = """
UPDATE animation_job SET status = 'failed', finished_at = clock_timestamp(),
       error_code = %s, error_message = %s
WHERE  id = %s AND status = 'running' AND locked_by = %s
"""
REGISTER = """
INSERT INTO model_version (name, version_label, weights_sha256, supports_plan, is_active)
VALUES (%s, %s, %s, false, NOT EXISTS (SELECT 1 FROM model_version WHERE is_active))
ON CONFLICT (name, version_label) DO NOTHING
"""


class JobError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


def fit(data: bytes) -> np.ndarray:
    """Decode a drawing and centre it on an 8:5 page of its own paper colour."""
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
    if image is None:
        raise JobError("unreadable_input", "One of the drawings could not be read.")
    if image.dtype != np.uint8:
        image = (image / 257).astype(np.uint8)
    if image.ndim == 2:
        image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    elif image.shape[2] == 4:
        alpha = image[..., 3:].astype(np.float32) / 255
        image = np.round(image[..., :3] * alpha + 255 * (1 - alpha)).astype(np.uint8)
    width, height = SIZE
    scale = min(width / image.shape[1], height / image.shape[0])
    w, h = max(round(image.shape[1] * scale), 1), max(round(image.shape[0] * scale), 1)
    small = cv2.resize(image, (w, h), interpolation=cv2.INTER_AREA)
    border = np.concatenate([small[0], small[-1], small[:, 0], small[:, -1]])
    page = np.full((height, width, 3), np.median(border, axis=0), np.uint8)
    x, y = (width - w) // 2, (height - h) // 2
    page[y : y + h, x : x + w] = small
    return page


def generate(start: np.ndarray, end: np.ndarray) -> list[np.ndarray]:
    return inbetween_baselines.flow_inbetween(start, end, FRAMES)


def make_frames(
    start: np.ndarray, end: np.ndarray, prompt: str | None, settings: Settings
) -> tuple[list[np.ndarray], tuple[str, str]]:
    """The in-between frames and the model that made them: the GPU service if it answers."""
    if settings.gpu_url and settings.gpu_token:
        try:
            frames = gpu.inbetween(
                settings.gpu_url,
                settings.gpu_token.get_secret_value(),
                start,
                end,
                prompt or DEFAULT_PROMPT,
                size=SIZE,
                frames=FRAMES,
                steps=settings.gpu_steps,
                timeout=settings.gpu_timeout_s,
            )
            return frames, gpu.MODEL
        except gpu.GpuError as exc:
            log.warning("GPU service failed, using the flow baseline: %s", exc)
    return generate(start, end), MODEL


def encode(frames: list[np.ndarray]) -> tuple[bytes, bytes]:
    """MP4 (12 frames per second) and a ZIP of lossless PNG frames."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for n, frame in enumerate(frames, start=1):
            archive.writestr(f"{n:03d}.png", cv2.imencode(".png", frame)[1].tobytes())
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "clip.mp4"
        result = subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s",
             f"{SIZE[0]}x{SIZE[1]}", "-r", "12", "-i", "-", "-c:v", "libx264", "-crf", "16",
             "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(target)],
            input=b"".join(f.tobytes() for f in frames), capture_output=True, timeout=120,
        )  # fmt: skip
        if result.returncode:
            raise JobError("encoding_failed", "The video could not be written.")
        return target.read_bytes(), buffer.getvalue()


def run_once(conn: psycopg.Connection, store: MediaStore, worker: str) -> bool:
    """Process one queued job. Returns whether there was one."""
    job = conn.execute(CLAIM, (worker, *MODEL)).fetchone()
    if job is None:
        return False
    log.info("job %s claimed", job["id"])
    keys: list[str] = []
    try:
        pages = []
        for column in ("start_asset_id", "end_asset_id"):
            key = conn.execute(INPUT, (job[column],)).fetchone()["storage_key"]
            pages.append(fit(store.read(key)))
        raw, model = make_frames(*pages, job["command_text"], get_settings())
        frames = Stylizer(job["style"]).apply(raw)
        video, archive = encode(frames)
        files = (
            ("result_video", "video/mp4", video),
            ("frames_archive", "application/zip", archive),
        )
        stored = []
        for kind, content_type, data in files:
            key = new_storage_key(content_type)
            store.put(key, data)
            keys.append(key)
            stored.append((kind, key, content_type, data))
        with conn.transaction():
            ids = [
                conn.execute(
                    INSERT_RESULT,
                    (job["owner_id"], kind, key, content_type, len(data), *SIZE,
                     hashlib.sha256(data).hexdigest()),
                ).fetchone()["id"]
                for kind, key, content_type, data in stored
            ]  # fmt: skip
            done = conn.execute(COMPLETE, (*ids, len(frames), *model, job["id"], worker))
            if done.rowcount != 1:
                raise JobError("cancelled", "The job was cancelled.")  # rolls the rows back
        log.info("job %s done", job["id"])
    except Exception as exc:
        for key in keys:
            store.delete(key)
        known = isinstance(exc, JobError)
        code = exc.code if known else "generation_failed"
        message = exc.message if known else "The generation failed unexpectedly."
        if not known:
            log.exception("job %s failed", job["id"])
        conn.execute(FAIL, (code, message, job["id"], worker))  # no effect when cancelled
    return True


def register(conn: psycopg.Connection) -> None:
    """Both models the worker may use; the flow baseline stays the active one."""
    flow = Path(inbetween_baselines.__file__).read_bytes()
    conn.execute(REGISTER, (*MODEL, hashlib.sha256(flow).hexdigest()))
    server = Path(gpu.__file__).resolve().parents[2] / "gpu" / "tooncrafter_server.py"
    conn.execute(REGISTER, (*gpu.MODEL, hashlib.sha256(server.read_bytes()).hexdigest()))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("register", "run"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    name = "CUE_MIGRATION_DATABASE_URL" if args.command == "register" else "CUE_WORKER_DATABASE_URL"
    url = os.environ.get(name)
    if not url:
        print(f"{name} is not set", file=sys.stderr)
        return 2
    with psycopg.connect(url, autocommit=True, row_factory=dict_row) as conn:
        if args.command == "register":
            register(conn)
            return 0
        store = LocalMediaStore(get_settings().media_root)
        worker = f"{socket.gethostname()}-{os.getpid()}"
        log.info("waiting for jobs as %s", worker)
        while True:
            if not run_once(conn, store, worker):
                time.sleep(1)


if __name__ == "__main__":
    sys.exit(main())
