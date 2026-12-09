"""ToonCrafter as a small HTTP service for the Cue worker, on a GPU machine (an L4 is enough).

    python tooncrafter_server.py setup          # once: code at a fixed commit, weights, packages
    CUE_GPU_TOKEN=... python tooncrafter_server.py serve [PORT]

    GET  /health                -> {"ok": true, "model": [...], "busy": false}
    POST /inbetween             multipart: start, end (PNG/JPEG), prompt (text), steps (int)
                                header: Authorization: Bearer <CUE_GPU_TOKEN>
                                -> application/zip with 00.png .. 15.png (512x320)

One request runs at a time; a second one waits for the first. The worker sends its own
start and end pages and puts them back at both ends, so the clip always begins and finishes
on the user's drawings. Code and weights: ToonCrafter (Xing et al. 2024, Apache-2.0) through
mattyamonaca/ToonCrafter_with_SketchGuidance (Apache-2.0); no sketch guidance is used here.
"""

import hmac
import io
import os
import subprocess
import sys
import threading
import time
import types
import zipfile
from typing import Annotated

ROOT = os.environ.get("CUE_TC_ROOT", "/content/tc")
FORK = "https://github.com/mattyamonaca/ToonCrafter_with_SketchGuidance"
COMMIT = "de2081fc0b7d725bdd1aa8655bfe68a623f3a124"
MODEL = ("tooncrafter", "512-interp-v1")
SEED, CFG, ETA, FS = 123, 7.5, 1.0, 10
MAX_STEPS = 50
MAX_BYTES = 12 * 2**20


def setup() -> None:
    run = lambda *cmd: subprocess.run(cmd, check=True)  # noqa: E731
    if not os.path.isdir(ROOT):
        run("git", "clone", "-q", FORK, ROOT)
        run("git", "-C", ROOT, "checkout", "-q", COMMIT)
    pip = [sys.executable, "-m", "pip", "install", "-q"]
    run(
        *pip,
        "pytorch_lightning==1.9.5",
        "omegaconf",
        "einops",
        "open_clip_torch==2.22.0",
        "kornia",
        "huggingface_hub",
        "fastapi",
        "uvicorn",
        "python-multipart",
    )
    run(*pip, "-U", "protobuf==6.33.5")  # open_clip 2.22 pulls an old protobuf
    from huggingface_hub import hf_hub_download

    ckpt = f"{ROOT}/checkpoints/tooncrafter_512_interp_v1"
    os.makedirs(ckpt, exist_ok=True)
    os.makedirs(f"{ROOT}/control_models", exist_ok=True)
    hf_hub_download("Doubiiu/ToonCrafter", "model.ckpt", local_dir=ckpt)
    controls = f"{ROOT}/control_models"
    hf_hub_download("Doubiiu/ToonCrafter", "sketch_encoder.ckpt", local_dir=controls)


class Engine:
    """The notebook's ToonCrafter setup, loaded once and kept warm."""

    def __init__(self) -> None:
        os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
        os.chdir(ROOT)
        sys.path.insert(0, ROOT)
        try:
            import decord  # noqa: F401
        except ImportError:  # only the training data loader needs it
            sys.modules["decord"] = types.SimpleNamespace(VideoReader=None, cpu=None)
        import lvdm.models.autoencoder_dualref as ae
        import scripts.gradio.i2v_test_application as app
        import torch
        import torch.nn.functional as F

        def attention(q, k, v, attn_bias=None, op=None):  # xformers stand-in
            if q.dim() == 4:
                t = lambda x: x.transpose(1, 2)  # noqa: E731
                return t(F.scaled_dot_product_attention(t(q), t(k), t(v), attn_mask=attn_bias))
            return F.scaled_dot_product_attention(q, k, v, attn_mask=attn_bias)

        if not getattr(ae, "XFORMERS_IS_AVAILABLE", False):
            ae.xformers = types.SimpleNamespace(
                ops=types.SimpleNamespace(memory_efficient_attention=attention),
                __version__="0.0.20",
            )
        app.extract_frames = lambda d: []
        self.captured: dict = {}

        def keep(batch, *args, **kwargs):  # the frames, instead of an mp4 on disk
            self.captured["x"] = batch.detach().float().cpu()

        app.save_videos = keep
        self.torch = torch
        self.i2v = app.Image2Video("/tmp/tc", resolution="320_512")
        model = self.i2v.model_list[0]
        decode = model.decode_first_stage

        parts = ("model", "control_model", "cond_stage_model", "embedder", "image_proj_model")

        def lean_decode(z, **kw):  # 16 frames do not decode next to the diffusion model on an L4
            for part in parts:
                if getattr(model, part, None) is not None:
                    getattr(model, part).cpu()
            torch.cuda.empty_cache()
            return decode(z, **kw)

        model.decode_first_stage = lean_decode
        self.lock = threading.Lock()

    def inbetween(self, start_rgb, end_rgb, prompt: str, steps: int):
        with self.lock:
            self.i2v.get_image(
                start_rgb,
                prompt,
                steps=steps,
                cfg_scale=CFG,
                eta=ETA,
                fs=FS,
                seed=SEED,
                image2=end_rgb,
                frame_guides=None,
                control_scale=0.0,
            )
            x = self.captured.pop("x")[0, 0]  # c, t, h, w in [-1, 1]
            return ((x.clamp(-1, 1) + 1) * 127.5).round().byte().permute(1, 2, 3, 0).numpy()


def build(engine, token: str):
    """The web app around an engine (anything with ``inbetween`` and ``lock``)."""
    import cv2
    import numpy as np
    from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
    from fastapi.responses import Response

    api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def picture(data: bytes):
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "picture too large")
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise HTTPException(422, "unreadable picture")
        image = cv2.resize(image, (512, 320), interpolation=cv2.INTER_AREA)
        return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

    @api.get("/health")
    def health():
        return {"ok": True, "model": MODEL, "busy": engine.lock.locked()}

    @api.post("/inbetween")
    def inbetween(  # plain def: the slow GPU call runs in a thread, /health stays live
        start: Annotated[UploadFile, File()],
        end: Annotated[UploadFile, File()],
        prompt: Annotated[str, Form()] = "",
        steps: Annotated[int, Form()] = MAX_STEPS,
        authorization: Annotated[str, Header()] = "",
    ):
        if not hmac.compare_digest(authorization, f"Bearer {token}"):
            raise HTTPException(401, "bad token")
        a, b = picture(start.file.read()), picture(end.file.read())
        t = time.time()
        text = prompt[:300] or "a hand-drawn character moves"
        frames = engine.inbetween(a, b, text, min(max(steps, 10), MAX_STEPS))
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
            for n, frame in enumerate(frames):
                bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
                archive.writestr(f"{n:02d}.png", cv2.imencode(".png", bgr)[1].tobytes())
        print({"frames": len(frames), "seconds": round(time.time() - t, 1)}, flush=True)
        return Response(buffer.getvalue(), media_type="application/zip")

    return api


def serve(port: int) -> None:
    import uvicorn

    token = os.environ.get("CUE_GPU_TOKEN", "")
    if len(token) < 24:
        sys.exit("set CUE_GPU_TOKEN to a long random value")
    uvicorn.run(build(Engine(), token), host="0.0.0.0", port=port, log_level="info")


if __name__ == "__main__":
    if sys.argv[1:2] == ["setup"]:
        setup()
    elif sys.argv[1:2] == ["serve"]:
        serve(int(sys.argv[2]) if len(sys.argv) > 2 else 8765)
    else:
        sys.exit(__doc__)
