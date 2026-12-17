from __future__ import annotations

import json

import pytest

from language_guided_drawing_inbetweening.data.catalog import REPO_ROOT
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
        ("Before bowing, he walks in and raises both arms.", ["walk_forward", "arms_up", "bow"]),
        (
            "He raises his arms after stepping up and looking down.",
            ["step_up", "head_down", "arms_up"],
        ),
        ("She points ahead, but first she looks up.", ["look_up", "point_ahead"]),
        ("Leap forward, and after you land, crouch down.", ["hop_forward", "crouch"]),
        ("Marched forwrad, then let his head drop.", ["walk_forward", "head_down"]),
        (
            "Take two steps back, then walk without raising your arms.",
            ["step_back", "walk_forward"],
        ),
        ("Squat first, then point at it still squatting.", ["crouch", "point_ahead"]),
        ("Raise both arms above your head.", ["arms_up"]),
        ("Stretch your right arm toward it.", ["point_ahead"]),
        ("She points ahead and after that steps up onto the box.", ["point_ahead", "step_up"]),
    ],
)
def test_order_is_read(text, actions):
    result = interpret(text)
    got = [e.action for e in result.plan.events]
    assert got == (actions or ["step_back", "head_down", "arms_forward"])


def test_a_read_plan_is_valid_unless_it_moves_one_region_twice():
    assert validate_plan(interpret("Walk forward, then bow.").plan) == []
    assert validate_plan(interpret("Step back, then walk forward.").plan)


def test_the_blind_sentences_stay_above_the_target():
    """The proposal asks for 80 %; docs/experiments/FINAL_EVALUATION.md has the measurement."""
    items = json.loads((REPO_ROOT / "configs/data/language_eval.v1.json").read_text("utf-8"))
    read = [interpret(i["text"]).plan for i in items]
    right = sum(
        (plan and [e.action for e in plan.events]) == i["actions"]
        for i, plan in zip(items, read, strict=True)
    )
    assert right / len(items) >= 0.9


def test_unknown_and_negated_and_long_instructions_are_refused_with_a_reason():
    assert interpret("Fly to the moon.").plan is None
    assert "negation" in interpret("Do not bow.").reason
    long = interpret("Walk forward, bow, look up, raise the arms.")
    assert long.plan is None and "at most 3" in long.reason


def test_unread_parts_are_reported():
    result = interpret("Walk forward and whistle, then bow.")
    assert result.unread == ["whistle"]
