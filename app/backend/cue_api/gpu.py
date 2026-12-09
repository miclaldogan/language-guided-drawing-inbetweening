"""Client for the GPU in-betweening service (``app/gpu/tooncrafter_server.py``).

The worker calls it when ``CUE_GPU_URL`` is set. Anything that goes wrong (service down,
timeout, bad answer) raises ``GpuError`` and the worker falls back to the CPU flow baseline,
so a job never fails only because the GPU machine is away.
"""

from __future__ import annotations

import io
import zipfile

import cv2
import httpx
import numpy as np

MODEL = ("tooncrafter", "512-interp-v1")


class GpuError(Exception):
    pass


def png(image: np.ndarray) -> bytes:
    return cv2.imencode(".png", image)[1].tobytes()


def inbetween(
    url: str,
    token: str,
    start: np.ndarray,
    end: np.ndarray,
    prompt: str,
    *,
    size: tuple[int, int],
    frames: int,
    steps: int = 50,
    timeout: float = 300.0,
    transport: httpx.BaseTransport | None = None,
) -> list[np.ndarray]:
    """``frames`` BGR pictures of ``size``, start to end; both ends are the inputs themselves."""
    try:
        with httpx.Client(timeout=timeout, transport=transport) as client:
            answer = client.post(
                url.rstrip("/") + "/inbetween",
                headers={"Authorization": f"Bearer {token}"},
                files={
                    "start": ("start.png", png(start), "image/png"),
                    "end": ("end.png", png(end), "image/png"),
                },
                data={"prompt": prompt, "steps": str(steps)},
            )
    except httpx.HTTPError as exc:
        raise GpuError(f"GPU service unreachable: {exc}") from exc
    if answer.status_code != 200:
        raise GpuError(f"GPU service answered {answer.status_code}")
    try:
        with zipfile.ZipFile(io.BytesIO(answer.content)) as archive:
            names = sorted(n for n in archive.namelist() if n.endswith(".png"))
            raw = [np.frombuffer(archive.read(n), np.uint8) for n in names]
        images = [cv2.imdecode(data, cv2.IMREAD_COLOR) for data in raw]
    except zipfile.BadZipFile as exc:
        raise GpuError("GPU service sent something that is not a zip") from exc
    if len(images) < 2 or any(i is None for i in images):
        raise GpuError("GPU service sent no usable frames")
    pick = np.linspace(0, len(images) - 1, frames).round().astype(int)
    out = [cv2.resize(images[i], size, interpolation=cv2.INTER_AREA) for i in pick]
    out[0], out[-1] = start.copy(), end.copy()
    return out
