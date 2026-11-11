"""Motion plan, schema version 1.

One schema serves every producer: scenario labels (training), measured event timings
(dataset windows), the English instruction interpreter (LLM) and the user. The product stores
the approved plan in ``animation_job.plan`` with ``plan_schema_version = 1``.

A plan is an ordered list of at most three events, one per body region. ``span`` optionally
gives when an event happens as fractions of the generated clip (0 = first frame, 1 = last
frame); its length expresses speed. Without spans the timing is rendered from the order alone
(see :mod:`.progress`). This module checks only structure; semantic rules with user-facing
reasons live in :mod:`.validator`.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .vocabulary import Region

SCHEMA_VERSION = 1
MAX_EVENTS = 3
# Generation window: 16 frames sampled every 3rd frame of 15 FPS footage (effective 5 FPS).
WINDOW_FRAMES = 16
# Events shorter than three effective frames are excluded from the dataset and rejected in plans.
MIN_EVENT_FRAMES = 3
MIN_SPAN = (MIN_EVENT_FRAMES - 1) / (WINDOW_FRAMES - 1)


class PlanSource(StrEnum):
    SCENARIO = "scenario"  # order from the scenario catalog, no timing
    MEASURED = "measured"  # order and spans measured on a recorded window
    LLM = "llm"  # proposed by the instruction interpreter, awaiting approval
    USER = "user"  # chosen or edited by the user
    CONTROL = "control"  # deliberately empty, reversed or mismatched plan for ablations


class PlanEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    order: int = Field(ge=1, le=MAX_EVENTS, description="1-based position in the sequence.")
    action: str = Field(min_length=1, description="Action id from the controlled vocabulary.")
    region: Region
    span: tuple[float, float] | None = Field(
        default=None,
        description="Start and end of the event as fractions of the clip, 0 <= start < end <= 1.",
    )


class MotionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = SCHEMA_VERSION
    source: PlanSource
    events: tuple[PlanEvent, ...] = Field(default=(), max_length=MAX_EVENTS)

    @property
    def action_order(self) -> tuple[str, ...]:
        return tuple(event.action for event in sorted(self.events, key=lambda e: e.order))
