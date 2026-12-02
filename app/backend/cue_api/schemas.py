"""Request and response bodies."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from language_guided_drawing_inbetweening.plan import MotionPlan

JobStatus = Literal["queued", "running", "done", "failed", "cancelled"]
InputKind = Literal["start_drawing", "end_drawing"]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: list[dict] = []


class ErrorResponse(BaseModel):
    error: ErrorDetail


class Credentials(_Body):
    email: str = Field(max_length=254)
    password: str = Field(max_length=1024)


class Registration(Credentials):
    display_name: str | None = Field(default=None, min_length=1, max_length=80)


class ProfileUpdate(_Body):
    display_name: str | None = Field(default=None, min_length=1, max_length=80)


class ForgotPassword(_Body):
    email: str = Field(max_length=254)


class ResetPassword(_Body):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(max_length=1024)


class ChangePassword(_Body):
    current_password: str = Field(max_length=1024)
    new_password: str = Field(max_length=1024)


class UserOut(BaseModel):
    id: UUID
    email: str
    display_name: str | None


class AssetOut(BaseModel):
    id: UUID
    kind: str
    content_type: str
    byte_size: int
    width: int | None
    height: int | None
    created_at: datetime
    title: str | None = None
    job_id: UUID | None = Field(default=None, description="The generation that uses the drawing.")


class AssetUpdate(_Body):
    title: str = Field(min_length=1, max_length=120)


class AssetCopy(_Body):
    kind: InputKind


class JobStats(BaseModel):
    queued: int
    running: int
    done: int
    failed: int
    cancelled: int
    drawings: int


class PlanPreview(BaseModel):
    plan: MotionPlan
    unread: list[str] = Field(description="Parts of the instruction that matched no motion.")


class JobCreate(_Body):
    start_asset_id: UUID
    end_asset_id: UUID
    command_text: str | None = Field(default=None, min_length=1)
    plan: MotionPlan | None = Field(
        default=None, description="The plan the user reviewed and approved for this command."
    )
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)


class JobAccepted(BaseModel):
    job_id: UUID
    created: bool = Field(description="False when the idempotency key matched an earlier job.")


class JobOut(BaseModel):
    id: UUID
    status: JobStatus
    command_text: str | None
    plan: dict | None
    plan_schema_version: int | None
    seed: int
    inference_params: dict
    start_asset_id: UUID
    end_asset_id: UUID
    thumbnail_asset_id: UUID | None
    frame_count: int | None
    model_name: str | None
    model_version: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    duration_seconds: float | None = Field(description="Generation time, once finished.")
    error_code: str | None
    error_message: str | None


class JobPage(BaseModel):
    items: list[JobOut]
    next_cursor: str | None


class JobStatusOut(BaseModel):
    id: UUID
    status: JobStatus


class ActionOut(BaseModel):
    id: str
    region: str
    label: str
    end_state: str
    conflicts_with: list[str]


class VocabularyOut(BaseModel):
    schema_version: int
    max_events: int
    regions: list[str]
    actions: list[ActionOut]


class PlanIssueOut(BaseModel):
    code: str
    message: str
    event_index: int | None


class PlanValidation(BaseModel):
    valid: bool
    issues: list[PlanIssueOut]


class PlanPreviewRequest(_Body):
    command_text: str = Field(min_length=1, max_length=1000)


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    database: bool
    media_store: bool
    version: str
