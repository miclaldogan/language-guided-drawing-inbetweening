import numpy as np
import pytest

from language_guided_drawing_inbetweening.stylization.presets import (
    STYLE_IDS,
    Stylizer,
    stylize,
    watermark,
)


def _picture(seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    image = np.full((180, 320, 3), 200, np.uint8)
    image[40:150, 120:200] = (40, 40, 200)  # a red figure
    image[20:60, 140:180] = (90, 140, 200)
    return np.clip(image + rng.normal(0, 4, image.shape), 0, 255).astype(np.uint8)


@pytest.mark.parametrize("style", STYLE_IDS)
def test_every_style_keeps_size_and_type(style):
    out = stylize(_picture(), style)
    assert out.shape == (180, 320, 3) and out.dtype == np.uint8


@pytest.mark.parametrize("style", STYLE_IDS)
def test_styles_are_deterministic(style):
    assert np.array_equal(stylize(_picture(), style), stylize(_picture(), style))


def test_a_clip_keeps_the_palette_of_its_first_frame():
    styler = Stylizer("gouache")
    first, second = styler.apply([_picture(0), _picture(1)])
    colours = lambda im: {tuple(c) for c in im.reshape(-1, 3)[::97]}  # noqa: E731
    assert len(colours(first) | colours(second)) < 3 * len(colours(first))


def test_unknown_style_is_refused():
    with pytest.raises(ValueError):
        Stylizer("oil")


def test_watermark_changes_only_a_corner():
    image = _picture()
    marked = watermark(image)
    assert np.array_equal(marked[:90, :160], image[:90, :160])
    assert not np.array_equal(marked, image)
