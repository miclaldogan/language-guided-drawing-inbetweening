"""Redraw a line image as pen strokes instead of filtering its pixels.

A filtered photograph keeps every faint response of the filter. A drawing is a small number of
deliberate strokes. This module turns a line image into strokes and draws those: threshold,
thin to one-pixel centre lines, trace them into paths that continue straight through
junctions, drop the short ones, smooth each path, and paint it with a pen whose width swells
in the middle and tapers at both ends. Flat tones are added by quantising the performer's
colours to a few and filling simplified shapes.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

_NEIGHBOURS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


@dataclass(frozen=True)
class StrokeStyle:
    threshold: int = 150  # darker than this becomes line
    min_length: float = 18.0  # pixels; shorter strokes are dropped
    smooth: float = 3.0  # Gaussian sigma along the path, in samples
    width: float = 3.2  # pen width in the middle of a long stroke
    wobble: float = 0.4  # hand tremor in pixels
    overshoot: float = 3.0  # stroke ends run on a little, as a hand does


def trace(skeleton: np.ndarray) -> list[np.ndarray]:
    """Paths ``(N, 2)`` as x, y through a one-pixel skeleton, preferring to go straight on."""
    alive = skeleton > 0
    padded = np.pad(alive, 1)
    degree = sum(np.roll(padded, shift, (0, 1)) for shift in _NEIGHBOURS)[1:-1, 1:-1] * alive
    ends = np.argwhere(degree == 1)
    rest = np.argwhere(degree >= 2)
    height, width = alive.shape
    paths = []

    def walk(y: int, x: int, heading) -> list[tuple[int, int]]:
        path = []
        while True:
            best, best_score = None, -0.2 if heading is not None else -2.0
            for dy, dx in _NEIGHBOURS:
                ny, nx = y + dy, x + dx
                if 0 <= ny < height and 0 <= nx < width and alive[ny, nx]:
                    unit = np.array([dy, dx]) / np.hypot(dy, dx)
                    score = 0.0 if heading is None else float(unit @ heading)
                    if score > best_score:
                        best, best_score = (ny, nx), score
            if best is None:
                return path
            alive[best] = False
            path.append(best)
            tail = ([(y, x)] + path)[-8:]
            move = np.array(tail[-1], float) - np.array(tail[0], float)
            norm = np.linalg.norm(move)
            heading = move / norm if norm else heading
            y, x = best

    for y, x in np.vstack([ends, rest]) if len(ends) else rest:
        if not alive[y, x]:
            continue
        alive[y, x] = False
        forward = walk(y, x, None)
        heading = None
        if forward:
            move = np.array([y, x], float) - np.array(forward[min(6, len(forward) - 1)], float)
            heading = move / max(np.linalg.norm(move), 1e-6)
        backward = walk(y, x, heading) if heading is not None else []
        points = backward[::-1] + [(y, x)] + forward
        if len(points) > 3:
            paths.append(np.array(points, dtype=np.float32)[:, ::-1])
    return paths


def _gaussian(values: np.ndarray, sigma: float) -> np.ndarray:
    radius = int(3 * sigma)
    if radius < 1 or len(values) < 4:
        return values
    kernel = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    kernel /= kernel.sum()
    # Reflect about the end points so that stroke ends stay where they are.
    n = len(values)
    r = min(radius, n - 1)
    head = 2 * values[0] - values[r:0:-1]
    tail = 2 * values[-1] - values[-2 : -r - 2 : -1]
    padded = np.vstack([head, values, tail])
    out = np.stack([np.convolve(padded[:, k], kernel, "same") for k in range(2)], axis=1)
    return out[len(head) : len(head) + n]


def join(paths: list[np.ndarray], gap: float = 9.0) -> list[np.ndarray]:
    """Connect strokes whose ends nearly meet and point the same way."""
    paths = sorted(paths, key=len, reverse=True)
    used = [False] * len(paths)
    result = []

    def heading(path, at_end):
        a, b = (
            (path[-1], path[-min(8, len(path))])
            if at_end
            else (path[0], path[min(7, len(path) - 1)])
        )
        d = a - b
        return d / max(np.linalg.norm(d), 1e-6)

    for i, path in enumerate(paths):
        if used[i]:
            continue
        used[i] = True
        grown = True
        while grown:
            grown = False
            for j, other in enumerate(paths):
                if used[j]:
                    continue
                for candidate in (other, other[::-1]):
                    for flip in (False, True):
                        base = path[::-1] if flip else path
                        step = candidate[0] - base[-1]
                        if np.linalg.norm(step) > gap:
                            continue
                        if heading(base, True) @ -heading(candidate, False) < 0.6:
                            continue
                        path = np.vstack([base, candidate])
                        used[j] = grown = True
                        break
                    if used[j]:
                        break
                if grown:
                    break
        result.append(path)
    return result


def extract(
    line: np.ndarray, style: StrokeStyle, detail: tuple[float, float, float] | None = None
) -> list[np.ndarray]:
    """Strokes of a line image (255 = paper).

    ``detail`` is a circle (x, y, radius), normally the head, where fainter and shorter
    strokes are kept: a face needs lines that would be clutter on a sleeve.
    """
    limit = np.full(line.shape, style.threshold, np.float32)
    if detail is not None:
        x, y, radius = detail
        cv2.circle(limit, (int(x), int(y)), int(radius), float(style.threshold + 25), -1)
    blurred = cv2.GaussianBlur(line, (0, 0), 0.9)
    ink = (blurred < limit).astype(np.uint8) * 255
    ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    skeleton = cv2.ximgproc.thinning(ink)
    strokes = []
    for path in join([p for p in trace(skeleton) if len(p) >= 5]):
        length = float(np.linalg.norm(np.diff(path, axis=0), axis=1).sum())
        fine = detail is not None and np.hypot(*(path.mean(0) - detail[:2])) < detail[2]
        if length >= (style.min_length * 0.5 if fine else style.min_length):
            strokes.append(_gaussian(path, style.smooth * (0.6 if fine else 1.0)))
    return strokes


def paint(
    strokes: list[np.ndarray],
    shape: tuple[int, int],
    style: StrokeStyle,
    seed: int = 0,
    supersample: int = 2,
) -> np.ndarray:
    """Draw strokes with a tapering pen; returns coverage in [0, 1]."""
    rng = np.random.default_rng(seed)
    height, width = shape
    canvas = np.zeros((height * supersample, width * supersample), np.uint8)
    for path in strokes:
        step = np.linalg.norm(np.diff(path, axis=0), axis=1)
        length = step.sum()
        n = max(int(length), 4)
        at = np.concatenate([[0], np.cumsum(step)])
        s = np.linspace(0, length, n)
        points = np.stack([np.interp(s, at, path[:, k]) for k in range(2)], axis=1)
        for end, inner in ((0, min(6, n - 1)), (-1, -min(7, n))):  # run on past the ends
            d = points[end] - points[inner]
            points[end] += d / max(np.linalg.norm(d), 1e-6) * style.overshoot * rng.uniform(0.2, 1)
        knots = max(n // 18, 2)
        tremor = np.stack(
            [
                np.interp(
                    np.arange(n), np.linspace(0, n - 1, knots), rng.normal(0, style.wobble, knots)
                )
                for _ in range(2)
            ],
            axis=1,
        )
        points = points + tremor
        t = np.linspace(0, 1, n)
        taper = np.clip(np.sin(np.pi * np.clip(t * 0.96 + 0.02, 0, 1)) ** 0.55, 0.12, 1)
        weight = style.width * np.clip(length / 90, 0.45, 1.15) * rng.uniform(0.85, 1.1)
        for i in range(n - 1):
            a = tuple(np.round(points[i] * supersample * 8).astype(int))
            b = tuple(np.round(points[i + 1] * supersample * 8).astype(int))
            thick = max(1, int(round(weight * taper[i] * supersample)))
            cv2.line(canvas, a, b, 255, thick, cv2.LINE_AA, 3)
    small = cv2.resize(canvas, (width, height), interpolation=cv2.INTER_AREA)
    return small.astype(np.float32) / 255


# Lightness counts for less than hue, so a dark fold stays the colour of its garment.
_LAB_WEIGHT = np.array([0.45, 1.0, 1.0], np.float32)


def palette(samples: np.ndarray, k: int = 7, seed: int = 1) -> np.ndarray:
    """``k`` representative Lab colours of the performer's pixels over a whole clip."""
    cv2.setRNGSeed(seed)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 60, 0.1)
    data = samples.astype(np.float32) * _LAB_WEIGHT
    _, _, centres = cv2.kmeans(data, k, None, criteria, 5, cv2.KMEANS_PP_CENTERS)
    return centres / _LAB_WEIGHT


