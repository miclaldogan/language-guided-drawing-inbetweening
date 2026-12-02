"""Graphite contour over dry gouache strokes: edges are drawn, the inside is painted.

The inside is not a filtered photograph. It is several thousand brush strokes that follow the
form, each taking one colour from the recording, over a warm underpainting that shows between
them. The stroke origins (``Brushes``) ride on the optical flow, so a stroke stays on the sleeve
it was painted on and the fill does not boil from drawing to drawing. Head and hands get strokes
about a pixel wide, which is what keeps the face recognisable.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .illustrate import contour_strokes, flow_field, hatch_strokes
from .strokes import StrokeStyle, extract, paint

GRAPHITE = np.array([44, 42, 44], np.float32)
PAPER = np.array([206, 231, 250], np.float32)  # BGR
UNDER = np.array([112, 160, 196], np.float32)  # warm ochre ground under the paint
SLANT = np.deg2rad(-52)  # the hand's own direction where the form gives none


def _blur(a: np.ndarray, sigma: float) -> np.ndarray:
    return cv2.GaussianBlur(a.astype(np.float32), (0, 0), sigma)


def _noise(shape: tuple[int, int], sigma: float, seed: int) -> np.ndarray:
    n = _blur(np.random.default_rng(seed).normal(0, 1, shape), sigma)
    return n / n.std()


def _streaks(shape: tuple[int, int], seed: int) -> np.ndarray:
    """Noise drawn out along the hand's slant: the trace of a nearly dry brush."""
    size = 41
    kernel = np.zeros((size, size), np.float32)
    d = np.array([np.cos(SLANT), np.sin(SLANT)]) * (size // 2)
    a, b = (np.round(size // 2 + s * d).astype(int).tolist() for s in (1, -1))
    cv2.line(kernel, a, b, 1.0, 1, cv2.LINE_AA)
    n = cv2.filter2D(
        _noise(shape, 0.9, seed), -1, kernel / kernel.sum(), borderType=cv2.BORDER_WRAP
    )
    return n / n.std()


def loosen(
    paths: list[np.ndarray], amount: float, seed: int, wavelength: float = 90
) -> list[np.ndarray]:
    """The same strokes as a hand searching for the line would repeat them."""
    rng = np.random.default_rng(seed)
    out = []
    for path in paths:
        n = len(path)
        knots = max(int(n / wavelength), 1) + 3
        t = np.linspace(0, knots - 1, n)
        k = np.clip(t.astype(int), 0, knots - 2)
        w = (1 - np.cos(np.pi * (t - k))) / 2
        value = rng.normal(0, amount, (knots, 2))
        out.append(
            (path + value[k] * (1 - w)[:, None] + value[k + 1] * w[:, None]).astype(np.float32)
        )
    return out


def segment_body(bgr: np.ndarray, mask: np.ndarray, regions=None) -> np.ndarray:
    """Snap the pose model's coarse person mask to the recording with GrabCut."""
    height, width = mask.shape
    small = cv2.resize(bgr, (640, int(640 * height / width)), interpolation=cv2.INTER_AREA)
    m = cv2.resize(mask.astype(np.float32), small.shape[1::-1])
    label = np.where(m > 0.5, cv2.GC_PR_FGD, cv2.GC_PR_BGD).astype(np.uint8)
    label[cv2.erode((m > 0.8).astype(np.uint8), np.ones((9, 9))) > 0] = cv2.GC_FGD
    label[cv2.dilate((m > 0.15).astype(np.uint8), np.ones((11, 11))) == 0] = cv2.GC_BGD
    if (label == cv2.GC_FGD).sum() < 200:
        return np.zeros(mask.shape, np.float32)
    cv2.setRNGSeed(1)
    models = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.grabCut(small, label, None, *models, 3, cv2.GC_INIT_WITH_MASK)
    cut = np.isin(label, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.float32)
    # The two must agree roughly: GrabCut refines the border, it does not invent or drop limbs.
    cut = np.clip(0.65 * _blur(cut, 1.0) + 0.35 * m, 0, 1)
    # Bright, colourless pixels near the border are wall seen between arm and body.
    lab = cv2.cvtColor(cv2.medianBlur(small, 5), cv2.COLOR_BGR2LAB).astype(np.float32)
    chroma = np.hypot(lab[..., 1] - 128, lab[..., 2] - 128)
    wall = (chroma < 11) & (lab[..., 0] > 125)
    if regions:  # teeth are bright and colourless too
        x, y, r = (v * small.shape[1] / width for v in regions[0])
        cv2.circle(head := np.zeros(m.shape, np.uint8), (int(x), int(y)), int(0.8 * r), 1, -1)
        wall &= head == 0
    cut[cv2.morphologyEx(wall.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3))) > 0] = 0
    solid = _blur(cv2.resize(cut, (width, height), interpolation=cv2.INTER_CUBIC), 3.2) > 0.5
    solid = cv2.morphologyEx(solid.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5)))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(solid)
    if count <= 1:
        return np.zeros(mask.shape, np.float32)
    big = 1 + stats[1:, cv2.CC_STAT_AREA].argmax()
    hole = cv2.morphologyEx((labels == big).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3)))
    return (_blur(hole, 2.0) > 0.5).astype(np.float32)


