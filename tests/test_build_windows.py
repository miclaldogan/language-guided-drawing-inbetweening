"""End to end on synthetic recordings: video -> frames -> line art -> events -> windows."""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime

import cv2
import numpy as np
import pytest

from language_guided_drawing_inbetweening.data import ReviewStatus, Split, WindowRecord
from language_guided_drawing_inbetweening.data.io import read_jsonl, write_jsonl
from language_guided_drawing_inbetweening.data.split import freeze, leakage_report, make_split
from language_guided_drawing_inbetweening.preprocessing.build import Layout, build_clip
from language_guided_drawing_inbetweening.preprocessing.frames import extract_frames
from language_guided_drawing_inbetweening.preprocessing.ingest import ingest
from language_guided_drawing_inbetweening.preprocessing.synthetic import (
    sample_signals,
    write_signals,
)
from language_guided_drawing_inbetweening.stylization.render import load_report, render_clip

from pipeline_helpers import CATALOG, CONFIG, make_session, participants

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")

SPLIT = freeze(
    make_split(participants(), CATALOG, 7, created_at=datetime(2026, 11, 20, tzinfo=UTC))
)
TRAIN, TEST = SPLIT.participants[Split.TRAIN][0], SPLIT.participants[Split.TEST][0]
GOOD = f"{TRAIN}_PR01-A_T1"
HELD_OUT_TRAIN = f"{TRAIN}_PR06-A_T1"
HELD_OUT_TEST = f"{TEST}_PR06-B_T1"


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    """Stage outputs for three clips; line art only for the one that needs pixels."""
    layout = Layout(tmp_path_factory.mktemp("data"))
    raw = layout.root / "raw"
    timelines = make_session(raw, [GOOD, HELD_OUT_TRAIN, HELD_OUT_TEST])
    clips = {
        clip.clip_id: clip.model_copy(update={"status": ReviewStatus.ACCEPTED})
        for clip in ingest(raw, CATALOG).clips
    }
    for clip in clips.values():
        index = extract_frames(
            raw / clip.source_path, layout.frames(clip.clip_id), src_width=clip.width,
            src_height=clip.height, source_sha256=clip.sha256, processing=CATALOG.processing,
            config=CONFIG.extract,
        )  # fmt: skip
        stamps = np.array(index.timestamps_s)
        signals = sample_signals(timelines[clip.clip_id], stamps, noise=0.01, seed=1)
        write_signals(layout.signals(clip.clip_id), index.timestamps_s, signals)
    report = render_clip(layout.frames(GOOD), layout.lineart(GOOD), CONFIG.lineart)
    return layout, clips, timelines, report


def test_lineart_stage_writes_one_drawing_per_frame_and_a_report(dataset):
    layout, _, _, report = dataset
    frames = sorted(p.name for p in layout.frames(GOOD).glob("*.png"))
    drawings = sorted(p.name for p in layout.lineart(GOOD).glob("*.png"))
    assert frames == drawings and report.frames == len(frames)
    assert 0.005 < report.ink_ratio_mean < 0.25
    assert report.flicker_stabilized <= report.flicker_raw
    assert load_report(layout.lineart(GOOD)) == report


def test_good_clip_yields_one_window_per_repetition(dataset):
    layout, clips, timelines, _ = dataset
    result = build_clip(clips[GOOD], CATALOG, CONFIG, SPLIT, layout)
    assert result.dropped == []
    assert [w.window_id for w in result.windows] == [f"{GOOD}_R1", f"{GOOD}_R2"]

    order = CATALOG.variant("PR01-A").order
    for window, truth in zip(result.windows, timelines[GOOD].truth, strict=True):
        assert window.split is Split.TRAIN and window.order_matches_scenario
        assert window.plan.action_order == order and window.quality_flags == ()
        assert (window.extract_version, window.lineart_version, window.events_version) == (
            "extract-v1", "xdog-v1", "events-v1",
        )  # fmt: skip
        start, end = window.source_timestamps_s[0], window.source_timestamps_s[-1]
        assert start < truth[0].start_s + 0.2 and truth[-1].end_s - 0.2 < end
        for kind in (window.real_frames_dir, window.line_frames_dir):
            files = sorted(p.name for p in (layout.root / kind).iterdir())
            assert files == [f"{i:02d}.png" for i in range(16)]
        line = cv2.imread(str(layout.root / window.line_frames_dir / "00.png"), 0)
        assert line.shape == (320, 512)

    # The manifest survives a round trip and agrees with the split.
    write_jsonl(layout.windows_manifest, result.windows)
    restored = read_jsonl(layout.windows_manifest, WindowRecord)
    assert restored == result.windows and leakage_report(restored, SPLIT) == []


