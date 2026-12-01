"""XDoG line extraction and flow-guided stabilisation on rendered puppet frames."""

from __future__ import annotations

import numpy as np
import pytest

from language_guided_drawing_inbetweening.data.config import load_pipeline_config
from language_guided_drawing_inbetweening.preprocessing.synthetic import render_frame
from language_guided_drawing_inbetweening.stylization.temporal import (
    FarnebackFlow,
    flicker_score,
    make_flow,
    stabilize,
    warp,
)
from language_guided_drawing_inbetweening.stylization.xdog import ink_ratio, to_gray01, xdog

CONFIG = load_pipeline_config().lineart


def _frames(count: int = 8, noise: float = 0.0, seed: int = 0):
    rng = np.random.default_rng(seed)
    grays = []
    for i in range(count):
        amount = i / max(count - 1, 1)
        state = {"walk_forward": amount, "arms_forward": amount}
        gray = to_gray01(render_frame(state, 512, 320))
        grays.append(np.clip(gray + rng.normal(0, noise, gray.shape), 0, 1).astype(np.float32))
    return grays


def test_xdog_draws_dark_lines_on_white_paper():
    gray = _frames(1)[0]
    lines = xdog(gray, CONFIG)
    assert lines.dtype == np.uint8 and lines.shape == gray.shape
    assert 0.003 < ink_ratio(lines) < 0.25  # neither empty nor flooded
    assert np.median(lines) == 255
    # Lines sit on the puppet's outline, not in flat background.
    assert lines[5:40, 300:500].min() > 200


def test_xdog_is_empty_on_a_flat_image_and_rejects_colour_input():
    flat = np.full((320, 512), 0.5, np.float32)
    assert ink_ratio(xdog(flat, CONFIG)) == 0.0
    with pytest.raises(ValueError):
        xdog(np.zeros((320, 512, 3), np.float32), CONFIG)


def test_higher_epsilon_keeps_fewer_lines():
    gray = _frames(1)[0]
    loose = ink_ratio(xdog(gray, CONFIG.model_copy(update={"epsilon": -0.05})))
    strict = ink_ratio(xdog(gray, CONFIG.model_copy(update={"epsilon": 0.2})))
    assert strict > loose  # epsilon is the paper threshold: raising it darkens more pixels


def test_warp_moves_content_along_the_flow():
    image = np.zeros((40, 60), np.float32)
    image[10:20, 30:40] = 1.0
    flow = np.zeros((40, 60, 2), np.float32)
    flow[..., 0] = 5.0  # reference pixel x looks at target pixel x + 5
    moved = warp(image, flow)
    assert moved[15, 27] == 1.0 and moved[15, 37] == 0.0


def test_stabilisation_reduces_flicker_on_noisy_footage():
    grays = _frames(8, noise=0.04, seed=1)
    clean = _frames(8)
    flow = FarnebackFlow()
    raw = [xdog(gray, CONFIG) for gray in grays]
    steady = stabilize(raw, clean, flow, CONFIG.temporal)
    assert len(steady) == len(raw) and steady[0].tolist() == raw[0].tolist()
    before = flicker_score(raw, clean, flow)
    after = flicker_score(steady, clean, flow)
    assert after < before * 0.85


def test_stabilisation_does_not_smear_motion():
    """With clean input the stabilised frames must stay close to the per-frame drawings."""
    grays = _frames(8)
    raw = [xdog(gray, CONFIG) for gray in grays]
    steady = stabilize(raw, grays, FarnebackFlow(), CONFIG.temporal)
    pairs = zip(raw, steady, strict=True)
    drift = np.mean([np.abs(a.astype(float) - b.astype(float)).mean() for a, b in pairs])
    assert drift < 4.0  # out of 255


def test_flow_factory():
    assert make_flow("none") is None
    assert isinstance(make_flow("farneback"), FarnebackFlow)
    with pytest.raises(ValueError):
        make_flow("magic")
    with pytest.raises(ValueError):
        stabilize([np.zeros((8, 8), np.uint8)], [], FarnebackFlow(), CONFIG.temporal)
