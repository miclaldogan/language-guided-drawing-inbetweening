"""Flow-guided temporal stabilisation of line drawings.

Filtering every frame on its own makes thin lines appear and vanish between frames. Each
stabilised frame is therefore blended with the previous stabilised frame after that frame has
been moved along the optical flow, but only where the flow is trustworthy (the warped
photograph matches the current photograph). Where it is not, for example at occlusions or fast
hand motion, the current frame is used unchanged, so motion is never smeared.

Two flow estimators share one interface. ``FarnebackFlow`` needs only OpenCV and is the
default for development. ``RaftFlow`` uses the pretrained RAFT model from torchvision and is
the estimator named in the proposal; it needs the ``flow`` extra.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

import cv2
import numpy as np

from ..data.config import TemporalConfig


class FlowEstimator(Protocol):
    def __call__(self, reference: np.ndarray, target: np.ndarray) -> np.ndarray:
        """Flow ``(H, W, 2)`` such that ``reference[y, x] ~ target[y + v, x + u]``.

        Both images are float32 luminance in [0, 1].
        """


class FarnebackFlow:
    def __call__(self, reference: np.ndarray, target: np.ndarray) -> np.ndarray:
        to_u8 = lambda image: np.clip(image * 255.0, 0, 255).astype(np.uint8)  # noqa: E731
        return cv2.calcOpticalFlowFarneback(
            to_u8(reference), to_u8(target), None,
            pyr_scale=0.5, levels=4, winsize=21, iterations=3, poly_n=7, poly_sigma=1.5, flags=0,
        )  # fmt: skip


class RaftFlow:
    """RAFT (Teed and Deng, 2020) through torchvision. Weights are downloaded on first use."""

    def __init__(self, device: str | None = None, small: bool = False) -> None:
        try:
            import torch
            from torchvision.models import optical_flow
        except ImportError as exc:  # pragma: no cover - depends on the optional extra
            raise RuntimeError("RaftFlow needs the 'flow' extra: pip install -e '.[flow]'") from exc
        self._torch = torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        if small:
            weights = optical_flow.Raft_Small_Weights.DEFAULT
            model = optical_flow.raft_small(weights=weights)
        else:
            weights = optical_flow.Raft_Large_Weights.DEFAULT
            model = optical_flow.raft_large(weights=weights)
        self.model = model.to(self.device).eval()

    def _tensor(self, image: np.ndarray):
        torch = self._torch
        tensor = torch.from_numpy(image).to(self.device)[None, None].repeat(1, 3, 1, 1)
        return tensor * 2.0 - 1.0  # RAFT expects RGB in [-1, 1]

    def __call__(self, reference: np.ndarray, target: np.ndarray) -> np.ndarray:
        height, width = reference.shape
        if height % 8 or width % 8:
            raise ValueError("RAFT needs image sides divisible by 8")
        with self._torch.no_grad():
            flow = self.model(self._tensor(reference), self._tensor(target))[-1]
        return flow[0].permute(1, 2, 0).cpu().numpy().astype(np.float32)


def make_flow(name: str) -> FlowEstimator | None:
    if name == "none":
        return None
    if name == "farneback":
        return FarnebackFlow()
    if name == "raft":
        return RaftFlow()
    raise ValueError(f"unknown flow estimator: {name}")


def warp(image: np.ndarray, flow: np.ndarray) -> np.ndarray:
    """Sample ``image`` at ``(x + u, y + v)``: moves the target frame onto the reference."""
    height, width = flow.shape[:2]
    grid_x, grid_y = np.meshgrid(
        np.arange(width, dtype=np.float32), np.arange(height, dtype=np.float32)
    )
    return cv2.remap(
        image, grid_x + flow[..., 0], grid_y + flow[..., 1],
        interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE,
    )  # fmt: skip


def _reliable(current: np.ndarray, previous: np.ndarray, flow: np.ndarray, limit: float):
    """Soft mask in [0, 1]: 1 where the warped previous photograph matches the current one."""
    error = cv2.GaussianBlur(np.abs(current - warp(previous, flow)), (0, 0), 1.5)
    return np.clip(1.0 - error / limit, 0.0, 1.0)


def compute_flows(grays: Sequence[np.ndarray], flow: FlowEstimator) -> list[np.ndarray]:
    """Flow from each frame back to its predecessor; entry ``t - 1`` belongs to frame ``t``."""
    return [flow(grays[t], grays[t - 1]) for t in range(1, len(grays))]


def stabilize(
    lines: Sequence[np.ndarray],
    grays: Sequence[np.ndarray],
    flow: FlowEstimator,
    config: TemporalConfig,
    *,
    flows: Sequence[np.ndarray] | None = None,
) -> list[np.ndarray]:
    """Stabilise ``uint8`` line frames using the motion of their ``[0, 1]`` photographs.

    ``flows`` may carry the result of :func:`compute_flows` to avoid estimating it again.
    """
    if len(lines) != len(grays):
        raise ValueError("lines and grays must have the same length")
    if not lines:
        return []
    flows = flows if flows is not None else compute_flows(grays, flow)
    out = [lines[0].copy()]
    previous = lines[0].astype(np.float32)
    for t in range(1, len(lines)):
        field = flows[t - 1]
        weight = config.blend * _reliable(grays[t], grays[t - 1], field, config.max_warp_error)
        current = (1.0 - weight) * lines[t].astype(np.float32) + weight * warp(previous, field)
        out.append(np.clip(current, 0, 255).astype(np.uint8))
        previous = current
    return out


def flicker_score(
    lines: Sequence[np.ndarray],
    grays: Sequence[np.ndarray],
    flow: FlowEstimator,
    max_warp_error: float = 0.08,
    *,
    flows: Sequence[np.ndarray] | None = None,
) -> float:
    """Mean line change that motion does not explain, in [0, 1]; lower is steadier.

    For each pair of consecutive frames the previous drawing is moved along the flow and
    compared with the current drawing where the flow is reliable. A perfectly stable drawing
    of a moving subject scores 0.
    """
    flows = flows if flows is not None else compute_flows(grays, flow)
    total, weight_sum = 0.0, 0.0
    for t in range(1, len(lines)):
        field = flows[t - 1]
        mask = _reliable(grays[t], grays[t - 1], field, max_warp_error)
        difference = np.abs(
            lines[t].astype(np.float32) - warp(lines[t - 1].astype(np.float32), field)
        )
        total += float((difference * mask).sum()) / 255.0
        weight_sum += float(mask.sum())
    return total / weight_sum if weight_sum else 0.0
