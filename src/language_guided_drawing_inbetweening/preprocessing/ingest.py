"""Turn a folder of recordings into clip records.

Files are named ``PT<nn>_PR<nn>-<A|B>_T<n>.<ext>`` (participant, scenario, take). Each session
folder carries a ``session.yaml`` with the facts that cannot be read from the file::

    session_id: S2026-11-14-A
    recorded_on: 2026-11-14
    device: phone-rear-1080p

Nothing is copied or modified; the record points at the file and stores its hash so later
stages can tell whether the source changed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from ..data.catalog import Catalog
from ..data.manifest import ClipRecord, make_clip_id
from .probe import ProbeError, probe_video, sha256_file

VIDEO_SUFFIXES = {".mp4", ".mov", ".m4v", ".mkv"}
SESSION_FILE = "session.yaml"
_NAME = re.compile(r"^(PT\d{2})_(PR\d{2}-[AB])_T(\d)$")


class SessionInfo(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    session_id: str = Field(min_length=1)
    recorded_on: date
    device: str = Field(min_length=1)


@dataclass(frozen=True)
class IngestIssue:
    path: str
    reason: str


@dataclass
class IngestResult:
    clips: list[ClipRecord] = field(default_factory=list)
    issues: list[IngestIssue] = field(default_factory=list)


def load_session(directory: Path) -> SessionInfo:
    with open(directory / SESSION_FILE, encoding="utf-8") as handle:
        return SessionInfo.model_validate(yaml.safe_load(handle))


def spec_notes(
    clip_fps: float, width: int, height: int, duration_s: float, catalog: Catalog
) -> str:
    """Deviations from the recording specification, for the reviewer; empty when none."""
    rec = catalog.recording
    notes = []
    if (width, height) != tuple(rec.resolution):
        notes.append(
            f"resolution {width}x{height}, expected {rec.resolution[0]}x{rec.resolution[1]}"
        )
    if abs(clip_fps - rec.fps) > 0.5:
        notes.append(f"frame rate {clip_fps:g}, expected {rec.fps}")
    if duration_s < rec.clip_seconds * 0.8:
        notes.append(f"duration {duration_s:g} s, expected about {rec.clip_seconds:g} s")
    return "; ".join(notes)


def ingest_session(directory: Path, raw_root: Path, catalog: Catalog) -> IngestResult:
    """Build records for every video in one session folder."""
    result = IngestResult()
    relative = lambda p: str(p.relative_to(raw_root))  # noqa: E731
    try:
        session = load_session(directory)
    except (OSError, ValueError) as exc:
        result.issues.append(IngestIssue(relative(directory), f"session.yaml: {exc}"))
        return result

    scenario_ids = {variant.id for variant in catalog.variants}
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() not in VIDEO_SUFFIXES:
            continue
        match = _NAME.match(path.stem)
        if not match:
            result.issues.append(
                IngestIssue(relative(path), "name is not PT<nn>_PR<nn>-<A|B>_T<n>")
            )
            continue
        participant_id, scenario_id, take = match[1], match[2], int(match[3])
        if scenario_id not in scenario_ids:
            result.issues.append(IngestIssue(relative(path), f"unknown scenario {scenario_id}"))
            continue
        if not 1 <= take <= catalog.design.takes_per_scenario:
            result.issues.append(IngestIssue(relative(path), f"take {take} is out of range"))
            continue
        try:
            info = probe_video(path)
        except ProbeError as exc:
            result.issues.append(IngestIssue(relative(path), str(exc)))
            continue
        notes = spec_notes(info.fps_nominal, info.width, info.height, info.duration_s, catalog)
        result.clips.append(
            ClipRecord(
                clip_id=make_clip_id(participant_id, scenario_id, take),
                participant_id=participant_id,
                scenario_id=scenario_id,
                take=take,
                catalog_version=catalog.version,
                recorded_on=session.recorded_on,
                session_id=session.session_id,
                device=session.device,
                source_path=relative(path),
                sha256=sha256_file(path),
                width=info.width,
                height=info.height,
                fps_nominal=info.fps_nominal,
                variable_frame_rate=info.variable_frame_rate,
                duration_s=info.duration_s,
                rotation_deg=info.rotation_deg,  # type: ignore[arg-type]
                notes=notes or None,
            )
        )
    return result


def ingest(
    raw_root: Path, catalog: Catalog, existing: list[ClipRecord] | None = None
) -> IngestResult:
    """Ingest every session folder under ``raw_root``.

    Records that already exist are kept as they are (including review decisions) unless the
    file content changed; a changed file is reported instead of silently replacing the record.
    """
    known = {clip.clip_id: clip for clip in existing or []}
    merged = IngestResult()
    seen: dict[str, str] = {}
    for directory in sorted(p for p in raw_root.rglob("*") if (p / SESSION_FILE).is_file()):
        session = ingest_session(directory, raw_root, catalog)
        merged.issues += session.issues
        for clip in session.clips:
            if clip.clip_id in seen:
                merged.issues.append(
                    IngestIssue(clip.source_path, f"duplicate of {seen[clip.clip_id]}")
                )
                continue
            seen[clip.clip_id] = clip.source_path
            previous = known.get(clip.clip_id)
            if previous is None:
                merged.clips.append(clip)
            elif previous.sha256 == clip.sha256:
                merged.clips.append(previous)
            else:
                merged.issues.append(
                    IngestIssue(clip.source_path, "content changed since it was first ingested")
                )
                merged.clips.append(previous)
    for clip_id, previous in known.items():
        if clip_id not in seen:
            merged.clips.append(previous)  # the file is offline; keep its record
    merged.clips.sort(key=lambda clip: clip.clip_id)
    return merged
