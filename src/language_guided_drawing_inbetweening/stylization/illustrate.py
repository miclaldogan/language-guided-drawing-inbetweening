"""Illustrate one frame with pen strokes only: no filtered texture reaches the page.

Layers, back to front: flat material colours with one hard shadow shape each; form-following
hatching in the shadows and hair; fold strokes inside the body; fine strokes and solid darks
for face and hands, taken from an enlarged crop; one clean, weighted contour.
"""

from __future__ import annotations

from collections.abc import Callable

import cv2
import numpy as np

from .strokes import StrokeStyle, _gaussian, extract, paint

Region = tuple[float, float, float]  # x, y, radius
LAB_WEIGHT = np.array([0.4, 1.0, 1.0], np.float32)


def refine_mask(bgr: np.ndarray, mask: np.ndarray, hands: np.ndarray | None = None) -> np.ndarray:
    """Snap a soft segmentation to image edges and keep the main body.

    ``hands`` marks where fingers must not be smoothed together.
    """
    guide = cv2.GaussianBlur(bgr, (0, 0), 1.0)
    fine = cv2.ximgproc.guidedFilter(guide, mask.astype(np.float32), 9, 60.0)
    solid = (cv2.GaussianBlur(fine, (0, 0), 2.0) > 0.5).astype(np.uint8)
    solid = cv2.morphologyEx(solid, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    if hands is not None and hands.any():
        # Skin colour decides where the soft mask cannot separate fingers.
        ycc = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb)
        skin = (ycc[..., 1] > 138) & (ycc[..., 2] < 124)
        green = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)[..., 1] < 121
        cloth = (fine > 0.6) & green
        sharp = cv2.medianBlur(((skin | cloth) & (mask > 0.15)).astype(np.uint8), 5)
        solid = np.maximum(solid, sharp * (hands > 0)).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(solid)
    if count <= 1:
        return np.zeros(mask.shape, np.float32)
    keep = np.zeros_like(solid)
    biggest = stats[1:, cv2.CC_STAT_AREA].max()
    for i in range(1, count):
        if stats[i, cv2.CC_STAT_AREA] > 0.04 * biggest:
            keep[labels == i] = 1
    return (cv2.GaussianBlur(keep.astype(np.float32), (0, 0), 1.3) > 0.5).astype(np.float32)


