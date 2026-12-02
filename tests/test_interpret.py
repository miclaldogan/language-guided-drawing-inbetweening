from __future__ import annotations

import pytest

from language_guided_drawing_inbetweening.plan import interpret, validate_plan


@pytest.mark.parametrize(
    ("text", "actions"),
    [
        ("Walk forward, then bow.", ["walk_forward", "bow"]),
        ("Bow after you walk forward.", ["walk_forward", "bow"]),
        ("Before the bow, look up.", ["look_up", "bow"]),
        ("Look up before bowing.", ["look_up", "bow"]),
        ("First raise both arms, then hop forward.", ["arms_up", "hop_forward"]),
        ("Step back, the head drops, and arms reach forward", None),
        ("She points ahead and after that steps up onto the box.", ["point_ahead", "step_up"]),
    ],
)
def test_order_is_read(text, actions):
    result = interpret(text)
    got = [e.action for e in result.plan.events]
    assert got == (actions or ["step_back", "head_down", "arms_forward"])
    assert validate_plan(result.plan) == []


def test_unknown_and_negated_and_long_instructions_are_refused_with_a_reason():
    assert interpret("Fly to the moon.").plan is None
    assert "negation" in interpret("Do not bow.").reason
    long = interpret("Walk forward, bow, look up, raise the arms.")
    assert long.plan is None and "at most 3" in long.reason


def test_unread_parts_are_reported():
    result = interpret("Walk forward and whistle, then bow.")
    assert result.unread == ["whistle"]
