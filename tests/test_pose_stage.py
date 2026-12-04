"""Stage one: pose windows, the order metric, the model's guarantees and a tiny experiment."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pytest

from language_guided_drawing_inbetweening.data import Split
from language_guided_drawing_inbetweening.data.pose import (
    NUM_JOINTS,
    STAGE_POINTS,
    normalize,
    recorded_pose_windows,
    synthetic_pose_windows,
    to_array,
    to_observations,
)
from language_guided_drawing_inbetweening.data.split import freeze, make_split
from language_guided_drawing_inbetweening.evaluation.order import (
    follows_plan,
    measure,
    performed_order,
    timing_error,
)
from language_guided_drawing_inbetweening.plan import validate_plan
from language_guided_drawing_inbetweening.preprocessing.signals import Observation
from language_guided_drawing_inbetweening.preprocessing.synthetic import observation

from pipeline_helpers import CATALOG, participants

SPLIT = freeze(
    make_split(participants(), CATALOG, 7, created_at=datetime(2026, 11, 20, tzinfo=UTC))
)


@pytest.fixture(scope="module")
def windows():
    return synthetic_pose_windows(CATALOG, participants(), SPLIT, seed=3)


def _line(window):
    weights = np.linspace(0, 1, 16).reshape(-1, 1, 1)
    return window.poses[0] + weights * (window.poses[-1] - window.poses[0])


def test_synthetic_set_has_the_planned_size_and_respects_the_split(windows):
    counts = {split: sum(w.split is split for w in windows) for split in Split}
    # 6 train people x 16 trained scenes x 3 takes x 2 repetitions, and so on.
    assert counts == {Split.TRAIN: 576, Split.VAL: 192, Split.TEST: 240}
    held = [w for w in windows if w.scenario_id.split("-")[0] in ("PR09", "PR10")]
    assert held and all(w.split is Split.TEST for w in held)
    assert len({w.window_id for w in windows}) == len(windows)


def test_windows_are_normalised_and_carry_valid_measured_plans(windows):
    hip_l, hip_r = STAGE_POINTS.index("left_hip"), STAGE_POINTS.index("right_hip")
    assert NUM_JOINTS == 9 and not any("ankle" in name for name in STAGE_POINTS)
    for window in windows[::37]:
        assert window.poses.shape == (16, NUM_JOINTS, 2) and window.poses.dtype == np.float32
        origin = (window.poses[0, hip_l] + window.poses[0, hip_r]) / 2
        assert np.abs(origin).max() < 0.05  # the origin, up to landmark jitter
        assert validate_plan(window.plan) == []
        assert window.plan.action_order == CATALOG.variant(window.scenario_id).order


def test_repetitions_differ_in_timing_and_people_in_proportions(windows):
    same_scene = [w for w in windows if w.scenario_id == "PR01-A"]
    spans = {w.plan.events[0].span for w in same_scene}
    assert len(spans) > 50
    nose = STAGE_POINTS.index("nose")
    heights = {round(float(w.poses[0, nose, 1]), 2) for w in same_scene}
    assert len(heights) > 1  # head height above the hips, in torso lengths, varies


def test_normalise_removes_position_and_camera_distance():
    frames = to_array([observation({}), observation({"walk_forward": 1.0, "arms_up": 1.0})])
    moved = frames * 1.7 + np.array([0.4, -0.2], dtype=np.float32)
    assert np.allclose(normalize(frames), normalize(moved), atol=1e-5)
    with pytest.raises(ValueError):
        normalize(np.zeros((2, NUM_JOINTS, 2), dtype=np.float32))


def test_hidden_landmarks_borrow_the_visible_side_or_reject_the_window():
    pose = dict(observation({}).pose)
    x, y, _ = pose["left_wrist"]
    pose["left_wrist"] = (x + 9.0, y, 0.0)
    frames = to_array([Observation(pose=pose)])
    index = STAGE_POINTS.index
    assert frames[0, index("left_wrist")].tolist() == frames[0, index("right_wrist")].tolist()

    pose["right_wrist"] = (x, y, 0.0)
    assert to_array([Observation(pose=pose)]) is None
    assert to_array([Observation()]) is None
    assert to_observations(frames)[0].pose["nose"][2] == 1.0


def test_order_metric_reads_ground_truth_and_rejects_straight_lines(windows):
    sample = windows[::11]
    assert all(follows_plan(w.poses, w.plan) for w in sample)
    assert np.mean([timing_error(w.poses, w.plan) for w in sample]) < 0.03
    # A straight line moves everything at once: no order can be read from it.
    assert np.mean([follows_plan(_line(w), w.plan) for w in sample]) < 0.1


def test_order_metric_reports_what_was_performed_not_what_was_asked(windows):
    a = next(w for w in windows if w.scenario_id == "PR03-A")
    b = next(
        w for w in windows if w.scenario_id == "PR03-B" and w.participant_id == a.participant_id
    )
    assert performed_order(a.poses, a.plan.action_order) == ("hop_forward", "crouch")
    assert performed_order(b.poses, a.plan.action_order) == ("crouch", "hop_forward")
    assert not follows_plan(b.poses, a.plan)
    still = np.repeat(a.poses[:1], 16, axis=0)
    assert measure(still, a.plan.action_order) is None and not follows_plan(still, a.plan)


def test_recorded_windows_join_manifest_and_landmarks(tmp_path, windows):
    from language_guided_drawing_inbetweening.data import WindowRecord
    from language_guided_drawing_inbetweening.data.io import write_jsonl
    from language_guided_drawing_inbetweening.preprocessing.build import Layout
    from language_guided_drawing_inbetweening.preprocessing.landmarks import save_observations

    layout = Layout(tmp_path)
    clip_frames = [observation({"walk_forward": min(i / 40, 1.0)}) for i in range(60)]
    save_observations(layout.landmarks("PT01_PR01-A_T1"), clip_frames)
    save_observations(layout.landmarks("PT02_PR01-A_T1"), [Observation()] * 60)
    stamps = tuple(i * 3 / 15 for i in range(16))
    records = [
        WindowRecord(
            window_id=f"{clip}_R1",
            clip_id=clip,
            rep=1,
            source_timestamps_s=stamps,
            real_frames_dir="r",
            line_frames_dir="l",
            plan=windows[0].plan,
            order_matches_scenario=True,
            split=Split.TRAIN,
            extract_version="e",
            lineart_version="l",
            events_version="v",
        )  # fmt: skip
        for clip in ("PT01_PR01-A_T1", "PT02_PR01-A_T1", "PT03_PR01-A_T1")
    ]
    write_jsonl(layout.windows_manifest, records)
    loaded, skipped = recorded_pose_windows(tmp_path, sample_fps=15)
    assert [w.window_id for w in loaded] == ["PT01_PR01-A_T1_R1"]
    assert loaded[0].poses.shape == (16, NUM_JOINTS, 2) and loaded[0].participant_id == "PT01"
    assert "missing" in skipped[0] and "no landmarks" in skipped[1]


torch = pytest.importorskip("torch")


def test_untrained_model_is_linear_interpolation_and_keeps_the_endpoints(windows):
    from language_guided_drawing_inbetweening.models.pose_inbetween import (
        PoseInbetweener,
        linear_inbetween,
        plan_progress,
    )

    window = windows[0]
    start, end = window.poses[0], window.poses[-1]
    model = PoseInbetweener()
    assert np.allclose(
        model.generate(start, end, window.plan), linear_inbetween(start, end), atol=1e-5
    )
    torch.nn.init.normal_(model.head.weight, std=0.5)  # any weights at all
    output = model.generate(start, end, window.plan)
    assert np.allclose(output[0], start, atol=1e-6) and np.allclose(output[-1], end, atol=1e-6)
    assert not np.allclose(output[7], linear_inbetween(start, end)[7], atol=1e-3)

    progress = plan_progress(window.plan)
    assert progress.shape == (16, 5) and progress[0].max() == 0.0 and progress[-1].max() == 1.0
    assert plan_progress(None).sum() == 0.0


def test_reversed_plan_swaps_the_order_but_keeps_the_time_slots(windows):
    from language_guided_drawing_inbetweening.training.pose_stage import reversed_plan

    plan = next(w for w in windows if w.scenario_id == "PR08-A").plan
    flipped = reversed_plan(plan)
    assert flipped.action_order == plan.action_order[::-1]
    assert [e.span for e in flipped.events] == [e.span for e in plan.events]
    assert validate_plan(flipped) == []


def test_the_plan_is_what_makes_the_order_learnable(windows):
    """A short run on a subset: the plan model learns the order, the two controls cannot."""
    from language_guided_drawing_inbetweening.training.pose_stage import (
        TrainConfig,
        evaluate,
        model_generator,
        reversed_plan,
        train,
    )

    subset = [w for w in windows if w.scenario_id.split("-")[0] in ("PR03", "PR05", "PR07")]
    val = [w for w in subset if w.split is Split.VAL]
    config = TrainConfig(epochs=60, seed=0)

    plan_model = train(subset, "plan", config)
    with_plan = evaluate(val, model_generator(plan_model))
    assert with_plan.order_accuracy > 0.9
    flipped = evaluate(val, model_generator(plan_model), plan_of=lambda w: reversed_plan(w.plan))
    assert flipped.order_accuracy > 0.8  # it does what it is told, not what it has seen

    for control in ("endpoints", "shuffled"):
        model = train(subset, control, config)
        scores = evaluate(val, model_generator(model, use_plan=control != "endpoints"))
        assert scores.order_accuracy < 0.75, control  # A and B share their endpoints
        assert scores.joint_error > with_plan.joint_error
    with pytest.raises(ValueError):
        train(subset, "telepathy", config)
