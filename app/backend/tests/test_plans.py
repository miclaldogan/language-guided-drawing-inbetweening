"""FR-04 and FR-05: vocabulary and plan validation."""

from __future__ import annotations

from language_guided_drawing_inbetweening.plan import ACTIONS

from helpers import sign_up


def test_plan_endpoints_require_sign_in(client):
    assert client.get("/api/plans/vocabulary").status_code == 401


def test_vocabulary_lists_every_trained_action(client):
    sign_up(client)
    body = client.get("/api/plans/vocabulary").json()
    assert {action["id"] for action in body["actions"]} == set(ACTIONS)
    assert body["max_events"] == 3 and "gaze" in body["regions"]
    surprise = next(a for a in body["actions"] if a["id"] == "surprise")
    assert surprise["conflicts_with"] == ["eyes_close"]


def test_validate_accepts_a_good_plan_and_explains_a_bad_one(client):
    sign_up(client)
    good = {
        "source": "user",
        "events": [
            {"order": 1, "action": "smile", "region": "expression"},
            {"order": 2, "action": "right_hand_raise", "region": "right_arm"},
        ],
    }
    assert client.post("/api/plans/validate", json=good).json() == {"valid": True, "issues": []}

    bad = {"source": "user", "events": [{"order": 1, "action": "jump", "region": "torso"}]}
    result = client.post("/api/plans/validate", json=bad).json()
    assert result["valid"] is False
    assert result["issues"][0]["code"] == "unknown_action"
    assert result["issues"][0]["event_index"] == 0


def test_preview_reports_that_the_interpreter_is_not_available(client):
    sign_up(client)
    response = client.post("/api/plans/preview", json={"command_text": "Smile, then wave."})
    assert response.status_code == 501
    assert response.json()["error"]["code"] == "interpreter_unavailable"
