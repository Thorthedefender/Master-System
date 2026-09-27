import json, tempfile
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parents[1]))
import server

def test_health():
    status, body = server.api_payload("/api/health","GET")
    assert status == 200 and body["ok"] is True

def test_status_is_real_snapshot():
    status, body = server.api_payload("/api/master/status","GET")
    assert status == 200
    assert body["current_slice"] == "v015-p3-s8"
    assert body["safe_mode"] is True

def test_apps_are_discovered_from_files():
    status, body = server.api_payload("/api/master/apps","GET")
    assert status == 200
    assert any(x["route"] == "/master" for x in body["items"])
    assert any(x["route"] == "/master/dev" for x in body["items"])

def test_decision_validation():
    status, body = server.api_payload("/api/master/decisions","POST",{"action":"invalid"})
    assert status == 400

def test_saved_proposal_can_be_approved_by_owner_decision():
    status, created = server.api_payload(
        "/api/master/proposals",
        "POST",
        {
            "title": "Hotfix decision regression",
            "summary": "Owner must be able to approve a saved proposal.",
            "risk": "low",
            "target": "test:decision",
        },
    )
    assert status == 201
    proposal_id = created["item"]["id"]
    status, decided = server.api_payload(
        f"/api/master/proposals/{proposal_id}/decision",
        "POST",
        {"action": "approve", "note": "owner approved"},
    )
    assert status == 200
    assert decided["item"]["status"] == "approved"
    assert decided["decision"]["action"] == "approve"
    assert decided["execution_performed"] is False
