"""Motion plan vocabulary and validation (FR-04, FR-05).

Turning an English sentence into a plan is the instruction interpreter's job. It is a separate
component (decision D-18) that is not built yet, so ``/plans/preview`` answers 501 until an
interpreter is configured. Plans chosen in the UI are checked with ``/plans/validate`` using
the same rule-based validator that guards the training labels.
"""

from __future__ import annotations

from fastapi import APIRouter

from language_guided_drawing_inbetweening.plan import (
    ACTIONS,
    MAX_EVENTS,
    REGION_ORDER,
    SCHEMA_VERSION,
    MotionPlan,
    validate_plan,
)

from ..deps import UserDep
from ..errors import ApiError
from ..schemas import PlanPreviewRequest, PlanValidation, VocabularyOut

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


@router.post("/preview", status_code=501)
def preview(_: PlanPreviewRequest, __: UserDep):
    raise ApiError(
        501,
        "interpreter_unavailable",
        "Instruction interpretation is not available yet; choose the motions manually.",
    )
