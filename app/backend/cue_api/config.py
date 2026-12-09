"""Runtime settings, read from ``CUE_*`` environment variables (and an optional ``.env``)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MIGRATIONS_DIR = (
    REPO_ROOT / "docs" / "architecture" / "database-and-diagrams-v2" / "database" / "migrations"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CUE_", env_file=".env", extra="ignore")

    # Connection string of the least-privileged API login (member of the ``cue_api`` role).
    database_url: str = "postgresql://cue_api_login@127.0.0.1:5432/cue"
    db_pool_min: int = Field(default=1, ge=1)
    db_pool_max: int = Field(default=8, ge=1)

    media_root: Path = Path("./media")
    api_prefix: str = "/api"

    # Session cookie (NFR-01). ``cookie_secure`` must stay on outside local development.
    cookie_name: str = "cue_session"
    cookie_secure: bool = True
    cookie_samesite: str = "lax"
    session_ttl_hours: int = Field(default=168, ge=1)
    session_touch_seconds: int = Field(default=60, ge=1)

    # Browser origins allowed to send state-changing requests (CSRF defence in depth).
    allowed_origins: tuple[str, ...] = ("http://localhost:5173",)

    password_min_length: int = Field(default=8, ge=8)
    password_max_length: int = Field(default=128, le=1024)

    # Password reset. Without an SMTP host, messages are written to ``mail_outbox``.
    web_base_url: str = "http://localhost:5173"
    reset_ttl_minutes: int = Field(default=30, ge=5)
    reset_cooldown_seconds: int = Field(default=60, ge=0)
    mail_from: str = "Cue <no-reply@localhost>"
    mail_outbox: Path = Path("./outbox")
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_starttls: bool = True
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")

    # Encrypts authenticator secrets and keys one-time codes (NFR-13). Required when cookies are
    # secure, that is, outside local development.
    secret_key: SecretStr = SecretStr("")
    trust_proxy: bool = False  # read X-Forwarded-For; only behind your own reverse proxy
    email_token_hours: int = 48
    code_ttl_minutes: int = 10
    code_attempts: int = 5
    code_cooldown_seconds: int = 30
    reauth_minutes: int = 15
    deletion_grace_days: int = 7
    trash_days: int = 30

    # Sign-in providers; a provider without a client id is not offered.
    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")
    github_client_id: str = ""
    github_client_secret: SecretStr = SecretStr("")

    # SMS (Twilio). Without an account, messages go to ``mail_outbox``.
    twilio_account_sid: str = ""
    twilio_auth_token: SecretStr = SecretStr("")
    twilio_from: str = ""

    project_max_bytes: int = Field(default=80 * 1024 * 1024, gt=0)
    project_versions: int = Field(default=20, ge=1)
    avatar_max_bytes: int = 4 * 1024 * 1024

    # Upload limits. Provisional values pending decision D-19 (R1); change them here only.
    upload_max_bytes: int = Field(default=25 * 1024 * 1024, gt=0)
    upload_max_pixels: int = Field(default=64_000_000, gt=0)
    upload_min_side: int = Field(default=256, gt=0)
    upload_max_side: int = Field(default=4096, gt=0)

    # Per-user cap on queued + running jobs. 0 disables the cap (default until D-07 is decided).
    max_active_jobs_per_user: int = Field(default=0, ge=0)

    # Credits (decision 2026-12-09: a 4 USD monthly plan). Payment runs in test mode until a
    # provider is chosen; ``welcome_credits`` mirrors the value granted by migration 0006.
    plan_price_usd: float = 4.0
    plan_credits: int = Field(default=300, ge=1)
    welcome_credits: int = 20
    picture_cost: int = Field(default=1, ge=0)
    generation_cost: int = Field(default=10, ge=0)
    billing_test_mode: bool = True

    # A visitor without an account may style one picture per address in this window.
    guest_pictures: int = Field(default=1, ge=0)
    guest_window_days: int = Field(default=30, ge=1)
    guest_max_side: int = Field(default=1280, ge=256)

    # GPU in-betweening service (app/gpu/tooncrafter_server.py). Unset: the worker uses the CPU
    # flow baseline only. Set but unreachable: each job falls back to the flow baseline.
    gpu_url: str | None = None
    gpu_token: SecretStr | None = None
    gpu_timeout_s: float = Field(default=300.0, gt=0)
    gpu_steps: int = Field(default=50, ge=10, le=50)

    command_max_length: int = Field(default=1000, ge=1, le=1000)
    jobs_page_size_max: int = Field(default=50, ge=1)


@lru_cache
def get_settings() -> Settings:
    return Settings()
