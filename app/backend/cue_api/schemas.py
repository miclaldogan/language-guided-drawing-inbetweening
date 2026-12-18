"""Request and response bodies."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from language_guided_drawing_inbetweening.plan import MotionPlan

JobStatus = Literal["queued", "running", "done", "failed", "cancelled"]
InputKind = Literal["start_drawing", "end_drawing"]
StyleId = Literal["real", "sketch", "ink", "watercolour", "gouache", "cartoon"]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def _no_nul(cls, value):
        """PostgreSQL text cannot hold NUL; refuse it here instead of failing on the write."""
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("The text contains a character that cannot be stored.")
        return value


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
    accept_terms: Literal[True]


class OAuthSignup(_Body):
    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    accept_terms: Literal[True]


class OAuthSignupOut(BaseModel):
    provider: Literal["google", "github"]
    email: str
    name: str | None


class Preferences(_Body):
    time_zone: str = Field(default="UTC", max_length=64)
    reduced_motion: bool = False
    mail_job_done: bool = False
    mail_job_failed: bool = False
    canvas_width: int = Field(default=1280, ge=256, le=4096)
    canvas_height: int = Field(default=800, ge=256, le=4096)


class ProfileUpdate(_Body):
    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    username: str | None = Field(default=None, pattern=r"^[a-z0-9_]{3,30}$")
    bio: str | None = Field(default=None, max_length=280)
    preferences: Preferences | None = None


class EmailBody(_Body):
    email: str = Field(max_length=254)


class TokenBody(_Body):
    token: str = Field(min_length=20, max_length=200)


class NewPassword(_Body):
    new_password: str = Field(max_length=1024)


class CodeBody(_Body):
    code: str = Field(min_length=6, max_length=24)


class MfaBody(CodeBody):
    method: Literal["totp", "email", "sms", "recovery"]


class MfaSend(_Body):
    method: Literal["email", "sms"]


class Reauth(_Body):
    password: str | None = Field(default=None, max_length=1024)
    code: str | None = Field(default=None, max_length=24)


class PhoneBody(_Body):
    phone: str = Field(pattern=r"^\+[1-9][0-9]{7,14}$")


class ForgotPassword(_Body):
    email: str = Field(max_length=254)


class ResetPassword(_Body):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(max_length=1024)


class ChangePassword(_Body):
    current_password: str = Field(max_length=1024)
    new_password: str = Field(max_length=1024)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    display_name: str | None
    username: str | None
    bio: str | None
    email_verified: bool
    phone: str | None
    preferences: dict
    has_avatar: bool
    has_password: bool
    deletion_requested_at: datetime | None


class LoginOut(BaseModel):
    """Either the signed-in user, or the second factors that may complete the sign-in."""

    user: UserOut | None = None
    mfa: list[str] = []


class SessionOut(BaseModel):
    id: UUID
    user_agent: str | None
    ip: str | None
    created_at: datetime
    last_seen_at: datetime
    current: bool


class SecurityEventOut(BaseModel):
    kind: str
    detail: str | None
    ip: str | None
    user_agent: str | None
    created_at: datetime


class IdentityOut(BaseModel):
    provider: str
    email: str
    created_at: datetime


class SecurityOut(BaseModel):
    has_password: bool
    identities: list[IdentityOut]
    mfa: list[str]
    recovery_codes_left: int
    phone: str | None
    recent: bool = Field(description="Whether sensitive changes need no confirmation now.")


class TotpSetup(BaseModel):
    secret: str
    uri: str
    qr_svg: str


class RecoveryCodes(BaseModel):
    codes: list[str]


class NotificationOut(BaseModel):
    id: UUID
    job_id: UUID | None
    kind: str
    command_text: str | None
    created_at: datetime
    read_at: datetime | None


class ProjectCreate(_Body):
    title: str = Field(min_length=1, max_length=120)
    width: int = Field(ge=256, le=4096)
    height: int = Field(ge=256, le=4096)


class ProjectUpdate(_Body):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    trashed: bool | None = None


class ProjectOut(BaseModel):
    id: UUID
    title: str
    width: int
    height: int
    version: int
    created_at: datetime
    updated_at: datetime
    trashed_at: datetime | None


class VersionOut(BaseModel):
    number: int
    byte_size: int
    created_at: datetime


class AssetOut(BaseModel):
    id: UUID
    kind: str
    content_type: str
    byte_size: int
    width: int | None
    height: int | None
    created_at: datetime
    title: str | None = None
    favourite: bool = False
    collection: str | None = None
    trashed_at: datetime | None = None
    job_id: UUID | None = Field(default=None, description="The generation that uses the drawing.")


class AssetUpdate(_Body):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    favourite: bool | None = None
    collection: str | None = Field(default=None, min_length=1, max_length=60)
    trashed: bool | None = None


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
    style: StyleId = Field(default="real", description="Drawing style of every frame.")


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
    style: StyleId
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


class StyleOut(BaseModel):
    id: StyleId
    label: str
    note: str


class CreditEntryOut(BaseModel):
    id: UUID
    delta: int
    reason: str
    job_id: UUID | None
    created_at: datetime


class SubscriptionOut(BaseModel):
    plan: str
    status: Literal["active", "cancelled"]
    provider: str
    current_period_end: datetime
    cancelled_at: datetime | None


class PriceOut(BaseModel):
    plan_price_usd: float
    plan_credits: int
    welcome_credits: int
    picture_cost: int
    generation_cost: int
    test_mode: bool = Field(description="True while no payment is taken.")


class BillingOut(BaseModel):
    balance: int
    subscription: SubscriptionOut | None
    entries: list[CreditEntryOut]
    prices: PriceOut
