"""Picture styles offered in the studio: one photograph or one clip, redrawn on the CPU.

These are image filters, not learned models. They make the style choice usable today and give
every later, learned style the same interface: ``Stylizer(style).apply(frames)``. A clip is
styled with state taken from its first frame (palette, paper grain), so a colour or a paper
fibre does not change from frame to frame.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np


@dataclass(frozen=True)
class Style:
    id: str
    label: str
    note: str


STYLES: tuple[Style, ...] = (
    Style("real", "Realistic", "Your picture as it is, gently cleaned."),
    Style("sketch", "Pencil sketch", "Graphite on warm paper."),
    Style("ink", "Ink", "Bold brush lines, no shading."),
    Style("watercolour", "Watercolour", "Soft washes that bleed at the edges."),
    Style("gouache", "Gouache", "Flat, opaque paint in a small palette."),
    Style("cartoon", "Cartoon", "Clean outlines and cel colours."),
)
STYLE_IDS = tuple(s.id for s in STYLES)
PAPER = np.array([232, 240, 246], np.float32)  # BGR, warm white


def _grain(shape: tuple[int, int], seed: int = 7) -> np.ndarray:
    """Paper fibre, 0.9-1.0, the same for every frame of a clip."""
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, 1, shape).astype(np.float32)
    fine = cv2.GaussianBlur(noise, (0, 0), 0.8)
    coarse = cv2.GaussianBlur(noise, (0, 0), 6)
    g = 0.6 * fine / (fine.std() + 1e-6) + 0.4 * coarse / (coarse.std() + 1e-6)
    return np.clip(0.955 + 0.022 * g, 0.88, 1.0)


def _lines(gray: np.ndarray, sigma: float, k: float = 1.6, tau: float = 0.985, phi: float = 60.0):
    """Extended difference of Gaussians: 1 on paper, 0 on a line."""
    g = gray.astype(np.float32) / 255
    a = cv2.GaussianBlur(g, (0, 0), sigma)
    b = cv2.GaussianBlur(g, (0, 0), sigma * k)
    d = a - tau * b
    return np.where(d >= 0, 1.0, 1.0 + np.tanh(phi * d)).astype(np.float32)


def _scale(image: np.ndarray) -> float:
    """Filters are tuned for a 720-pixel long side."""
    return max(image.shape[:2]) / 720


@dataclass
class Stylizer:
    style: str
    _palette: np.ndarray | None = field(default=None, repr=False)
    _grain: np.ndarray | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.style not in STYLE_IDS:
            raise ValueError(f"unknown style {self.style!r}")

    def apply(self, frames: list[np.ndarray]) -> list[np.ndarray]:
        return [self.frame(f) for f in frames]

    def frame(self, bgr: np.ndarray) -> np.ndarray:
        if bgr.ndim != 3 or bgr.shape[2] != 3 or bgr.dtype != np.uint8:
            raise ValueError("expected an 8-bit BGR image")
        if self._grain is None or self._grain.shape != bgr.shape[:2]:
            self._grain = _grain(bgr.shape[:2])
        return getattr(self, f"_{self.style}")(bgr)

    def _paper(self, ink: np.ndarray) -> np.ndarray:
        """Ink amount 0-1 on paper, as BGR."""
        out = PAPER[None, None] * (1 - ink[..., None] * 0.86)
        return np.clip(out * self._grain[..., None], 0, 255).astype(np.uint8)

    def _palette_of(self, bgr: np.ndarray, k: int) -> np.ndarray:
        if self._palette is None or len(self._palette) != k:
            sample = cv2.resize(bgr, (160, 160 * bgr.shape[0] // bgr.shape[1] or 1))
            lab = cv2.cvtColor(sample, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
            criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 0.5)
            cv2.setRNGSeed(1)
            _, _, centres = cv2.kmeans(lab, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
            self._palette = centres
        return self._palette

    def _quantize(self, bgr: np.ndarray, k: int) -> np.ndarray:
        centres = self._palette_of(bgr, k)
        lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
        d = (centres**2).sum(1)[None] - 2 * lab @ centres.T  # |x|^2 is the same for every centre
        flat = centres[d.argmin(1)].astype(np.uint8).reshape(bgr.shape)
        return cv2.cvtColor(flat, cv2.COLOR_LAB2BGR)

    # ------------------------------------------------------------------ styles

    def _real(self, bgr: np.ndarray) -> np.ndarray:
        return cv2.bilateralFilter(bgr, 5, 20, 5)

    def _sketch(self, bgr: np.ndarray) -> np.ndarray:
        s = _scale(bgr)
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        blur = cv2.GaussianBlur(255 - gray, (0, 0), 9 * s)
        dodge = cv2.divide(gray, 255 - blur, scale=256).astype(np.float32) / 255
        tone = np.clip(dodge, 0, 1) ** 2.2
        contour = _lines(gray, 1.0 * s)
        ink = np.clip((1 - tone) * 0.75 + (1 - contour) * 0.6, 0, 1)
        return self._paper(ink)

    def _ink(self, bgr: np.ndarray) -> np.ndarray:
        s = _scale(bgr)
        gray = cv2.bilateralFilter(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), 9, 40, 9)
        line = _lines(gray, 1.6 * s, tau=0.99, phi=200)
        dark = (cv2.GaussianBlur(gray, (0, 0), 2 * s) < 55).astype(np.float32)
        ink = np.clip((1 - line) + dark, 0, 1)
        ink = cv2.GaussianBlur(ink, (0, 0), 0.6 * s)
        return self._paper(np.clip(ink * 1.15, 0, 1))

    def _watercolour(self, bgr: np.ndarray) -> np.ndarray:
        s = _scale(bgr)
        wash = cv2.stylization(bgr, sigma_s=120, sigma_r=0.6)
        wash = self._quantize(wash, 12)
        wash = cv2.GaussianBlur(wash, (0, 0), 2.5 * s).astype(np.float32)
        wash = 255 - (255 - wash) * 0.7  # thinned with water
        # Pigment pools at the edge of a wash.
        edge = cv2.morphologyEx(
            cv2.cvtColor(wash.astype(np.uint8), cv2.COLOR_BGR2GRAY),
            cv2.MORPH_GRADIENT,
            np.ones((3, 3), np.uint8),
        ).astype(np.float32)
        wash *= (1 - np.clip(edge / 255 * 1.4, 0, 0.35))[..., None]
        paint = PAPER + (wash - 255) * 0.85  # transparent: paper shows through
        line = _lines(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), 1.2 * s)
        paint *= (0.55 + 0.45 * line)[..., None]
        return np.clip(paint * self._grain[..., None], 0, 255).astype(np.uint8)

    def _gouache(self, bgr: np.ndarray) -> np.ndarray:
        s = _scale(bgr)
        smooth = bgr
        for _ in range(3):
            smooth = cv2.bilateralFilter(smooth, 9, 50, 7)
        flat = self._quantize(smooth, 10)
        flat = cv2.medianBlur(flat, 2 * round(2 * s) + 1)
        line = _lines(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), 1.4 * s)
        out = flat.astype(np.float32) * (0.7 + 0.3 * line)[..., None]
        return np.clip(out * (0.5 + 0.5 * self._grain[..., None]) / 0.98, 0, 255).astype(np.uint8)

    def _cartoon(self, bgr: np.ndarray) -> np.ndarray:
        s = _scale(bgr)
        smooth = bgr
        for _ in range(4):
            smooth = cv2.bilateralFilter(smooth, 9, 60, 7)
        flat = self._quantize(smooth, 7)
        gray = cv2.medianBlur(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), 5)
        edges = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 2 * round(4 * s) + 1, 6
        )
        edges = cv2.erode(edges, np.ones((2, 2), np.uint8)) if s > 1.2 else edges
        return cv2.bitwise_and(flat, flat, mask=edges)


def stylize(bgr: np.ndarray, style: str) -> np.ndarray:
    """One picture in one style."""
    return Stylizer(style).frame(bgr)


def watermark(bgr: np.ndarray, text: str = "Cue") -> np.ndarray:
    """A small mark in the lower right corner for free results."""
    out = bgr.copy()
    h, w = out.shape[:2]
    size = max(0.5, min(w, h) / 600)
    thick = max(1, round(size * 2))
    (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_DUPLEX, size, thick)
    x, y = w - tw - round(16 * size), h - round(16 * size)
    pad = round(8 * size)
    box = out[y - th - pad : y + pad, x - pad : x + tw + pad]
    box[:] = (box.astype(np.float32) * 0.45 + 255 * 0.55).astype(np.uint8)
    cv2.putText(out, text, (x, y), cv2.FONT_HERSHEY_DUPLEX, size, (60, 30, 200), thick, cv2.LINE_AA)
    return out
