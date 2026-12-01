"""Scenario catalog model, loader and design-consistency checks."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..plan import (
    ACTIONS,
    MIN_EVENT_FRAMES,
    WINDOW_FRAMES,
    MotionPlan,
    PlanEvent,
    PlanSource,
    validate_plan,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CATALOG_PATH = REPO_ROOT / "configs" / "data" / "scenarios.v1.yaml"

PAIR_ID = re.compile(r"^PR\d{2}$")
SCENARIO_ID = re.compile(r"^PR\d{2}-[AB]$")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Text(_Model):
    en: str = Field(min_length=1)
    tr: str = Field(min_length=1)


class SexCounts(_Model):
    female: int = Field(ge=0)
    male: int = Field(ge=0)


class SplitCounts(_Model):
    train: int = Field(ge=1)
    val: int = Field(ge=1)
    test: int = Field(ge=1)


class Design(_Model):
    participants: int = Field(ge=1)
    participants_by_sex: SexCounts
    takes_per_scenario: int = Field(ge=1)
    reps_per_take: int = Field(ge=1)
    split_participants: SplitCounts
    held_out_pairs: tuple[str, ...]

    @model_validator(mode="after")
    def _counts_add_up(self) -> Design:
        by_sex = self.participants_by_sex
        if by_sex.female + by_sex.male != self.participants:
            raise ValueError("participants_by_sex must add up to participants")
        split = self.split_participants
        if split.train + split.val + split.test != self.participants:
            raise ValueError("split_participants must add up to participants")
        return self


class Target(_Model):
    id: str
    en: str
    tr: str


class Recording(_Model):
    camera: str
    resolution: tuple[int, int]
    fps: int = Field(gt=0)
    clip_seconds: float = Field(gt=0)
    tempo_bpm: int = Field(gt=0)
    framing_en: str
    framing_tr: str
    targets: tuple[Target, ...]
    rep_timeline_tr: str
    rep_timeline_en: str


class Processing(_Model):
    sample_fps: int = Field(gt=0)
    frame_step: int = Field(gt=0)
    window_frames: int
    width: int
    height: int
    min_event_frames: int

    @model_validator(mode="after")
    def _matches_plan_constants(self) -> Processing:
        if self.window_frames != WINDOW_FRAMES or self.min_event_frames != MIN_EVENT_FRAMES:
            raise ValueError("processing must match the plan schema constants")
        return self


class Variant(_Model):
    id: str = Field(pattern=SCENARIO_ID.pattern)
    order: tuple[str, ...] = Field(min_length=2)
    instruction_en: str = Field(min_length=1)
    paraphrases_en: tuple[str, ...] = Field(min_length=2)
    direction_tr: str = Field(min_length=1)

    def plan(self) -> MotionPlan:
        """The catalog label as a schema-v1 plan (order only, no timing)."""
        return MotionPlan(
            source=PlanSource.SCENARIO,
            events=tuple(
                PlanEvent(order=i, action=action, region=ACTIONS[action].region)
                for i, action in enumerate(self.order, start=1)
            ),
        )


class Pair(_Model):
    id: str = Field(pattern=PAIR_ID.pattern)
    title: Text
    story_en: str
    story_tr: str
    held_out: bool
    end_state: Text
    variants: tuple[Variant, Variant]

    @model_validator(mode="after")
    def _is_a_true_order_pair(self) -> Pair:
        a, b = self.variants
        if (a.id, b.id) != (f"{self.id}-A", f"{self.id}-B"):
            raise ValueError(f"{self.id}: variants must be {self.id}-A and {self.id}-B")
        unknown = [action for action in a.order + b.order if action not in ACTIONS]
        if unknown:
            raise ValueError(f"{self.id}: unknown actions {unknown}")
        if sorted(a.order) != sorted(b.order):
            raise ValueError(f"{self.id}: both variants must use the same actions")
        if a.order == b.order:
            raise ValueError(f"{self.id}: variants must differ in order")
        for variant in self.variants:
            issues = validate_plan(variant.plan())
            if issues:
                raise ValueError(f"{variant.id}: {[issue.message for issue in issues]}")
        return self


class Catalog(_Model):
    version: Literal[1]
    design: Design
    recording: Recording
    processing: Processing
    neutral_pose: Text
    pairs: tuple[Pair, ...]

    @model_validator(mode="after")
    def _design_is_consistent(self) -> Catalog:
        ids = [pair.id for pair in self.pairs]
        if len(set(ids)) != len(ids):
            raise ValueError("pair ids must be unique")
        flagged = {pair.id for pair in self.pairs if pair.held_out}
        if flagged != set(self.design.held_out_pairs):
            raise ValueError("held_out flags must match design.held_out_pairs")
        trained = {a for pair in self.training_pairs for v in pair.variants for a in v.order}
        for pair in self.pairs:
            if pair.held_out:
                unseen = set(pair.variants[0].order) - trained
                if unseen:
                    raise ValueError(f"held-out {pair.id} uses untrained actions {sorted(unseen)}")
        return self

    @property
    def training_pairs(self) -> tuple[Pair, ...]:
        return tuple(pair for pair in self.pairs if not pair.held_out)

    @property
    def variants(self) -> tuple[Variant, ...]:
        return tuple(variant for pair in self.pairs for variant in pair.variants)

    def variant(self, scenario_id: str) -> Variant:
        for variant in self.variants:
            if variant.id == scenario_id:
                return variant
        raise KeyError(scenario_id)

    @property
    def planned_clips(self) -> int:
        return len(self.variants) * self.design.participants * self.design.takes_per_scenario

    @property
    def planned_windows(self) -> int:
        return self.planned_clips * self.design.reps_per_take


def load_catalog(path: Path | str = DEFAULT_CATALOG_PATH) -> Catalog:
    with open(path, encoding="utf-8") as handle:
        return Catalog.model_validate(yaml.safe_load(handle))
