"""Inbetweening baselines that need no training: cross-dissolve and bidirectional flow.

They see only the two drawings. Neither knows about language, so neither can follow the order
in a motion plan; they are the references the proposed model has to beat.
"""

from __future__ import annotations

import cv2
import numpy as np


def cross_dissolve(start: np.ndarray, end: np.ndarray, frames: int = 16) -> list[np.ndarray]:
    a, b = start.astype(np.float32), end.astype(np.float32)
    return [np.round(a + (b - a) * t).astype(np.uint8) for t in np.linspace(0, 1, frames)]


def _flow(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    dis.setFinestScale(1)
    gray = [cv2.GaussianBlur(cv2.cvtColor(v, cv2.COLOR_BGR2GRAY), (0, 0), 1.2) for v in (a, b)]
    flow = dis.calc(*gray, None)
    return np.dstack([cv2.medianBlur(flow[..., k], 5) for k in range(2)])


def flow_inbetween(start: np.ndarray, end: np.ndarray, frames: int = 16) -> list[np.ndarray]:
    """Warp both drawings toward time t along the optical flow and blend them.

    The first and last frame are the inputs themselves, untouched.
    """
    forward, backward = _flow(start, end), _flow(end, start)
    height, width = start.shape[:2]
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    out = [start.copy()]
    for t in np.linspace(0, 1, frames)[1:-1]:
        # Approximate flow from the in-between time to each end (Jiang et al., 2018).
        to_start = -(1 - t) * t * forward + t * t * backward
        to_end = (1 - t) ** 2 * forward - t * (1 - t) * backward
        warped = [
            cv2.remap(
                image, xx + flow[..., 0].astype(np.float32), yy + flow[..., 1].astype(np.float32),
                cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE,
            )
            for image, flow in ((start, to_start), (end, to_end))
        ]  # fmt: skip
        blend = warped[0].astype(np.float32) * (1 - t) + warped[1] * t
        out.append(np.clip(np.round(blend), 0, 255).astype(np.uint8))
    out.append(end.copy())
    return out
