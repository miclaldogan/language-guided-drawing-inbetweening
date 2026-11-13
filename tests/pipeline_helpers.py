"""Shared builders for the data pipeline tests. Synthetic data only."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from language_guided_drawing_inbetweening.data import Participant, Sex, load_catalog
from language_guided_drawing_inbetweening.data.config import load_pipeline_config
from language_guided_drawing_inbetweening.preprocessing.synthetic import (
    Timeline,
    scenario_timeline,
    write_clip,
)

CATALOG = load_catalog()
CONFIG = load_pipeline_config()
SESSION_YAML = "session_id: S-TEST\nrecorded_on: 2026-11-14\ndevice: synthetic-puppet\n"
RECORDED_ON = date(2026, 11, 14)


def participants() -> list[Participant]:
    return [
        Participant(
            participant_id=f"PT{n:02d}",
            sex=Sex.FEMALE if n <= 5 else Sex.MALE,
            consent_ref=f"consent/{n:02d}",
            consent_scope=("training", "evaluation"),
        )
        for n in range(1, 11)
    ]


def make_session(raw: Path, clip_ids: list[str], **timeline_args) -> dict[str, Timeline]:
    """Write synthetic recordings named after ``clip_ids`` into one session folder."""
    session = raw / "session-test"
    session.mkdir(parents=True, exist_ok=True)
    (session / "session.yaml").write_text(SESSION_YAML, encoding="utf-8")
    timelines = {}
    for clip_id in clip_ids:
        scenario_id = clip_id.split("_")[1]
        timeline = scenario_timeline(CATALOG.variant(scenario_id).order, **timeline_args)
        write_clip(session / f"{clip_id}.mp4", timeline)
        timelines[clip_id] = timeline
    return timelines
