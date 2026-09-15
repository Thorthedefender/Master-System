from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import server_integrated


class UpdateCenterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.old_state = server_integrated.UPDATE_STATE_DIR
        self.old_manifest = server_integrated.UPDATE_MANIFEST
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        server_integrated.UPDATE_STATE_DIR = self.root / "state"
        server_integrated.UPDATE_STATE_DIR.mkdir()
        server_integrated.UPDATE_MANIFEST = self.root / "manifest.json"
        server_integrated.UPDATE_MANIFEST.write_text(
            json.dumps(
                {
                    "schema": "MSC-UPDATE-MANIFEST-1.0",
                    "channel": "deploy-approved",
                    "desktop": {"version": "1.1.0"},
                    "android": {"version": "1.1.0"},
                    "runtime": {"health_gated": True},
                }
            ),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        server_integrated.UPDATE_STATE_DIR = self.old_state
        server_integrated.UPDATE_MANIFEST = self.old_manifest
        self.temp.cleanup()

    def test_not_connected_without_host_state(self) -> None:
        payload = server_integrated._update_status_payload()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["status"], "NOT_CONNECTED")
        self.assertFalse(payload["state_connected"])
        self.assertEqual(payload["manifest"]["desktop"]["version"], "1.1.0")
        self.assertFalse(payload["safety"]["host_exec_exposed"])

    def test_combines_checker_and_deployment_state(self) -> None:
        (server_integrated.UPDATE_STATE_DIR / "update-status.json").write_text(
            json.dumps(
                {
                    "status": "CURRENT",
                    "local_sha": "abc123",
                    "approved_sha": "abc123",
                    "checked_at_utc": "2026-09-15T12:00:00+00:00",
                    "detail": "Current",
                }
            ),
            encoding="utf-8",
        )
        (server_integrated.UPDATE_STATE_DIR / "deploy-state.json").write_text(
            json.dumps(
                {
                    "deployed_sha": "abc123",
                    "deployed_at_utc": "2026-09-15T11:59:00+00:00",
                    "health_url": "http://127.0.0.1:8010/api/health",
                }
            ),
            encoding="utf-8",
        )
        payload = server_integrated._update_status_payload()
        self.assertEqual(payload["status"], "CURRENT")
        self.assertTrue(payload["state_connected"])
        self.assertEqual(payload["runtime"]["deployed_sha"], "abc123")
        self.assertEqual(payload["runtime"]["approved_sha"], "abc123")
        self.assertTrue(payload["safety"]["rollback"])
        self.assertFalse(payload["safety"]["connector_mutation"])


if __name__ == "__main__":
    unittest.main()
