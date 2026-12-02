"""Motion plan vocabulary and validation (FR-04, FR-05).

``/plans/preview`` reads an English sentence with the rule-based interpreter; a language model
may replace it later (decision D-18). Plans chosen in the UI are checked with ``/plans/validate``
using the same validator that guards the training labels.
"""

from __future__ import annotations

from fastapi import APIRouter

from language_guided_drawing_inbetweening.plan import (
    ACTIONS,
    MAX_EVENTS,
    REGION_ORDER,
    SCHEMA_VERSION,
    MotionPlan,
    interpret,
    validate_plan,
)

from ..deps import UserDep
from ..errors import ApiError
from ..schemas import PlanPreview, PlanPreviewRequest, PlanValidation, VocabularyOut

router = APIRouter(prefix="/plans", tags=["plans"])


@router.get("/vocabulary", response_model=VocabularyOut)
def vocabulary(_: UserDep):
    return {
        "schema_version": SCHEMA_VERSION,
        "max_events": MAX_EVENTS,
        "regions": list(REGION_ORDER),
        "actions": [
            {
                "id": action.id,
                "region": action.region,
                "label": action.label_en,
                "end_state": action.end_state_en,
                "conflicts_with": sorted(action.conflicts_with),
            }
            for action in ACTIONS.values()
        ],
    }


@router.post("/validate", response_model=PlanValidation)
def validate(plan: MotionPlan, _: UserDep):
    issues = validate_plan(plan)
    return {
        "valid": not issues,
        "issues": [
            {"code": issue.code, "message": issue.message, "event_index": issue.event_index}
            for issue in issues
        ],
    }


@router.post("/preview", response_model=PlanPreview)
def preview(body: PlanPreviewRequest, _: UserDep):
    """Propose a plan for an English instruction. Nothing is stored until the user approves."""
    result = interpret(body.command_text)
    if result.plan is None:
        raise ApiError(422, "instruction_not_understood", result.reason)
    issues = validate_plan(result.plan)
    if issues:
        raise ApiError(
            422,
            "invalid_plan",
            issues[0].message,
            [{"code": i.code, "message": i.message, "event_index": i.event_index} for i in issues],
        )
    return {"plan": result.plan, "unread": result.unread}
