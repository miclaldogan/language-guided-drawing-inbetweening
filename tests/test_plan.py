import pytest
from pydantic import ValidationError

from language_guided_drawing_inbetweening.plan import (
    MIN_SPAN,
    REGION_ORDER,
    IssueCode,
    MotionPlan,
    PlanEvent,
    PlanSource,
    Region,
    render_progress,
    validate_plan,
)


def plan(*events, source=PlanSource.USER):
    return MotionPlan(source=source, events=tuple(events))


def ev(order, action, region, span=None):
    return PlanEvent(order=order, action=action, region=region, span=span)


def codes(p, **kwargs):
    return {issue.code for issue in validate_plan(p, **kwargs)}


EYE_LEAD = plan(ev(1, "gaze_left", Region.GAZE), ev(2, "head_turn_left", Region.HEAD))


def test_valid_plan_has_no_issues():
    assert validate_plan(EYE_LEAD) == []
    assert EYE_LEAD.action_order == ("gaze_left", "head_turn_left")


def test_empty_plan_rejected_for_users_but_allowed_as_control():
    assert codes(plan()) == {IssueCode.EMPTY_PLAN}
    assert codes(plan(source=PlanSource.CONTROL), require_events=False) == set()


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        ([ev(1, "gaze_right", Region.GAZE)], IssueCode.UNKNOWN_ACTION),
        ([ev(1, "smile", Region.HEAD)], IssueCode.REGION_MISMATCH),
        (
            [ev(1, "head_turn_left", Region.HEAD), ev(2, "head_turn_right", Region.HEAD)],
            IssueCode.DUPLICATE_REGION,
        ),
        (
            [ev(2, "smile", Region.EXPRESSION), ev(1, "head_turn_left", Region.HEAD)],
            IssueCode.ORDER_SEQUENCE,
        ),
        (
            [ev(1, "surprise", Region.EXPRESSION), ev(2, "eyes_close", Region.EYELIDS)],
            IssueCode.CONFLICTING_ACTIONS,
        ),
    ],
)
def test_semantic_rules(events, expected):
    assert expected in codes(plan(*events))


def test_conflict_reported_once():
    p = plan(ev(1, "surprise", Region.EXPRESSION), ev(2, "eyes_close", Region.EYELIDS))
    found = [i for i in validate_plan(p) if i.code is IssueCode.CONFLICTING_ACTIONS]
    assert len(found) == 1


@pytest.mark.parametrize(
    ("spans", "expected"),
    [
        ([(0.1, 0.5), None], IssueCode.PARTIAL_SPANS),
        ([(0.1, 0.5), (0.6, 1.2)], IssueCode.SPAN_INVALID),
        ([(0.1, 0.5), (0.6, 0.6 + MIN_SPAN / 2)], IssueCode.SPAN_TOO_SHORT),
        ([(0.3, 0.6), (0.3, 0.8)], IssueCode.SPAN_ORDER),
    ],
)
def test_span_rules(spans, expected):
    p = plan(
        ev(1, "gaze_left", Region.GAZE, spans[0]),
        ev(2, "head_turn_left", Region.HEAD, spans[1]),
    )
    assert expected in codes(p)


def test_overlapping_spans_with_ordered_starts_are_allowed():
    p = plan(
        ev(1, "gaze_left", Region.GAZE, (0.1, 0.5)),
        ev(2, "head_turn_left", Region.HEAD, (0.4, 0.9)),
    )
    assert validate_plan(p) == []


def test_schema_rejects_extra_fields_and_too_many_events():
    with pytest.raises(ValidationError):
        MotionPlan.model_validate({"source": "user", "events": [], "speed": "fast"})
    with pytest.raises(ValidationError):
        plan(*[ev(1, "smile", Region.EXPRESSION)] * 4)


def test_progress_curves_follow_order_and_reach_end_state():
    curves = render_progress(EYE_LEAD)
    assert list(curves) == list(REGION_ORDER)
    gaze, head = curves[Region.GAZE], curves[Region.HEAD]
    assert gaze[0] == head[0] == 0.0 and gaze[-1] == head[-1] == 1.0
    first_move = lambda c: next(i for i, v in enumerate(c) if v > 0)  # noqa: E731
    assert first_move(gaze) < first_move(head)
    assert all(b >= a for a, b in zip(gaze, gaze[1:], strict=False))
    assert curves[Region.TORSO] == [0.0] * 16


def test_progress_uses_measured_spans():
    p = plan(
        ev(1, "smile", Region.EXPRESSION, (0.0, 0.2)),
        ev(2, "right_hand_raise", Region.RIGHT_ARM, (0.6, 1.0)),
        source=PlanSource.MEASURED,
    )
    curves = render_progress(p, num_frames=11)
    assert curves[Region.EXPRESSION][2] == 1.0
    assert curves[Region.RIGHT_ARM][6] == 0.0
