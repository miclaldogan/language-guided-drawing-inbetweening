"""B1 on Colab: Wan2.1 FLF2V 14B, first + last frame, with and without the plan sentence.

    python b1_colab.py [w00 w01 ...]   # the named windows, or all (resumes; skips done ones)

Inputs: /content/b1/inputs.zip (from b1_pack.py). Results: /content/b1/results/<w>/<cond>/NN.png
and an mp4 per run; zipped to RESULTS_ZIP (Drive when mounted). Same seed for both conditions,
so the only difference is the text.
"""

import json
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import torch
from PIL import Image

MODEL = "Wan-AI/Wan2.1-FLF2V-14B-720P-Diffusers"
BASE = Path("/content/b1")
DRIVE = Path("/content/drive/MyDrive/cue_b1")
FRAMES, STEPS, CFG, SEED = 33, 30, 5.5, 0
NEG = (
    "blurry, low quality, distorted body, extra limbs, deformed hands, flicker, "
    "frozen, still image, text, watermark"
)


def load(prompts):
    """Prompt embeddings first, then drop the text encoder and keep the rest on the GPU.

    CPU offload of the whole pipeline crashed the 52 GB Colab VM after the first window, so
    the 14B transformer is stored in fp8 (about 14 GB) and stays on the L4 the whole time.
    """
    import gc

    from diffusers import AutoencoderKLWan, WanImageToVideoPipeline
    from transformers import CLIPVisionModel

    enc = CLIPVisionModel.from_pretrained(
        MODEL, subfolder="image_encoder", torch_dtype=torch.float32
    )
    vae = AutoencoderKLWan.from_pretrained(MODEL, subfolder="vae", torch_dtype=torch.float32)
    pipe = WanImageToVideoPipeline.from_pretrained(
        MODEL, vae=vae, image_encoder=enc, torch_dtype=torch.bfloat16
    )
    pipe.text_encoder.to("cuda")
    embeds = {}
    with torch.no_grad():
        for text in dict.fromkeys(prompts):
            pos, neg = pipe.encode_prompt(
                prompt=text,
                negative_prompt=NEG,
                device="cuda",
                do_classifier_free_guidance=True,
                dtype=torch.bfloat16,
            )
            embeds[text] = (pos.cpu(), neg.cpu())
    pipe.text_encoder.to("cpu")
    pipe.text_encoder = None
    gc.collect()
    torch.cuda.empty_cache()
    pipe.transformer.enable_layerwise_casting(
        storage_dtype=torch.float8_e4m3fn, compute_dtype=torch.bfloat16
    )
    pipe.to("cuda")
    pipe.image_encoder.to("cpu")  # two pictures per window: fast enough on the CPU, saves 2.5 GB
    pipe.vae.enable_tiling()
    gc.collect()
    torch.cuda.empty_cache()
    print("on GPU:", round(torch.cuda.memory_allocated() / 2**30, 1), "GB", flush=True)
    return pipe, embeds


def windows():
    z = zipfile.ZipFile(BASE / "inputs.zip")
    meta = json.loads(z.read("windows.json"))
    for m in meta:
        m["first"] = Image.open(z.open(f"{m['name']}/first.jpg")).convert("RGB")
        m["last"] = Image.open(z.open(f"{m['name']}/last.jpg")).convert("RGB")
    return meta


def generate(pipe, embeds, m, prompt):
    g = torch.Generator("cuda").manual_seed(SEED)
    pos, neg = (e.to("cuda") for e in embeds[prompt])
    out = pipe(
        image=m["first"],
        last_image=m["last"],
        prompt_embeds=pos,
        negative_prompt_embeds=neg,
        height=480,
        width=832,
        num_frames=FRAMES,
        num_inference_steps=STEPS,
        guidance_scale=CFG,
        generator=g,
        output_type="np",
    )
    return (np.clip(out.frames[0], 0, 1) * 255).round().astype(np.uint8)


def save(frames, folder):
    from diffusers.utils import export_to_video

    folder.mkdir(parents=True, exist_ok=True)
    for i, f in enumerate(frames):
        Image.fromarray(f).save(folder / f"{i:02d}.png")
    export_to_video([f for f in frames], str(folder.with_suffix(".mp4")), fps=11)


def pack():
    target = DRIVE if DRIVE.parent.exists() else BASE
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target / "results.zip", "w", zipfile.ZIP_STORED) as z:
        for p in sorted((BASE / "results").rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(BASE / "results"))
    (target / "log.json").write_text((BASE / "log.json").read_text())
    print("packed ->", target / "results.zip")


def run(names=None, state=None):
    """Generate the named windows (all if None); state = (pipe, embeds) from an earlier call."""
    meta = [m for m in windows() if names is None or m["name"] in names]
    if state is None:
        state = load([m["prompt"] for m in windows()] + [windows()[0]["plain_prompt"]])
    pipe, embeds = state
    log_path = BASE / "log.json"
    log = json.loads(log_path.read_text()) if log_path.exists() else []
    for m in meta:
        for cond, prompt in (("text", m["prompt"]), ("plain", m["plain_prompt"])):
            folder = BASE / "results" / m["name"] / cond
            if (folder / f"{FRAMES - 1:02d}.png").exists():
                continue
            torch.cuda.reset_peak_memory_stats()
            t = time.time()
            frames = generate(pipe, embeds, m, prompt)
            save(frames, folder)
            log.append(
                {
                    "name": m["name"],
                    "cond": cond,
                    "steps": STEPS,
                    "seconds": round(time.time() - t, 1),
                    "peak_gb": round(torch.cuda.max_memory_allocated() / 2**30, 1),
                }
            )
            log_path.write_text(json.dumps(log, indent=1))
            print(log[-1], flush=True)
        pack()
    return state


def page(path, size=(832, 480)):
    """A drawing of any size, centred on a white page of the video's size (about 85% high)."""
    img = Image.open(path).convert("RGB")
    s = min(size[0] * 0.85 / img.width, size[1] * 0.85 / img.height)
    img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    out = Image.new("RGB", size, (255, 255, 255))
    out.paste(img, ((size[0] - img.width) // 2, (size[1] - img.height) // 2))
    return out


def custom(first, last, prompts, state=None, folder=BASE / "custom"):
    """Two pictures, one video per prompt. Reuses a loaded state; encodes new prompts on the CPU."""
    from transformers import UMT5EncoderModel

    if state is None:
        state = load(prompts)
    pipe, embeds = state
    new = [t for t in prompts if t not in embeds]
    if new:
        enc = UMT5EncoderModel.from_pretrained(
            MODEL, subfolder="text_encoder", torch_dtype=torch.bfloat16
        )
        pipe.text_encoder = enc
        with torch.no_grad():
            for text in new:
                pos, neg = pipe.encode_prompt(
                    prompt=text,
                    negative_prompt=NEG,
                    device="cpu",
                    do_classifier_free_guidance=True,
                    dtype=torch.bfloat16,
                )
                embeds[text] = (pos, neg)
        pipe.text_encoder = None
        del enc
    m = {"first": page(first), "last": page(last)}
    for k, text in enumerate(prompts):
        torch.cuda.reset_peak_memory_stats()
        t = time.time()
        frames = generate(pipe, embeds, m, text)
        save(frames, folder / f"p{k}")
        print(
            {
                "prompt": text,
                "steps": STEPS,
                "seconds": round(time.time() - t, 1),
                "peak_gb": round(torch.cuda.max_memory_allocated() / 2**30, 1),
            },
            flush=True,
        )
    return state


if __name__ == "__main__":
    run(sys.argv[1:] or None)