def flat_fill(
    bgr: np.ndarray, mask: np.ndarray, colours: np.ndarray, min_area: int = 160
) -> np.ndarray:
    """Nearest-palette fill in simplified shapes, as BGR float; undefined outside the mask."""
    soft = cv2.bilateralFilter(cv2.medianBlur(bgr, 7), 11, 40, 9)
    lab = cv2.cvtColor(soft, cv2.COLOR_BGR2LAB).astype(np.float32)
    distance = [np.linalg.norm((lab - c) * _LAB_WEIGHT, axis=-1) for c in colours]
    # Averaging the distances over a neighbourhood gives compact, rounded shapes.
    distance = np.stack([cv2.GaussianBlur(d, (0, 0), 2.5) for d in distance], axis=-1)
    label = cv2.medianBlur(distance.argmin(-1).astype(np.uint8), 11)
    inside = mask > 0.5
    for k in range(len(colours)):
        part = ((label == k) & inside).astype(np.uint8)
        count, regions, stats, _ = cv2.connectedComponentsWithStats(part)
        for r in range(1, count):
            if stats[r, cv2.CC_STAT_AREA] < min_area:
                area = regions == r
                ring = cv2.dilate(area.astype(np.uint8), np.ones((5, 5))).astype(bool) & ~area
                ring &= inside
                if ring.any():
                    label[area] = np.bincount(label[ring]).argmax()
    flat = np.clip(colours, 0, 255).round().astype(np.uint8)[label]
    return cv2.cvtColor(flat, cv2.COLOR_LAB2BGR).astype(np.float32)
