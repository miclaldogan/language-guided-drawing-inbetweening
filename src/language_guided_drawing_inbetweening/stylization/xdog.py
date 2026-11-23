"""XDoG line extraction (Winnemöller, Kyprianidis and Olsen, 2012).

The response is a sharpened difference of two Gaussians, ``D = (1 + p) G(sigma) - p G(k sigma)``,
passed through a soft threshold: pixels with ``D >= epsilon`` become paper white and the rest
fall off as ``1 + tanh(phi (D - epsilon))``. The result is a white page with dark lines.

This is a classical filter, not a learned stylizer: it carries no training data of its own, so
it cannot leak the held-out people into the processing chain. It also does not anonymise
anyone; a line drawing of a face is still that person's face.
"""

from __future__ import annotations

import cv2
import numpy as np

from ..data.config import LineartConfig


def to_gray01(image: np.ndarray) -> np.ndarray:
    """BGR or grayscale ``uint8`` image to a float32 luminance image in [0, 1]."""
    if image.ndim == 3:
        image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return image.astype(np.float32) / 255.0


def xdog(gray: np.ndarray, config: LineartConfig) -> np.ndarray:
    """Return the line drawing of a [0, 1] luminance image as ``uint8`` (255 = paper)."""
    if gray.ndim != 2:
        raise ValueError("xdog expects a single-channel image")
    if config.denoise_sigma > 0:
        gray = cv2.GaussianBlur(gray, (0, 0), config.denoise_sigma)
    fine = cv2.GaussianBlur(gray, (0, 0), config.sigma)
    coarse = cv2.GaussianBlur(gray, (0, 0), config.sigma * config.k)
    response = (1.0 + config.sharpen) * fine - config.sharpen * coarse
    soft = 1.0 + np.tanh(config.phi * (response - config.epsilon))
    lines = np.where(response >= config.epsilon, 1.0, soft)
    return np.clip(lines * 255.0, 0, 255).astype(np.uint8)


def ink_ratio(lines: np.ndarray, threshold: int = 128) -> float:
    """Share of pixels darker than ``threshold``; a quick check for empty or flooded drawings."""
    return float((lines < threshold).mean())
