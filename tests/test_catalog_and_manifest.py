import copy
import subprocess
import sys
from datetime import UTC, date, datetime

import pytest
import yaml
from pydantic import ValidationError

from language_guided_drawing_inbetweening.data import (
    DEFAULT_CATALOG_PATH,
    Catalog,
    ClipRecord,
    ReviewStatus,
    Split,
    SplitManifest,
    WindowRecord,
    load_catalog,
)
from language_guided_drawing_inbetweening.data.catalog import REPO_ROOT
from language_guided_drawing_inbetweening.plan import (
    ACTIONS,
    MotionPlan,
    PlanEvent,
    PlanSource,
    Region,
)


@pytest.fixture(scope="module")
def catalog():
    return load_catalog()


@pytest.fixture
def raw():
    with open(DEFAULT_CATALOG_PATH, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def test_catalog_design(catalog):
    assert len(catalog.pairs) == 10
    assert len(catalog.variants) == 20
    assert catalog.planned_clips == 600
    assert catalog.planned_windows == 1200
    assert {p.id for p in catalog.pairs if p.held_out} == {"PR06", "PR08"}


def test_every_vocabulary_action_is_trained(catalog):
    trained = {a for p in catalog.training_pairs for v in p.variants for a in v.order}
    assert trained == set(ACTIONS)


def test_each_action_appears_first_and_last_equally(catalog):
    # Pairs reverse or rotate the order, so no action is always first.
    for pair in catalog.pairs:
        firsts = {v.order[0] for v in pair.variants}
        assert len(firsts) == 2, pair.id


def test_catalog_plans_are_scenario_plans(catalog):
    plan = catalog.variant("PR01-B").plan()
    assert plan.source is PlanSource.SCENARIO
    assert plan.action_order == ("head_turn_left", "gaze_left")


def test_pair_with_identical_orders_is_rejected(raw):
    bad = copy.deepcopy(raw)
    bad["pairs"][0]["variants"][1]["order"] = bad["pairs"][0]["variants"][0]["order"]
    with pytest.raises(ValidationError, match="differ in order"):
        Catalog.model_validate(bad)


def test_pair_with_different_endpoints_is_rejected(raw):
    bad = copy.deepcopy(raw)
    bad["pairs"][0]["variants"][1]["order"] = ["head_turn_left", "smile"]
    with pytest.raises(ValidationError, match="same actions"):
        Catalog.model_validate(bad)


def test_held_out_pair_with_untrained_action_is_rejected(raw):
    bad = copy.deepcopy(raw)
    pr10 = next(p for p in bad["pairs"] if p["id"] == "PR10")
    pr10["held_out"] = True
    bad["design"]["held_out_pairs"].append("PR10")
    with pytest.raises(ValidationError, match="untrained actions"):
        Catalog.model_validate(bad)


def clip(**overrides):
    fields = dict(
        clip_id="PT03_PR07-B_T2",
        participant_id="PT03",
        scenario_id="PR07-B",
        take=2,
        catalog_version=1,
        recorded_on=date(2026, 11, 12),
        session_id="S01",
        device="phone-a",
        source_path="PT03/PT03_PR07-B_T2.mp4",
        sha256="0" * 64,
        width=1920,
        height=1080,
        fps_nominal=30,
        variable_frame_rate=True,
        duration_s=10.2,
    )
    fields.update(overrides)
    return ClipRecord(**fields)


def test_clip_record_id_must_match_fields():
    assert clip().status is ReviewStatus.PENDING
    with pytest.raises(ValidationError):
        clip(take=1)


def test_rejected_clip_needs_reason():
    with pytest.raises(ValidationError):
        clip(status=ReviewStatus.REJECTED)
    assert clip(status=ReviewStatus.REJECTED, rejection_reason="hand out of frame")


def window(plan, **overrides):
    fields = dict(
        window_id="PT03_PR07-B_T2_R1",
        clip_id="PT03_PR07-B_T2",
        rep=1,
        source_timestamps_s=tuple(0.5 + 0.2 * i for i in range(16)),
        real_frames_dir="real/PT03_PR07-B_T2_R1",
        line_frames_dir="line/PT03_PR07-B_T2_R1",
        plan=plan,
        order_matches_scenario=True,
        split=Split.TRAIN,
        extract_version="extract-0.1",
        lineart_version="xdog-raft-0.1",
        events_version="events-0.1",
    )
    fields.update(overrides)
    return WindowRecord(**fields)


MEASURED = MotionPlan(
    source=PlanSource.MEASURED,
    events=(
        PlanEvent(
            order=1, action="right_hand_point_right", region=Region.RIGHT_ARM, span=(0.1, 0.5)
        ),
        PlanEvent(order=2, action="head_turn_right", region=Region.HEAD, span=(0.5, 0.9)),
    ),
)


def test_window_requires_measured_plan_with_spans():
    assert window(MEASURED).rep == 1
    scenario_plan = MotionPlan(source=PlanSource.SCENARIO, events=())
    with pytest.raises(ValidationError):
        window(scenario_plan)


def test_window_requires_increasing_timestamps():
    with pytest.raises(ValidationError):
        window(MEASURED, source_timestamps_s=(1.0,) * 16)


def split(**overrides):
    fields = dict(
        split_version="split-v1",
        catalog_version=1,
        seed=7,
        created_at=datetime(2026, 11, 20, tzinfo=UTC),
        participants={
            Split.TRAIN: ("PT01", "PT02", "PT03", "PT04", "PT05", "PT06"),
            Split.VAL: ("PT07", "PT08"),
            Split.TEST: ("PT09", "PT10"),
        },
        held_out_pairs=("PR06", "PR08"),
    )
    fields.update(overrides)
    return SplitManifest(**fields)


def test_split_must_be_person_disjoint():
    with pytest.raises(ValidationError):
        split(participants={Split.TRAIN: ("PT01",), Split.VAL: ("PT01",), Split.TEST: ("PT02",)})


def test_frozen_split_detects_tampering():
    draft = split()
    frozen = split(frozen=True, content_sha256=draft.compute_sha256())
    assert frozen.frozen
    with pytest.raises(ValidationError):
        split(frozen=True, content_sha256=draft.compute_sha256(), seed=8)


def test_generated_files_are_up_to_date():
    script = REPO_ROOT / "scripts" / "data" / "export_schemas.py"
    result = subprocess.run(
        [sys.executable, str(script), "--check"], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
