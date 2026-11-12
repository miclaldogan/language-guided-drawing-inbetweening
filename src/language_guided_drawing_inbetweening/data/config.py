"""Data pipeline parameters (``configs/data/pipeline.v1.yaml``)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .catalog import REPO_ROOT

DEFAULT_PIPELINE_PATH = REPO_ROOT / "configs" / "data" / "pipeline.v1.yaml"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ExtractConfig(_Model):
    version: str = Field(min_length=1)
    crop_anchor_x: float = Field(ge=0, le=1)
    crop_anchor_y: float = Field(ge=0, le=1)
    image_format: Literal["png"] = "png"


class TemporalConfig(_Model):
    flow: Literal["farneback", "raft", "none"]
    blend: float = Field(ge=0, lt=1)
    max_warp_error: float = Field(gt=0, le=1)


class LineartConfig(_Model):
    version: str = Field(min_length=1)
    sigma: float = Field(gt=0)
    k: float = Field(gt=1)
    sharpen: float = Field(gt=0)
    epsilon: float
    phi: float = Field(gt=0)
    denoise_sigma: float = Field(ge=0)
    temporal: TemporalConfig


class EventsConfig(_Model):
    version: str = Field(min_length=1)
    smooth_frames: int = Field(ge=1)
    low: float = Field(gt=0, lt=1)
    high: float = Field(gt=0, lt=1)
    neutral_percentile: float = Field(ge=0, le=50)
    end_percentile: float = Field(ge=50, le=100)
    min_hold_s: float = Field(ge=0)
    min_lead_s: float = Field(ge=0)

    @model_validator(mode="after")
    def _hysteresis(self) -> EventsConfig:
        if self.low >= self.high:
            raise ValueError("events.low must be below events.high")
        return self


class WindowsConfig(_Model):
    min_margin_frames: int = Field(ge=0)


class DedupConfig(_Model):
    hash_size: int = Field(ge=4, le=32)
    max_distance: int = Field(ge=0)


class PipelineConfig(_Model):
    version: Literal[1]
    extract: ExtractConfig
    lineart: LineartConfig
    events: EventsConfig
    windows: WindowsConfig
    dedup: DedupConfig


def load_pipeline_config(path: Path | str = DEFAULT_PIPELINE_PATH) -> PipelineConfig:
    with open(path, encoding="utf-8") as handle:
        return PipelineConfig.model_validate(yaml.safe_load(handle))
