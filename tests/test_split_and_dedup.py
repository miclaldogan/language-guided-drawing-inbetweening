"""Person-disjoint split, held-out pair rule, leakage report and near-duplicate check."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pytest
from pydantic import ValidationError

from language_guided_drawing_inbetweening.data import Sex, Split, SplitManifest, WindowRecord
from language_guided_drawing_inbetweening.data.dedup import cross_split_duplicates, dhash, hamming
from language_guided_drawing_inbetweening.data.split import (
    SplitError,
    freeze,
    leakage_report,
    make_split,
    split_of,
    window_split,
)
from language_guided_drawing_inbetweening.plan import MotionPlan, PlanEvent, PlanSource
from language_guided_drawing_inbetweening.preprocessing.synthetic import render_frame

from pipeline_helpers import CATALOG, participants

WHEN = datetime(2026, 11, 20, tzinfo=UTC)


def _split(seed: int = 7) -> SplitManifest:
    return make_split(participants(), CATALOG, seed, created_at=WHEN)


def test_split_is_disjoint_complete_and_balanced_by_sex():
    manifest = _split()
    sex = {p.participant_id: p.sex for p in participants()}
    sizes = {split: len(members) for split, members in manifest.participants.items()}
    assert sizes == {Split.TRAIN: 6, Split.VAL: 2, Split.TEST: 2}
    everyone = [pid for members in manifest.participants.values() for pid in members]
    assert sorted(everyone) == sorted(sex)
    for members in manifest.participants.values():
        women = sum(sex[pid] is Sex.FEMALE for pid in members)
        assert women * 2 == len(members)
    assert manifest.held_out_pairs == ("PR06", "PR08")


def test_split_depends_only_on_the_seed():
    assert _split(7) == _split(7)
    assert make_split(participants()[::-1], CATALOG, 7, created_at=WHEN) == _split(7)
    assert any(_split(seed).participants != _split(7).participants for seed in range(8, 12))


def test_split_refuses_a_registry_that_does_not_match_the_design():
    people = participants()
    with pytest.raises(SplitError, match="expects 10 participants"):
        make_split(people[:9], CATALOG, 7)
    withdrawn = [people[0].model_copy(update={"withdrawn": True}), *people[1:]]
    with pytest.raises(SplitError, match="9 active"):
        make_split(withdrawn, CATALOG, 7)
    skewed = [people[0].model_copy(update={"sex": Sex.MALE}), *people[1:]]
    with pytest.raises(SplitError, match="5 female"):
        make_split(skewed, CATALOG, 7)
    with pytest.raises(SplitError, match="unique"):
        make_split([*people[:9], people[0]], CATALOG, 7)


def test_frozen_split_detects_tampering():
    frozen = freeze(_split())
    assert frozen.frozen and frozen.content_sha256
    restored = SplitManifest.model_validate_json(frozen.model_dump_json())
    assert restored == frozen
    moved = frozen.model_dump(mode="json")
    moved["participants"]["train"][0], moved["participants"]["test"][0] = (
        moved["participants"]["test"][0],
        moved["participants"]["train"][0],
    )
    with pytest.raises(ValidationError, match="does not match"):
        SplitManifest.model_validate(moved)


def test_held_out_pairs_are_test_only_and_never_trained():
    manifest = _split()
    train, val, test = (manifest.participants[s][0] for s in (Split.TRAIN, Split.VAL, Split.TEST))
    assert window_split(manifest, train, "PR01-A") is Split.TRAIN
    assert window_split(manifest, val, "PR01-B") is Split.VAL
    assert window_split(manifest, test, "PR06-A") is Split.TEST
    assert window_split(manifest, train, "PR06-A") is None
    assert window_split(manifest, val, "PR08-B") is None
    assert window_split(manifest, "PT99", "PR01-A") is None
    assert split_of(manifest, "PT99") is None


def _window(participant: str, scenario: str, split: Split) -> WindowRecord:
    clip_id = f"{participant}_{scenario}_T1"
    plan = MotionPlan(
        source=PlanSource.MEASURED,
        events=(
            PlanEvent(order=1, action="gaze_left", region="gaze", span=(0.2, 0.4)),
            PlanEvent(order=2, action="head_turn_left", region="head", span=(0.5, 0.7)),
        ),
    )
    return WindowRecord(
        window_id=f"{clip_id}_R1", clip_id=clip_id, rep=1,
        source_timestamps_s=tuple(i * 0.2 for i in range(16)),
        real_frames_dir="r", line_frames_dir="l", plan=plan, order_matches_scenario=True,
        split=split, extract_version="e", lineart_version="l", events_version="v",
    )  # fmt: skip


def test_leakage_report_finds_wrong_groups_and_forbidden_windows():
    manifest = _split()
    train, test = manifest.participants[Split.TRAIN][0], manifest.participants[Split.TEST][0]
    clean = [_window(train, "PR01-A", Split.TRAIN), _window(test, "PR06-A", Split.TEST)]
    assert leakage_report(clean, manifest) == []
    dirty = [
        _window(test, "PR01-A", Split.TRAIN),
        _window(train, "PR06-A", Split.TEST),
    ]
    report = leakage_report(dirty, manifest)
    assert "is train, split says test" in report[0]
    assert "must not be in the dataset" in report[1]


def test_dhash_separates_poses_and_tolerates_noise():
    neutral = render_frame({}, 512, 320)
    turned = render_frame({"head_turn_left": 1.0, "right_hand_raise": 1.0}, 512, 320)
    rng = np.random.default_rng(0)
    noisy = np.clip(neutral.astype(int) + rng.integers(-6, 7, neutral.shape), 0, 255).astype(
        np.uint8
    )
    assert hamming(dhash(neutral), dhash(noisy)) <= 4
    assert hamming(dhash(neutral), dhash(turned)) > 4
    assert dhash(neutral, 16).bit_length() <= 256


def test_cross_split_duplicates_ignore_pairs_inside_one_group():
    hashes = {"a": [0b1111, 0b0000], "b": [0b1100, 0b0000], "c": [0b1111, 0b0001], "d": [0, 0b1111]}
    splits = {"a": Split.TRAIN, "b": Split.TRAIN, "c": Split.TEST, "d": Split.TEST}
    found = cross_split_duplicates(hashes, splits, max_distance=1)
    assert [(d.window_a, d.window_b, d.distance) for d in found] == [("a", "c", 1)]
