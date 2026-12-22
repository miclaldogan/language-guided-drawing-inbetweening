import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "user_study", Path(__file__).parents[1] / "scripts/evaluation/user_study.py"
)
user_study = importlib.util.module_from_spec(spec)
spec.loader.exec_module(user_study)


def row(code, done, score):
    return (
        {"kod": code}
        | {t: done for t in user_study.TASKS}
        | {f"{t}_s": "30" for t in user_study.TASKS}
        | {s: score for s in user_study.STATEMENTS}
    )


def test_summary_counts_people_tasks_and_means():
    out = user_study.summarise([row("K01", "1", "4"), row("K02", "0", "2")])
    assert out["people"] == 2 and out["mean"] == 3.0
    assert out["tasks"]["g1"] == {"done": 1, "median_s": 30.0}
    assert out["interval"][0] <= 3.0 <= out["interval"][1]


def test_an_answer_outside_the_scale_is_refused():
    with pytest.raises(ValueError, match="K01"):
        user_study.summarise([row("K01", "1", "6")])
