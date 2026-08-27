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