def contour_strokes(solid: np.ndarray) -> list[np.ndarray]:
    """The silhouette as strokes, lifted at sharp corners and at the frame border."""
    height, width = solid.shape
    contours, _ = cv2.findContours(solid.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    strokes = []
    for contour in contours:
        points = contour[:, 0].astype(np.float32)
        if len(points) < 60:
            continue
        looped = np.vstack([points[-24:], points, points[:24]])
        points = _gaussian(looped, 2.6)[24:-24]
        step = 9
        ahead, behind = np.roll(points, -step, 0) - points, points - np.roll(points, step, 0)
        norm = np.linalg.norm(ahead, axis=1) * np.linalg.norm(behind, axis=1) + 1e-6
        turn = np.degrees(np.arccos(np.clip((ahead * behind).sum(1) / norm, -1, 1)))
        border = (
            (points[:, 0] < 4) | (points[:, 1] < 4)
            | (points[:, 0] > width - 5) | (points[:, 1] > height - 5)
        )  # fmt: skip
        peak = (turn > 48) & (turn == cv2.dilate(turn[:, None].astype(np.float32),
                              np.ones((25, 1))).ravel())  # fmt: skip
        cut = border | peak
        if cut.any():
            first = int(np.argmax(cut))
            points, cut, border = (np.roll(v, -first, 0) for v in (points, cut, border))
        piece: list[np.ndarray] = []
        for point, is_cut, is_border in zip(points, cut, border, strict=True):
            if is_cut and len(piece) > 14:
                strokes.append(np.array(piece))
            if is_cut:
                piece = [] if is_border else [point]
            else:
                piece.append(point)
        if len(piece) > 14:
            strokes.append(np.array(piece))
    return strokes


def flow_field(gray: np.ndarray, sigma: float) -> tuple[np.ndarray, np.ndarray]:
    """Unit vectors along the local edges and folds (smoothed structure tensor)."""
    blurred = cv2.GaussianBlur(gray, (0, 0), 1.2)
    gx = cv2.Sobel(blurred, cv2.CV_32F, 1, 0)
    gy = cv2.Sobel(blurred, cv2.CV_32F, 0, 1)
    xx, yy, xy = (cv2.GaussianBlur(v, (0, 0), sigma) for v in (gx * gx, gy * gy, gx * gy))
    angle = 0.5 * np.arctan2(2 * xy, xx - yy) + np.pi / 2
    return np.cos(angle), np.sin(angle)


def hatch_strokes(
    tone: np.ndarray, field, spacing: float, length: float, seed: int
) -> list[np.ndarray]:
    """Curved strokes along ``field``, as dense as ``tone`` (0..1) asks for."""
    rng = np.random.default_rng(seed)
    height, width = tone.shape
    fx, fy = field
    taken = np.zeros((height, width), np.uint8)
    ys, xs = np.nonzero(tone > 0.15)
    if len(ys) == 0:
        return []
    order = rng.permutation(len(ys))[: 6 * int(len(ys) / spacing**2) + 1]
    strokes = []
    for i in order:
        x, y = float(xs[i]), float(ys[i])
        strength = tone[ys[i], xs[i]]
        gap = int(round(spacing * (1.7 - strength)))
        if taken[ys[i], xs[i]]:
            continue
        half = []
        for sign in (1.0, -1.0):
            path, px, py = [], x, y
            hx, hy = sign * fx[ys[i], xs[i]], sign * fy[ys[i], xs[i]]
            for _ in range(int(length * (0.6 + 0.6 * rng.random()) / 4)):
                ix, iy = int(px), int(py)
                if not (0 <= ix < width and 0 <= iy < height) or tone[iy, ix] < 0.1:
                    break
                dx, dy = fx[iy, ix], fy[iy, ix]
                if dx * hx + dy * hy < 0:
                    dx, dy = -dx, -dy
                hx, hy = 0.7 * hx + 0.3 * dx, 0.7 * hy + 0.3 * dy
                px, py = px + 2 * hx, py + 2 * hy
                path.append((px, py))
            half.append(path)
        path = half[1][::-1] + [(x, y)] + half[0]
        if len(path) < 5:
            continue
        points = np.array(path, np.float32)
        cv2.polylines(taken, [points.astype(np.int32)[:, None]], False, 1, max(gap, 1))
        strokes.append(points)
    return strokes


def zoom_crop(image: np.ndarray, region: Region, size: int = 640):
    height, width = image.shape[:2]
    x, y, r = region
    x0, y0, x1, y1 = (
        int(max(x - r, 0)), int(max(y - r, 0)), int(min(x + r, width)), int(min(y + r, height)),
    )  # fmt: skip
    if min(x1 - x0, y1 - y0) < 24:
        return None
    crop = image[y0:y1, x0:x1]
    k = size / max(crop.shape[:2])
    dims = tuple(int(round(v * k / 4)) * 4 for v in crop.shape[1::-1])
    return cv2.resize(crop, dims, interpolation=cv2.INTER_CUBIC), (x0, y0), (
        dims[0] / (x1 - x0), dims[1] / (y1 - y0),
    )  # fmt: skip


# One performer, one costume: what each material looks like on camera (BGR) and how it is
# painted. A fixed palette keeps colours identical in every frame and clip.
MATERIALS = {
    "sweater": ((88, 92, 12), (112, 112, 22)),
    "trousers": ((140, 165, 190), (150, 188, 216)),
    "skin": ((92, 116, 168), (138, 174, 226)),
    "dark": ((42, 42, 48), (50, 54, 66)),
}


def _lab(bgr) -> np.ndarray:
    pixel = np.array([[bgr]], np.uint8)
    return cv2.cvtColor(pixel, cv2.COLOR_BGR2LAB)[0, 0].astype(np.float32)


def cel_colour(bgr: np.ndarray, solid: np.ndarray, skin_zone: np.ndarray):
    """Flat materials with one hard shadow each. Returns BGR float, the shadow map (0..1) and the
    dark-material map.

    ``skin_zone`` (0..1) marks head and hands, where trousers are impossible.
    """
    lab = cv2.cvtColor(cv2.bilateralFilter(bgr, 9, 35, 9), cv2.COLOR_BGR2LAB).astype(np.float32)
    weight = np.array([0.35, 1.3, 1.0], np.float32)
    cost = []
    for name, (seen, _) in MATERIALS.items():
        d = np.linalg.norm((lab - _lab(seen)) * weight, axis=-1)
        if name == "dark":
            # A dark green is a fold of the sweater, not hair or shoe leather.
            d = d + 0.35 * np.clip(lab[..., 0] - 62, 0, None)
            d = d + 9 * np.clip(124.5 - lab[..., 1], 0, None)
        if name == "trousers":
            d = d + 60 * skin_zone
        if name == "skin":
            d = d + 14 * (1 - skin_zone)
        cost.append(cv2.GaussianBlur(d, (0, 0), 2.0))
    label = cv2.medianBlur(np.stack(cost, -1).argmin(-1).astype(np.uint8), 9)
    for k in range(len(MATERIALS)):
        part = ((label == k) & (solid > 0)).astype(np.uint8)
        count, regions, stats, _ = cv2.connectedComponentsWithStats(part)
        for r in range(1, count):
            if stats[r, cv2.CC_STAT_AREA] < 320:
                area = regions == r
                ring = cv2.dilate(area.astype(np.uint8), np.ones((5, 5))).astype(bool) & ~area
                ring &= solid > 0
                if ring.any():
                    label[area] = np.bincount(label[ring]).argmax()
    base = np.zeros_like(lab)
    shadow = np.zeros(label.shape, np.float32)
    light = cv2.GaussianBlur(lab[..., 0], (0, 0), 3.5)
    for k, (_, painted) in enumerate(MATERIALS.values()):
        area = (label == k) & (solid > 0)
        if not area.any():
            continue
        middle = float(np.median(light[area]))
        spread = max(float(light[area].std()), 4.0)
        base[area] = _lab(painted)
        shadow[area] = np.clip((middle - 0.5 * spread - light[area]) / (0.9 * spread), 0, 1)
        base[area & (light > middle + 1.2 * spread), 0] += 9
    hard = cv2.GaussianBlur((shadow > 0.15).astype(np.float32), (0, 0), 2.2) > 0.5
    base[hard, 0] = np.clip(base[hard, 0] * 0.8, 8, 255)
    flat = cv2.cvtColor(np.clip(base, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)
    leather = (label == list(MATERIALS).index("dark")) & (solid > 0)
    return flat.astype(np.float32), shadow, leather.astype(np.float32)


def illustrate(
    bgr: np.ndarray,
    mask: np.ndarray,
    regions: list[Region] | None,
    draw: Callable[[np.ndarray], np.ndarray],
    seed: int = 0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Line coverage, colour (BGR float) and silhouette; ``regions[0]`` is the head."""
    height, width = mask.shape
    shape = (height, width)
    regions = regions or []
    hands, zone = np.zeros(shape, np.uint8), np.zeros(shape, np.float32)
    for n, (x, y, r) in enumerate(regions):
        if n:
            cv2.circle(hands, (int(x), int(y)), int(0.8 * r), 1, -1)
        cv2.circle(zone, (int(x), int(y)), int(r), 0.12 if n else 1.0, -1)
    solid = refine_mask(bgr, mask, hands)
    inside = cv2.distanceTransform(solid.astype(np.uint8), cv2.DIST_L2, 5)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    flat, shadow, leather = cel_colour(bgr, solid, cv2.GaussianBlur(zone, (0, 0), 6))

    special = np.zeros(shape, np.float32)
    for x, y, r in regions:
        cv2.circle(special, (int(x), int(y)), int(0.82 * r), 1.0, -1)

    # Contour: heavier where the body is in shadow or faces down, as an inker weights it.
    outline = contour_strokes(solid)
    thick = paint(outline, shape, StrokeStyle(width=6.2, wobble=0.35, overshoot=2), seed)
    thin = paint(outline, shape, StrokeStyle(width=3.6, wobble=0.35, overshoot=2), seed)
    below = np.clip(cv2.Sobel(cv2.GaussianBlur(solid, (0, 0), 4), cv2.CV_32F, 0, 1) * -8, 0, 1)
    weight = cv2.GaussianBlur(np.maximum(below, shadow), (0, 0), 5) * (1 - special)
    weight = np.clip(weight * 1.6, 0, 1)
    contour = thin * (1 - weight) + thick * weight
    delicate = paint(outline, shape, StrokeStyle(width=2.8, wobble=0.15, overshoot=1), seed)
    contour = contour * (1 - special) + delicate * special

    # Folds inside the body.
    small = cv2.resize(bgr, (768, int(round(768 * height / width / 4)) * 4), interpolation=3)
    line = cv2.resize(draw(small), (width, height), interpolation=cv2.INTER_CUBIC)
    body = line.copy()
    body[(inside < 9) | (special > 0)] = 255
    fold_style = StrokeStyle(threshold=168, min_length=30, smooth=4.5, width=3.6, wobble=0.35)
    folds = paint(extract(body, fold_style), shape, fold_style, seed + 1)

    # Hatching follows the form in cloth shadows; strands fill hair, beard and other darks.
    field = flow_field(gray, 7.0)
    cloth = cv2.GaussianBlur(shadow, (0, 0), 3) * (inside > 6) * (1 - special)
    hatch_style = StrokeStyle(width=2.3, wobble=0.25, overshoot=1)
    hatching = 0.7 * paint(hatch_strokes(cloth, field, 8.0, 46, seed), shape, hatch_style, seed)

    leather = cv2.GaussianBlur(leather, (0, 0), 2) * (inside > 4) * (1 - special)
    dark_lines = paint(hatch_strokes(leather, field, 6.0, 40, seed + 2), shape, hatch_style, seed)
    hatching = np.maximum(hatching, 0.8 * dark_lines)

    fine = np.zeros(shape, np.float32)
    for n, region in enumerate(regions):
        zoomed = zoom_crop(bgr, region)
        if zoomed is None:
            continue
        crop, (x0, y0), (kx, ky) = zoomed
        sharp = cv2.GaussianBlur(crop, (0, 0), 3.0)
        sharp = np.clip(1.7 * crop.astype(np.float32) - 0.7 * sharp, 0, 255).astype(np.uint8)
        local = cv2.resize(draw(cv2.resize(sharp, None, fx=0.65, fy=0.65)), crop.shape[1::-1])
        ch, cw = crop.shape[:2]
        w, h = int(round(cw / kx)), int(round(ch / ky))
        window = cv2.resize(solid[y0 : y0 + h, x0 : x0 + w], (cw, ch), interpolation=1)
        depth = cv2.distanceTransform((window > 0.5).astype(np.uint8), cv2.DIST_L2, 5)
        local[depth < 10] = 255
        face = n == 0
        style = StrokeStyle(
            threshold=214 if face else 190, min_length=20 if face else 30, smooth=2.4,
            width=5.0 if face else 4.8, wobble=0.4, overshoot=2,
        )  # fmt: skip
        ink = paint(extract(local, style), (ch, cw), style, seed + n, supersample=1)
        if face:
            lum = cv2.GaussianBlur(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), (0, 0), 2.5)
            around = cv2.GaussianBlur(lum.astype(np.float32), (0, 0), 26)
            skin = float(np.percentile(lum[window > 0.5], 70)) if (window > 0.5).any() else 120
            hue = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB).astype(np.float32)[..., 1] - 128
            notcloth = cv2.GaussianBlur((hue > -5).astype(np.float32), (0, 0), 4) > 0.5
            dark = np.clip((0.66 * skin - lum) / (0.3 * skin), 0, 1) * (depth > 5) * notcloth
            strands = hatch_strokes(dark, flow_field(lum.astype(np.float32), 5.0), 8.0, 60, seed)
            hair = paint(
                strands, (ch, cw), StrokeStyle(width=4.4, wobble=0.5, overshoot=3), seed, 1
            )
            # Eyes, brows, nostrils and the mouth line: solid darks against their surroundings.
            spot = ((around - lum) > 0.13 * skin) & (lum < 0.58 * skin) & (depth > 8)
            spot = cv2.morphologyEx(
                (spot & notcloth).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3))
            )
            solid_dark = cv2.GaussianBlur(spot.astype(np.float32), (0, 0), 1.6)
            solid_dark = np.clip((solid_dark - 0.35) * 4, 0, 1)
            ink = np.maximum.reduce([ink, 0.85 * hair, 0.92 * solid_dark])
        yy, xx = np.mgrid[0:ch, 0:cw]
        x, y, r = (region[0] - x0) * kx, (region[1] - y0) * ky, region[2] * kx
        ink *= np.clip((r - np.hypot(xx - x, yy - y)) / (0.15 * r), 0, 1)
        patch = cv2.resize(ink, (w, h), interpolation=cv2.INTER_AREA)
        fine[y0 : y0 + h, x0 : x0 + w] = np.maximum(fine[y0 : y0 + h, x0 : x0 + w], patch)

    lines = np.maximum.reduce([contour, 0.95 * folds, hatching, 0.97 * fine])
    return np.clip(lines, 0, 1), flat, solid
