"""Probing, ingestion and frame extraction on synthetic recordings."""

from __future__ import annotations

import shutil
import subprocess

import cv2
import numpy as np
import pytest

from language_guided_drawing_inbetweening.data import ClipRecord, ReviewStatus
from language_guided_drawing_inbetweening.data.io import read_jsonl, write_jsonl
from language_guided_drawing_inbetweening.preprocessing.frames import (
    crop_box,
    extract_frames,
    is_current,
    load_index,
)
from language_guided_drawing_inbetweening.preprocessing.ingest import ingest
from language_guided_drawing_inbetweening.preprocessing.probe import (
    ProbeError,
    probe_video,
    sha256_file,
)

from pipeline_helpers import CATALOG, CONFIG, RECORDED_ON, make_session

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")


@pytest.fixture(scope="module")
def raw(tmp_path_factory):
    root = tmp_path_factory.mktemp("raw")
    make_session(root, ["PT01_PR01-A_T1", "PT02_PR01-B_T2"])
    return root


def test_probe_reports_container_facts(raw):
    info = probe_video(raw / "session-test" / "PT01_PR01-A_T1.mp4")
    assert (info.width, info.height, info.fps_nominal) == (640, 360, 30.0)
    assert info.variable_frame_rate is False and info.rotation_deg == 0
    assert 9.5 < info.duration_s < 10.5  # two repetitions of a two-event scenario at 75 BPM


def test_probe_rejects_non_video(tmp_path):
    bogus = tmp_path / "PT01_PR01-A_T1.mp4"
    bogus.write_bytes(b"not a video")
    with pytest.raises(ProbeError):
        probe_video(bogus)


def test_ingest_builds_valid_records_and_notes_spec_deviations(raw):
    result = ingest(raw, CATALOG)
    assert [clip.clip_id for clip in result.clips] == ["PT01_PR01-A_T1", "PT02_PR01-B_T2"]
    clip = result.clips[0]
    assert clip.recorded_on == RECORDED_ON and clip.session_id == "S-TEST"
    assert clip.source_path == "session-test/PT01_PR01-A_T1.mp4"
    assert clip.sha256 == sha256_file(raw / clip.source_path)
    assert clip.status is ReviewStatus.PENDING
    assert "resolution 640x360, expected 1920x1080" in clip.notes
    assert result.issues == []


def test_ingest_reports_problem_files_instead_of_guessing(raw, tmp_path):
    root = tmp_path / "raw"
    shutil.copytree(raw, root)
    session = root / "session-test"
    good = session / "PT01_PR01-A_T1.mp4"
    shutil.copy(good, session / "holiday.mp4")
    shutil.copy(good, session / "PT01_PR99-A_T1.mp4")
    shutil.copy(good, session / "PT01_PR01-A_T7.mp4")
    (session / "PT03_PR02-A_T1.mp4").write_bytes(b"broken")
    (root / "no-sidecar").mkdir()
    shutil.copy(good, root / "no-sidecar" / "PT04_PR01-A_T1.mp4")

    result = ingest(root, CATALOG)
    assert len(result.clips) == 2
    reasons = {issue.path.split("/")[-1]: issue.reason for issue in result.issues}
    assert "name is not" in reasons["holiday.mp4"]
    assert reasons["PT01_PR99-A_T1.mp4"] == "unknown scenario PR99-A"
    assert reasons["PT01_PR01-A_T7.mp4"] == "take 7 is out of range"
    assert "PT03_PR02-A_T1.mp4" in reasons
    assert "PT04_PR01-A_T1.mp4" not in reasons  # folders without session.yaml are not sessions


def test_reingest_keeps_review_decisions_and_flags_changed_files(raw, tmp_path):
    root = tmp_path / "raw"
    shutil.copytree(raw, root)
    manifest = tmp_path / "clips.jsonl"
    first = ingest(root, CATALOG).clips
    first[0] = first[0].model_copy(update={"status": ReviewStatus.ACCEPTED})
    write_jsonl(manifest, first)

    again = ingest(root, CATALOG, existing=read_jsonl(manifest, ClipRecord))
    assert again.clips[0].status is ReviewStatus.ACCEPTED and again.issues == []

    with open(root / first[1].source_path, "ab") as handle:
        handle.write(b"\0")
    changed = ingest(root, CATALOG, existing=read_jsonl(manifest, ClipRecord))
    assert [issue.reason for issue in changed.issues] == [
        "content changed since it was first ingested"
    ]
    assert changed.clips[1].sha256 == first[1].sha256  # the old record is kept, not replaced


def test_crop_box_keeps_the_model_aspect_ratio():
    box = crop_box(1920, 1080, 512, 320, 0.5, 0.5)
    assert (box.width, box.height, box.x, box.y) == (1728, 1080, 96, 0)
    tall = crop_box(1080, 1920, 512, 320, 0.5, 0.0)
    assert (tall.width, tall.height, tall.y) == (1080, 674, 0)


def test_extract_samples_on_a_timestamp_grid(raw, tmp_path):
    clip = ingest(raw, CATALOG).clips[0]
    out = tmp_path / "frames" / clip.clip_id
    index = extract_frames(
        raw / clip.source_path, out, src_width=clip.width, src_height=clip.height,
        source_sha256=clip.sha256, processing=CATALOG.processing, config=CONFIG.extract,
    )  # fmt: skip
    assert index == load_index(out)
    assert abs(len(index.timestamps_s) - clip.duration_s * 15) <= 2
    assert index.timestamps_s[:3] == (0.0, round(1 / 15, 6), round(2 / 15, 6))
    frame = cv2.imread(str(out / index.frame_name(0)))
    assert frame.shape == (320, 512, 3)
    assert is_current(out, clip.sha256, CONFIG.extract)
    assert not is_current(out, "0" * 64, CONFIG.extract)


def test_variable_frame_rate_source_is_resampled_evenly(raw, tmp_path):
    """Drop frames to make the source irregular; output timing must still be i / 15 s."""
    source = raw / "session-test" / "PT01_PR01-A_T1.mp4"
    irregular = tmp_path / "PT01_PR01-A_T1.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(source), "-vf",
         "select='not(between(mod(n\\,30)\\,10\\,17))'", "-fps_mode", "vfr", "-c:v", "libx264",
         str(irregular)],
        check=True,
    )  # fmt: skip
    info = probe_video(irregular)
    assert info.variable_frame_rate
    reference = extract_frames(
        source, tmp_path / "ref", src_width=640, src_height=360, source_sha256="a" * 64,
        processing=CATALOG.processing, config=CONFIG.extract,
    )  # fmt: skip
    index = extract_frames(
        irregular, tmp_path / "vfr", src_width=info.width, src_height=info.height,
        source_sha256="b" * 64, processing=CATALOG.processing, config=CONFIG.extract,
    )  # fmt: skip
    assert abs(len(index.timestamps_s) - len(reference.timestamps_s)) <= 8
    # Frame 100 (6.67 s) lies in a kept stretch: both extractions must show the same instant.
    a = cv2.imread(str(tmp_path / "ref" / "000100.png")).astype(np.float32)
    b = cv2.imread(str(tmp_path / "vfr" / "000100.png")).astype(np.float32)
    assert np.abs(a - b).mean() < 6.0
