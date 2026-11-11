"""Rule-based motion plan validator.

Accepts a plan or rejects it with stable reason codes and English messages that can be shown
to the user (FR-05). The same rules guard dataset labels, so a plan that the product would
refuse can never appear as a training target.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from .schema import MIN_SPAN, MotionPlan
from .vocabulary import ACTIONS


class IssueCode(StrEnum):
    EMPTY_PLAN = "empty_plan"
    UNKNOWN_ACTION = "unknown_action"
    REGION_MISMATCH = "region_mismatch"
    ORDER_SEQUENCE = "order_sequence"
    DUPLICATE_REGION = "duplicate_region"
    CONFLICTING_ACTIONS = "conflicting_actions"
    PARTIAL_SPANS = "partial_spans"
    SPAN_INVALID = "span_invalid"
    SPAN_TOO_SHORT = "span_too_short"
    SPAN_ORDER = "span_order"


@dataclass(frozen=True)
class Issue:
    code: IssueCode
    message: str
    event_index: int | None = None


def validate_plan(plan: MotionPlan, *, require_events: bool = True) -> list[Issue]:
    """Return every rule violation; an empty list means the plan is valid.

    ``require_events=False`` admits the empty plan, which is used only as an ablation control.
    """
    issues: list[Issue] = []
    events = plan.events

    if not events:
        if require_events:
            issues.append(Issue(IssueCode.EMPTY_PLAN, "The plan does not contain any motion."))
        return issues

    if [event.order for event in events] != list(range(1, len(events) + 1)):
        issues.append(
            Issue(
                IssueCode.ORDER_SEQUENCE,
                "Events must be listed in order and numbered 1, 2, 3 without gaps or ties.",
            )
        )

    seen_regions: dict[str, int] = {}
    for index, event in enumerate(events):
        action = ACTIONS.get(event.action)
        if action is None:
            issues.append(
                Issue(
                    IssueCode.UNKNOWN_ACTION,
                    f"'{event.action}' is not a motion this model was trained on.",
                    index,
                )
            )
            continue
        if action.region != event.region:
            issues.append(
                Issue(
                    IssueCode.REGION_MISMATCH,
                    f"'{event.action}' belongs to the {action.region} region, not {event.region}.",
                    index,
                )
            )
        if event.region in seen_regions:
            issues.append(
                Issue(
                    IssueCode.DUPLICATE_REGION,
                    f"Only one {event.region} motion is allowed per plan.",
                    index,
                )
            )
        seen_regions.setdefault(event.region, index)

    actions = {event.action for event in events}
    for index, event in enumerate(events):
        action = ACTIONS.get(event.action)
        if action and action.conflicts_with & actions:
            other = sorted(action.conflicts_with & actions)[0]
            if event.action < other:  # report each conflicting pair once
                issues.append(
                    Issue(
                        IssueCode.CONFLICTING_ACTIONS,
                        f"'{event.action}' and '{other}' cannot be held at the same time.",
                        index,
                    )
                )

    issues.extend(_span_issues(plan))
    return issues


def _span_issues(plan: MotionPlan) -> list[Issue]:
    spans = [event.span for event in plan.events]
    if all(span is None for span in spans):
        return []
    if any(span is None for span in spans):
        return [Issue(IssueCode.PARTIAL_SPANS, "Give timing for every event or for none.")]

    issues: list[Issue] = []
    for index, (start, end) in enumerate(spans):  # type: ignore[misc]
        if not 0.0 <= start < end <= 1.0:
            issues.append(
                Issue(IssueCode.SPAN_INVALID, "Event timing must lie within the clip.", index)
            )
        elif end - start < MIN_SPAN - 1e-9:
            issues.append(
                Issue(
                    IssueCode.SPAN_TOO_SHORT,
                    "An event is too fast to be visible in a 16-frame clip.",
                    index,
                )
            )
    starts = [span[0] for span in spans]  # type: ignore[index]
    if any(later <= earlier for earlier, later in zip(starts, starts[1:], strict=False)):
        issues.append(
            Issue(
                IssueCode.SPAN_ORDER,
                "Each event must start after the previous one; simultaneous starts are not "
                "supported.",
            )
        )
    return issues
