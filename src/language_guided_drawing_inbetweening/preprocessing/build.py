"""Assemble model windows from the per-clip stage outputs.

For each accepted clip: read its raw signals (precomputed, or derived from landmark
observations), measure the repetitions, place one window per repetition, copy the photograph
and line frames of that window and emit a :class:`~..data.manifest.WindowRecord`. Everything
that is dropped is reported with its reason; nothing is skipped silently.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..data.catalog import Catalog
from ..data.config import PipelineConfig
from ..data.manifest import ClipRecord, QualityFlag, ReviewStatus, SplitManifest, WindowRecord
from ..data.split import window_split
from .events import detect_events
from .frames import FrameIndex, load_index
from .landmarks import load_observations
from .signals import MIN_RAW_RANGE, compute_signals
from .windows import WindowRejection, effective_frame_s, min_event_s, select_window

# A window with any of these problems cannot serve as a training or evaluation sample.
BLOCKING_FLAGS = frozenset(
    {
        QualityFlag.ORDER_MISMATCH,
        QualityFlag.EVENT_TOO_SHORT,
        QualityFlag.SIMULTANEOUS_EVENTS,
        QualityFlag.ENDPOINT_UNSTABLE,
        QualityFlag.WRONG_ACTION,
    }
)


@dataclass(frozen=True)
class Dropped:
    clip_id: str
    rep: int | None
    reason: str


@dataclass
class BuildResult:
    windows: list[WindowRecord] = field(default_factory=list)
    dropped: list[Dropped] = field(default_factory=list)


@dataclass(frozen=True)
class Layout:
    """Where each stage keeps its output, relative to the data root."""

    root: Path

    def frames(self, clip_id: str) -> Path:
        return self.root / "interim" / "frames" / clip_id

    def lineart(self, clip_id: str) -> Path:
        return self.root / "interim" / "lineart" / clip_id

    def signals(self, clip_id: str) -> Path:
        return self.root / "interim" / "signals" / f"{clip_id}.json"

    def landmarks(self, clip_id: str) -> Path:
        return self.root / "interim" / "landmarks" / f"{clip_id}.jsonl"

    def window(self, window_id: str) -> Path:
        return self.root / "processed" / "windows" / window_id

    @property
    def clips_manifest(self) -> Path:
        return self.root / "processed" / "manifests" / "clips.jsonl"

    @property
    def windows_manifest(self) -> Path:
        return self.root / "processed" / "manifests" / "windows.jsonl"

    @property
    def participants(self) -> Path:
        return self.root / "raw" / "participants.jsonl"

    @property
    def split(self) -> Path:
        return self.root / "splits" / "split.v1.json"


def load_signals(layout: Layout, clip_id: str, actions: tuple[str, ...], index: FrameIndex):
    """Raw signals on the frame grid, or ``None`` when no stage produced them.

    A signals file carries its own timestamps and is resampled onto the frame timestamps; it
    must cover the whole clip. Landmark observations are already one per frame.
    """
    signals_file = layout.signals(clip_id)
    if signals_file.is_file():
        data = json.loads(signals_file.read_text("utf-8"))
        stamps = np.asarray(data["timestamps_s"], dtype=np.float64)
        frames = np.asarray(index.timestamps_s, dtype=np.float64)
        period = 1.0 / index.sample_fps
        if len(stamps) < 2 or stamps[0] > period or stamps[-1] < frames[-1] - period:
            raise ValueError(f"{clip_id}: signals do not cover the extracted frames")
        return {
            action: np.interp(frames, stamps, np.asarray(values, dtype=np.float64))
            for action, values in data["signals"].items()
        }
    landmarks_file = layout.landmarks(clip_id)
    if landmarks_file.is_file():
        observations = load_observations(landmarks_file)
        if len(observations) != len(index.timestamps_s):
            raise ValueError(f"{clip_id}: landmarks and frames differ in length")
        return compute_signals(observations, actions)
    return None


def build_clip(
    clip: ClipRecord,
    catalog: Catalog,
    config: PipelineConfig,
    split: SplitManifest,
    layout: Layout,
    *,
    copy_frames: bool = True,
) -> BuildResult:
    result = BuildResult()
    drop = lambda reason, rep=None: result.dropped.append(Dropped(clip.clip_id, rep, reason))  # noqa: E731

    if clip.status is not ReviewStatus.ACCEPTED:
        drop(f"clip review status is {clip.status}")
        return result
    group = window_split(split, clip.participant_id, clip.scenario_id)
    if group is None:
        drop("held-out pair recorded by a non-test participant, or participant not in the split")
        return result
    try:
        index = load_index(layout.frames(clip.clip_id))
    except (OSError, ValueError):
        drop("frames have not been extracted")
        return result
    if index.source_sha256 != clip.sha256:
        drop("frames were extracted from a different version of the source file")
        return result
    if copy_frames and not layout.lineart(clip.clip_id).is_dir():
        drop("line drawings have not been made")
        return result

    variant = catalog.variant(clip.scenario_id)
    signals = load_signals(layout, clip.clip_id, variant.order, index)
    if signals is None:
        drop("no signals or landmarks for this clip")
        return result

    processing = catalog.processing
    measured = detect_events(
        signals,
        index.timestamps_s,
        variant.order,
        catalog.design.reps_per_take,
        config.events,
        min_event_s=min_event_s(processing),
        simultaneous_s=effective_frame_s(processing),
        min_raw_range=MIN_RAW_RANGE,
    )
    if not measured.repetitions:
        drop("; ".join(measured.notes) or "no complete repetition was found")
        return result

    for repetition in measured.repetitions:
        choice = select_window(repetition, index.timestamps_s, processing, config.windows)
        if isinstance(choice, WindowRejection):
            drop(choice.reason, repetition.rep)
            continue
        blocking = sorted(BLOCKING_FLAGS.intersection(choice.flags))
        if blocking:
            drop("flags: " + ", ".join(blocking), repetition.rep)
            continue
        window_id = f"{clip.clip_id}_R{repetition.rep}"
        target = layout.window(window_id)
        if copy_frames:
            _copy_window(index, choice.frame_indices, layout, clip.clip_id, target)
        result.windows.append(
            WindowRecord(
                window_id=window_id,
                clip_id=clip.clip_id,
                rep=repetition.rep,
                source_timestamps_s=choice.timestamps_s,
                real_frames_dir=str((target / "real").relative_to(layout.root)),
                line_frames_dir=str((target / "line").relative_to(layout.root)),
                plan=choice.plan,
                order_matches_scenario=repetition.order == variant.order,
                split=group,
                extract_version=index.extract_version,
                lineart_version=config.lineart.version,
                events_version=config.events.version,
                quality_flags=tuple(choice.flags),
            )
        )
    return result


def _copy_window(index: FrameIndex, indices, layout: Layout, clip_id: str, target: Path) -> None:
    shutil.rmtree(target, ignore_errors=True)
    for kind, source in (("real", layout.frames(clip_id)), ("line", layout.lineart(clip_id))):
        (target / kind).mkdir(parents=True)
        for position, frame in enumerate(indices):
            shutil.copyfile(source / index.frame_name(frame), target / kind / f"{position:02d}.png")
