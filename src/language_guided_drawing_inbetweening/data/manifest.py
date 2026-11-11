"""Dataset manifest records: participants, recorded clips, training windows, frozen split.

Records hold pseudonymous ids only. Names, contact details and consent forms stay in separately
controlled storage; ``consent_ref`` is an opaque pointer into it. Manifests live under the
ignored ``data/`` tree and are never committed.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..plan import WINDOW_FRAMES, MotionPlan, PlanSource
from .catalog import SCENARIO_ID

PARTICIPANT_ID = r"^PT\d{2}$"
CLIP_ID = r"^PT\d{2}_PR\d{2}-[AB]_T\d$"
SHA256 = r"^[0-9a-f]{64}$"
MANIFEST_VERSION = 1


def make_clip_id(participant_id: str, scenario_id: str, take: int) -> str:
    return f"{participant_id}_{scenario_id}_T{take}"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Sex(StrEnum):
    FEMALE = "female"
    MALE = "male"


class Split(StrEnum):
    TRAIN = "train"
    VAL = "val"
    TEST = "test"


class ReviewStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class QualityFlag(StrEnum):
    FACE_NOT_DETECTED = "face_not_detected"
    HAND_OUT_OF_FRAME = "hand_out_of_frame"
    MOTION_BLUR = "motion_blur"
    FRAMING = "framing"
    LIGHTING = "lighting"
    ENDPOINT_UNSTABLE = "endpoint_unstable"
    ORDER_MISMATCH = "order_mismatch"
    EVENT_TOO_SHORT = "event_too_short"
    SIMULTANEOUS_EVENTS = "simultaneous_events"
    WRONG_ACTION = "wrong_action"
    MIRRORED = "mirrored"
    BYSTANDER = "bystander"
    LINEART_FLICKER = "lineart_flicker"
    NEAR_DUPLICATE = "near_duplicate"
    OTHER = "other"


class Participant(_Model):
    """Restricted registry row; sex is kept only for balanced splitting and bias reporting."""

    participant_id: str = Field(pattern=PARTICIPANT_ID)
    sex: Sex
    consent_ref: str = Field(min_length=1, description="Opaque pointer to the consent record.")
    consent_scope: tuple[str, ...] = Field(
        min_length=1, description="Uses the participant agreed to, e.g. training, publication."
    )
    withdrawn: bool = False


class ClipRecord(_Model):
    """One recorded video (one participant, one scenario, one take)."""

    manifest_version: Literal[1] = MANIFEST_VERSION
    clip_id: str = Field(pattern=CLIP_ID)
    participant_id: str = Field(pattern=PARTICIPANT_ID)
    scenario_id: str = Field(pattern=SCENARIO_ID.pattern)
    take: int = Field(ge=1, le=9)
    catalog_version: int = Field(ge=1)
    recorded_on: date
    session_id: str = Field(min_length=1)
    device: str = Field(min_length=1, description="Generic device label, no serial numbers.")
    source_path: str = Field(min_length=1, description="Path relative to DATA_ROOT/raw.")
    sha256: str = Field(pattern=SHA256)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    fps_nominal: float = Field(gt=0)
    variable_frame_rate: bool
    duration_s: float = Field(gt=0)
    rotation_deg: Literal[0, 90, 180, 270] = 0
    status: ReviewStatus = ReviewStatus.PENDING
    quality_flags: tuple[QualityFlag, ...] = ()
    rejection_reason: str | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> ClipRecord:
        if self.clip_id != make_clip_id(self.participant_id, self.scenario_id, self.take):
            raise ValueError("clip_id must be '<participant>_<scenario>_T<take>'")
        if (self.status is ReviewStatus.REJECTED) != (self.rejection_reason is not None):
            raise ValueError("rejection_reason is required exactly when status is rejected")
        return self


class WindowRecord(_Model):
    """One 16-frame training/evaluation sample cut from a clip repetition."""

    manifest_version: Literal[1] = MANIFEST_VERSION
    window_id: str = Field(min_length=1)
    clip_id: str = Field(pattern=CLIP_ID)
    rep: int = Field(ge=1, le=9)
    source_timestamps_s: tuple[float, ...] = Field(
        min_length=WINDOW_FRAMES, max_length=WINDOW_FRAMES
    )
    real_frames_dir: str
    line_frames_dir: str
    plan: MotionPlan
    order_matches_scenario: bool
    split: Split
    extract_version: str
    lineart_version: str
    events_version: str
    quality_flags: tuple[QualityFlag, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> WindowRecord:
        if self.window_id != f"{self.clip_id}_R{self.rep}":
            raise ValueError("window_id must be '<clip_id>_R<rep>'")
        stamps = self.source_timestamps_s
        if any(later <= earlier for earlier, later in zip(stamps, stamps[1:], strict=False)):
            raise ValueError("source timestamps must be strictly increasing")
        if self.plan.source is not PlanSource.MEASURED:
            raise ValueError("window plans must be measured plans")
        if any(event.span is None for event in self.plan.events):
            raise ValueError("measured plans must carry spans")
        return self


class SplitManifest(_Model):
    """Frozen person-disjoint split. Freeze before any learned processing or model selection."""

    manifest_version: Literal[1] = MANIFEST_VERSION
    split_version: str = Field(min_length=1)
    catalog_version: int = Field(ge=1)
    seed: int
    created_at: datetime
    participants: dict[Split, tuple[str, ...]]
    held_out_pairs: tuple[str, ...]
    frozen: bool = False
    content_sha256: str | None = Field(default=None, pattern=SHA256)

    @model_validator(mode="after")
    def _person_disjoint(self) -> SplitManifest:
        if set(self.participants) != set(Split):
            raise ValueError("participants must list train, val and test")
        everyone = [pid for group in self.participants.values() for pid in group]
        if len(everyone) != len(set(everyone)):
            raise ValueError("a participant may belong to only one split")
        if self.frozen and self.content_sha256 != self.compute_sha256():
            raise ValueError("frozen split content does not match content_sha256")
        return self

    def compute_sha256(self) -> str:
        payload = self.model_dump(mode="json", exclude={"frozen", "content_sha256"})
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()