def test_window_endpoints_show_neutral_then_end_pose(dataset):
    """The first frame must differ from the last where the scenario moves the puppet."""
    layout, clips, _, _ = dataset
    window = build_clip(clips[GOOD], CATALOG, CONFIG, SPLIT, layout).windows[0]
    real = layout.root / window.real_frames_dir
    first = cv2.imread(str(real / "00.png")).astype(np.float32)
    second = cv2.imread(str(real / "01.png")).astype(np.float32)
    last = cv2.imread(str(real / "15.png")).astype(np.float32)
    assert np.abs(first - last).mean() > 4 * np.abs(first - second).mean()


def test_held_out_pair_is_used_only_from_test_participants(dataset):
    layout, clips, _, _ = dataset
    excluded = build_clip(clips[HELD_OUT_TRAIN], CATALOG, CONFIG, SPLIT, layout)
    assert excluded.windows == [] and "held-out pair" in excluded.dropped[0].reason

    kept = build_clip(clips[HELD_OUT_TEST], CATALOG, CONFIG, SPLIT, layout, copy_frames=False)
    assert [w.split for w in kept.windows] == [Split.TEST, Split.TEST]


def test_clips_are_dropped_with_a_reason_never_silently(dataset, tmp_path):
    layout, clips, timelines, _ = dataset
    clip = clips[GOOD]
    build = lambda record, where=layout: build_clip(  # noqa: E731
        record, CATALOG, CONFIG, SPLIT, where, copy_frames=False
    )

    pending = clip.model_copy(update={"status": ReviewStatus.PENDING})
    assert "review status is pending" in build(pending).dropped[0].reason

    changed = clip.model_copy(update={"sha256": "f" * 64})
    assert "different version" in build(changed).dropped[0].reason

    empty = Layout(tmp_path / "empty")
    assert "frames have not been extracted" in build(clip, empty).dropped[0].reason

    # Same footage labelled as the other variant: the performed order contradicts the label.
    mislabelled_id = f"{TRAIN}_PR01-B_T1"
    other = Layout(tmp_path / "mislabelled")
    shutil.copytree(layout.frames(GOOD), other.frames(mislabelled_id))
    data = json.loads(layout.signals(GOOD).read_text())
    write_signals(other.signals(mislabelled_id), data["timestamps_s"], data["signals"])
    mislabelled = clip.model_copy(update={"clip_id": mislabelled_id, "scenario_id": "PR01-B"})
    dropped = build(mislabelled, other).dropped
    assert [d.rep for d in dropped] == [1, 2]
    assert all("order_mismatch" in d.reason for d in dropped)

    no_signals = Layout(tmp_path / "nosignals")
    shutil.copytree(layout.frames(GOOD), no_signals.frames(GOOD))
    assert "no signals or landmarks" in build(clip, no_signals).dropped[0].reason
    assert timelines  # fixture data is shared, not mutated


def test_signals_are_resampled_onto_the_frame_grid_and_must_cover_the_clip(dataset, tmp_path):
    from language_guided_drawing_inbetweening.preprocessing.build import load_signals
    from language_guided_drawing_inbetweening.preprocessing.frames import load_index

    layout, _, timelines, _ = dataset
    index = load_index(layout.frames(GOOD))
    order = CATALOG.variant("PR01-A").order

    other = Layout(tmp_path / "resampled")
    dense = np.arange(0, index.timestamps_s[-1] + 0.5, 1 / 50)  # a different rate, longer clip
    write_signals(other.signals(GOOD), dense.tolist(), sample_signals(timelines[GOOD], dense))
    resampled = load_signals(other, GOOD, order, index)
    reference = load_signals(layout, GOOD, order, index)
    for action in order:
        assert len(resampled[action]) == len(index.timestamps_s)
        assert np.abs(resampled[action] - reference[action]).max() < 0.1 * np.ptp(reference[action])

    short = dense[: len(dense) // 2]
    write_signals(other.signals(GOOD), short.tolist(), sample_signals(timelines[GOOD], short))
    with pytest.raises(ValueError, match="do not cover"):
        load_signals(other, GOOD, order, index)