@dataclass(frozen=True)
class Layer:
    spacing: float
    length: float
    width: float
    fine: bool = False  # only on head and hands


LAYERS = (
    Layer(9.0, 52, 7.0),
    Layer(6.5, 34, 3.2),
    Layer(4.0, 13, 2.6, fine=True),
    Layer(2.4, 8, 1.3, fine=True),
)


class Brushes:
    """Stroke origins of one layer, carried along by the motion of the body."""

    def __init__(self, layer: Layer, seed: int):
        self.layer, self.rng = layer, np.random.default_rng(seed)
        self.xy = np.zeros((0, 2), np.float32)
        self.traits = np.zeros((0, 4), np.float32)  # length, tone, angle, order

    def step(self, flow: np.ndarray | None, allowed: np.ndarray) -> None:
        height, width = allowed.shape
        if flow is not None and len(self.xy):
            x = np.clip(self.xy.round().astype(int), 0, [width - 1, height - 1])
            self.xy = self.xy + flow[x[:, 1], x[:, 0]]
        inside = (self.xy >= 0).all(1) & (self.xy[:, 0] < width - 1) & (self.xy[:, 1] < height - 1)
        self.xy, self.traits = self.xy[inside], self.traits[inside]
        x = self.xy.astype(int)
        keep = allowed[x[:, 1], x[:, 0]] > 0.5
        # One origin per cell; a little overcrowding is tolerated so strokes do not pop.
        cell = self.layer.spacing
        key = (x[:, 1] // (0.6 * cell)).astype(int) * 10000 + (x[:, 0] // (0.6 * cell)).astype(int)
        first = np.zeros(len(x), bool)
        first[np.unique(key, return_index=True)[1]] = True
        keep &= first
        self.xy, self.traits = self.xy[keep], self.traits[keep]
        rows, cols = int(height / cell) + 1, int(width / cell) + 1
        full = np.zeros((rows, cols), bool)
        c = (self.xy / cell).astype(int)
        full[c[:, 1], c[:, 0]] = True
        gy, gx = np.nonzero(~full)
        new = (np.stack([gx, gy], 1) + self.rng.random((len(gx), 2))) * cell
        new = new[(new[:, 0] < width - 1) & (new[:, 1] < height - 1)].astype(np.float32)
        x = new.astype(int)
        new = new[allowed[x[:, 1], x[:, 0]] > 0.5]
        traits = np.stack(
            [
                self.rng.uniform(0.6, 1.3, len(new)), self.rng.normal(0, 1, len(new)),
                self.rng.normal(0, 0.16, len(new)), self.rng.random(len(new)),
            ],
            1,
        )  # fmt: skip
        self.xy = np.vstack([self.xy, new])
        self.traits = np.vstack([self.traits, traits.astype(np.float32)])

    def lay(self, canvas: np.ndarray, colour: np.ndarray, field, allowed: np.ndarray) -> None:
        """Paint every stroke on ``canvas`` (uint8 BGR, in place)."""
        layer = self.layer
        n, (height, width) = len(self.xy), allowed.shape
        if not n:
            return
        steps = max(int(layer.length / 5), 3)
        x = self.xy.astype(int)
        fx, fy = field
        turn = self.traits[:, 2]
        arms = []
        for sign in (1, -1):
            p = self.xy.copy()
            d = sign * np.stack([fx[x[:, 1], x[:, 0]], fy[x[:, 1], x[:, 0]]], 1)
            c, s = np.cos(turn), np.sin(turn)
            d = np.stack([d[:, 0] * c - d[:, 1] * s, d[:, 0] * s + d[:, 1] * c], 1)
            live = np.ones(n, bool)
            stride = (layer.length / 2 / steps) * self.traits[:, 0]
            arm = []
            start = cv2.cvtColor(colour, cv2.COLOR_BGR2LAB).astype(np.float32)
            here = start[x[:, 1], x[:, 0]]
            for _ in range(steps):
                q = np.clip(p.astype(int), 0, [width - 1, height - 1])
                f = np.stack([fx[q[:, 1], q[:, 0]], fy[q[:, 1], q[:, 0]]], 1)
                f *= np.where((f * d).sum(1) < 0, -1, 1)[:, None]
                d = 0.65 * d + 0.35 * f
                nxt = p + d * stride[:, None]
                q = np.clip(nxt.astype(int), 0, [width - 1, height - 1])
                # A stroke ends where the body or the colour under it ends.
                same = np.abs(start[q[:, 1], q[:, 0]] - here) @ np.array([0.5, 1, 1]) < 26
                live &= (allowed[q[:, 1], q[:, 0]] > 0.5) & same
                p = np.where(live[:, None], nxt, p)
                arm.append(p)
            arms.append(arm)
        paths = np.stack(arms[1][::-1] + [self.xy] + arms[0], 1)  # n, points, 2
        base = colour[x[:, 1], x[:, 0]].astype(np.float32)
        tone = self.traits[:, 1:2]
        base = base * (1 + (0.035 if layer.fine else 0.085) * tone)
        bristles = 1 if layer.width < 2 else (3 if layer.fine else int(layer.width))
        side = np.gradient(paths, axis=1)
        side = np.stack([-side[..., 1], side[..., 0]], -1)
        side /= np.linalg.norm(side, axis=-1, keepdims=True) + 1e-3
        for i in np.argsort(self.traits[:, 3]):
            jit = self.traits[i, 3]
            for b in range(bristles):
                offset = (b - (bristles - 1) / 2) * layer.width / max(bristles, 1)
                h = (np.sin(jit * 917 + b * 12.9) * 43758.5) % 1  # fixed per bristle
                if bristles > 3 and h < 0.16:
                    continue
                cut = int(h * 3) if bristles > 3 else 0
                line = paths[i, cut : paths.shape[1] - int(h * 7 % 3) * (bristles > 3)]
                line = line + side[i, cut : cut + len(line)] * offset
                shade = np.clip(base[i] * (1 + 0.10 * (h - 0.5) * (bristles > 1)), 0, 255)
                thick = max(1, int(round(layer.width / bristles)))
                cv2.polylines(canvas, [np.round(line * 8).astype(np.int32)], False,
                              shade.tolist(), thick, cv2.LINE_AA, 3)  # fmt: skip


def painting_colours(bgr: np.ndarray, solid: np.ndarray, zone: np.ndarray):
    """The recording's colours as a painter would mix them: smooth cloth, clear face."""
    cloth = cv2.bilateralFilter(bgr, 9, 40, 7)
    cloth = cloth.astype(np.float32) + 0.5 * (_blur(cloth, 3) - _blur(cloth, 22))
    face = cv2.bilateralFilter(bgr, 7, 22, 5).astype(np.float32)
    face = face + 0.8 * (_blur(face, 0.8) - _blur(face, 4))
    t = zone[..., None]
    mixed = np.clip(cloth * (1 - t) + face * t, 0, 255).astype(np.uint8)
    lab = cv2.cvtColor(mixed, cv2.COLOR_BGR2LAB).astype(np.float32)
    body = solid > 0
    if body.any():
        lab[..., 0] = np.clip(42 + lab[..., 0] * (0.86 + 0.06 * (1 - zone)), 0, 250)
        lab[..., 1:] = 128 + (lab[..., 1:] - 128) * (1 + 0.15 * zone[..., None])
        lab[..., 2] += 7  # a warm light over everything ties it to the paper
    # Outside the body, repeat the nearest body colour so no stroke picks up the room.
    out = cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)
    core = cv2.erode(solid.astype(np.uint8), np.ones((5, 5)))
    _, near = cv2.distanceTransformWithLabels(
        1 - core, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
    )
    if core.any():
        lookup = np.zeros((near.max() + 1, 3), np.uint8)
        lookup[near[core > 0]] = out[core > 0]
        out = lookup[near]
    return out


