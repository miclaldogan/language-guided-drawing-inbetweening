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
    assert body["max_events"] == 3 and "travel" in body["regions"]
    crouch = next(a for a in body["actions"] if a["id"] == "crouch")
    assert crouch["conflicts_with"] == ["bow"]


def test_validate_accepts_a_good_plan_and_explains_a_bad_one(client):
    sign_up(client)
    good = {
        "source": "user",
        "events": [
            {"order": 1, "action": "hop_forward", "region": "travel"},
            {"order": 2, "action": "arms_up", "region": "arms"},
        ],
    }
    assert client.post("/api/plans/validate", json=good).json() == {"valid": True, "issues": []}

    bad = {"source": "user", "events": [{"order": 1, "action": "jump", "region": "torso"}]}
    result = client.post("/api/plans/validate", json=bad).json()
    assert result["valid"] is False
    assert result["issues"][0]["code"] == "unknown_action"
    assert result["issues"][0]["event_index"] == 0


def test_preview_proposes_a_plan_and_explains_refusals(client):
    sign_up(client)
    good = client.post("/api/plans/preview", json={"command_text": "Jump, then cheer."})
    assert good.status_code == 200
    plan = good.json()["plan"]
    assert [e["action"] for e in plan["events"]] == ["hop_forward", "arms_up"]
    unknown = client.post("/api/plans/preview", json={"command_text": "Fly away."})
    assert unknown.json()["error"]["code"] == "instruction_not_understood"
    clash = client.post("/api/plans/preview", json={"command_text": "Crouch, then bow."})
    assert clash.json()["error"]["code"] == "invalid_plan"