class SketchPainter:
    """Draws the frames of one clip in order; ``flow`` maps the previous frame to this one."""

    def __init__(self, shape: tuple[int, int], seed: int = 0):
        self.shape = shape
        self.brushes = [Brushes(layer, seed + k) for k, layer in enumerate(LAYERS)]
        self.tooth = _noise(shape, 0.8, 11)
        self.ragged = _noise(shape, 5, 12), _noise(shape, 5, 13)
        self.patch = _noise(shape, 22, 14)
        self.streaks = _streaks(shape, 16)
        self.paper = np.clip(
            PAPER + (self.tooth * 2.2 + _noise(shape, 40, 15) * 1.2)[..., None], 0, 255
        )
        self.grid = np.mgrid[0 : shape[0], 0 : shape[1]].astype(np.float32)

    def frame(self, bgr, solid, regions, pen, flow=None, seed: int = 0) -> np.ndarray:
        """One drawing. ``pen`` is learned line art (0..1 coverage) with clear head and hands."""
        height, width = self.shape
        regions = regions or []
        zone = np.zeros(self.shape, np.float32)
        for k, (x, y, r) in enumerate(regions):
            cv2.circle(zone, (int(x), int(y)), int((0.8 if k == 0 else 1.0) * r), 1.0, -1)
        lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
        green = _blur((lab[..., 1] < 122).astype(np.float32), 2.5) > 0.5
        zone = _blur(zone * ~green, 5) * solid
        colour = painting_colours(bgr, solid, zone)
        gray = cv2.cvtColor(colour, cv2.COLOR_BGR2GRAY).astype(np.float32)

        def field(sigma, trust):
            b = _blur(gray, 1.2)
            gx, gy = cv2.Sobel(b, cv2.CV_32F, 1, 0), cv2.Sobel(b, cv2.CV_32F, 0, 1)
            xx, yy, xy = (_blur(v, sigma) for v in (gx * gx, gy * gy, gx * gy))
            # Where no fold or edge dominates, the hand falls back to its own slant.
            xx, yy, xy = (
                xx + trust * np.sin(SLANT) ** 2, yy + trust * np.cos(SLANT) ** 2,
                xy - trust * np.sin(SLANT) * np.cos(SLANT),
            )  # fmt: skip
            angle = 0.5 * np.arctan2(2 * xy, xx - yy) + np.pi / 2
            return np.cos(angle), np.sin(angle)

        yy, xx = self.grid
        rag = cv2.remap(solid.astype(np.float32), xx + 1.6 * self.ragged[0] * (1 - zone),
                        yy + 1.6 * self.ragged[1] * (1 - zone), cv2.INTER_LINEAR)  # fmt: skip
        body = np.clip((_blur(rag, 0.9) - 0.3) * 2.5, 0, 1)
        smooth = cv2.medianBlur(colour, 9).astype(np.float32)
        thin = np.clip(0.45 + 0.14 * self.patch, 0.15, 0.7)[..., None]
        ground = smooth * thin + (0.75 * UNDER + 0.25 * self.paper) * (1 - thin)
        t = zone[..., None]
        ground = ground * (1 - t) + smooth * t
        canvas = np.clip(ground, 0, 255).astype(np.uint8)
        broad, tight = field(7.0, 900.0), field(2.6, 60.0)
        for brush in self.brushes:
            fine = brush.layer.fine
            allowed = ((zone > 0.35) if fine else (solid > 0) & (zone < 0.6)).astype(np.float32)
            brush.step(flow, allowed)
            brush.lay(canvas, colour, tight if fine else broad, allowed)
        paintwork = canvas.astype(np.float32)
        # Dry brush: paper tooth and worn patches let the ground through, never on the face.
        worn = np.clip((self.streaks * 0.8 + self.patch * 0.55 - 1.25) * 1.1, 0, 0.7) * (1 - zone)
        paintwork += (ground - paintwork) * worn[..., None]
        paintwork *= 1 + (0.02 * self.tooth * (1 - 0.6 * zone))[..., None]
        out = self.paper * (1 - body[..., None]) + paintwork * body[..., None]

        # Graphite.
        inside = cv2.distanceTransform(solid.astype(np.uint8), cv2.DIST_L2, 5)
        contour = contour_strokes(solid)
        line = np.zeros(self.shape, np.float32)
        soft = 1 - 0.55 * _blur(zone, 4)
        for k, (w, wobble, over, dark) in enumerate(
            ((2.3, 0.5, 6, 0.85), (1.4, 1.6, 16, 0.55), (1.2, 3.4, 26, 0.4), (1.0, 5.5, 36, 0.3))
        ):
            style = StrokeStyle(width=w, wobble=0.25, overshoot=over)
            pass_ = paint(
                loosen(contour, wobble if k else 0.4, seed * 7 + k), self.shape, style, seed * 7 + k
            )
            line = np.maximum(line, dark * pass_ * (soft if k else 1 - 0.3 * zone))
        style = StrokeStyle(threshold=178, min_length=26, smooth=4, width=2.4, wobble=0.8,
                            overshoot=8)  # fmt: skip
        source = np.where((inside > 7) & (zone < 0.4), 255 - 255 * pen, 255).astype(np.uint8)
        folds = extract(source, style)
        loose = StrokeStyle(width=1.2, wobble=2.0, overshoot=14)
        fold = np.maximum(paint(folds, self.shape, style, seed),
                          0.5 * paint(folds, self.shape, loose, seed + 8))  # fmt: skip
        shade = np.clip((_blur(gray, 26) - _blur(gray, 3)) / 18, 0, 1) * (inside > 5) * (1 - zone)
        pencil = StrokeStyle(width=1.5, wobble=0.7, overshoot=6)
        hatch = paint(hatch_strokes(shade, broad, 7.0, 60, 3), self.shape, pencil, 6)
        skin = np.percentile(gray[zone > 0.7], 75) if (zone > 0.7).sum() > 60 else 150.0
        hair = np.clip((0.55 * skin - gray) / (0.3 * skin), 0, 1) * zone
        strand = paint(hatch_strokes(hair, flow_field(gray, 3.5), 4.0, 26, 2), self.shape,
                       StrokeStyle(width=1.5, wobble=0.3, overshoot=3), 4)  # fmt: skip
        detail = np.clip((pen - 0.12) * 1.5, 0, 1) * zone
        tooth = np.clip(0.92 + 0.14 * self.tooth, 0.5, 1.1)
        cover = np.maximum.reduce(
            [line, 0.85 * fold, 0.5 * hatch, 0.7 * strand, 0.8 * detail]
        ) * tooth  # fmt: skip
        fade = np.clip((height - 6 - yy) / 90, 0, 1) ** 0.7
        out = out * (1 - cover[..., None]) + GRAPHITE * cover[..., None]
        out = self.paper * (1 - fade[..., None]) + out * fade[..., None]
        return np.clip(out, 0, 255).astype(np.uint8)
