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
        self.old_cache = server_integrated.UPDATE_CACHE_DIR
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        server_integrated.UPDATE_STATE_DIR = self.root / "state"
        server_integrated.UPDATE_STATE_DIR.mkdir()
        server_integrated.UPDATE_CACHE_DIR = self.root / "cache"
        server_integrated.UPDATE_CACHE_DIR.mkdir()
        server_integrated.UPDATE_MANIFEST = self.root / "manifest.json"
        server_integrated.UPDATE_MANIFEST.write_text(
            json.dumps(
                {
                    "schema": "MSC-UPDATE-MANIFEST-1.0",
                    "channel": "deploy-approved",
                    "desktop": {"version": "1.2.0"},
                    "android": {"version": "1.2.0"},
                    "runtime": {"health_gated": True},
                }
            ),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        server_integrated.UPDATE_STATE_DIR = self.old_state
        server_integrated.UPDATE_MANIFEST = self.old_manifest
        server_integrated.UPDATE_CACHE_DIR = self.old_cache
        self.temp.cleanup()

    def test_not_connected_without_host_state(self) -> None:
        payload = server_integrated._update_status_payload()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["status"], "NOT_CONNECTED")
        self.assertFalse(payload["state_connected"])
        self.assertEqual(payload["manifest"]["desktop"]["version"], "1.2.0")
        self.assertFalse(payload["safety"]["host_exec_exposed"])
        self.assertTrue(payload["safety"]["client_cache_read_only"])
        self.assertFalse(payload["clients"]["desktop"]["available"])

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

    def test_reports_exact_deployment_failure_phase(self) -> None:
        (server_integrated.UPDATE_STATE_DIR / "update-status.json").write_text(
            json.dumps(
                {
                    "status": "ERROR",
                    "local_sha": "old123",
                    "approved_sha": "new456",
                    "checked_at_utc": "2026-09-27T12:00:00+00:00",
                    "detail": "deployment failed",
                }
            ),
            encoding="utf-8",
        )
        (server_integrated.UPDATE_STATE_DIR / "deploy-state.json").write_text(
            json.dumps(
                {
                    "deployed_sha": "old123",
                    "deployed_at_utc": "2026-09-27T12:00:00+00:00",
                    "status": "ROLLED_BACK",
                    "failure_phase": "readiness",
                    "detail": "Unraid post-deploy readiness check failed",
                }
            ),
            encoding="utf-8",
        )
        payload = server_integrated._update_status_payload()
        self.assertEqual(payload["status"], "ERROR")
        self.assertEqual(payload["runtime"]["deployment_status"], "ROLLED_BACK")
        self.assertEqual(
            payload["runtime"]["deployment_failure_phase"],
            "readiness",
        )
        self.assertIn(
            "readiness",
            payload["runtime"]["deployment_detail"].lower(),
        )

    def test_reports_prebuild_error_tail(self) -> None:
        (server_integrated.UPDATE_STATE_DIR / "update-status.json").write_text(
            json.dumps(
                {
                    "status": "ERROR",
                    "local_sha": "old123",
                    "approved_sha": "new456",
                    "detail": "deployment failed",
                }
            ),
            encoding="utf-8",
        )
        (server_integrated.UPDATE_STATE_DIR / "deploy-state.json").write_text(
            json.dumps(
                {
                    "deployed_sha": "old123",
                    "status": "PREBUILD_FAILED",
                    "failure_phase": "image_build",
                    "detail": "approved target failed during image_build",
                }
            ),
            encoding="utf-8",
        )
        (server_integrated.UPDATE_STATE_DIR / "prebuild.log").write_text(
            "step one\nMSC_CONNECTOR_INTERNAL_TOKEN: super-secret-value\n"
            "ERROR: python import failed\n",
            encoding="utf-8",
        )
        payload = server_integrated._update_status_payload()
        self.assertEqual(
            payload["runtime"]["deployment_failure_phase"],
            "image_build",
        )
        self.assertIn(
            "ERROR: python import failed",
            payload["runtime"]["prebuild_log_tail"],
        )
        self.assertNotIn(
            "super-secret-value",
            payload["runtime"]["prebuild_log_tail"],
        )
        self.assertIn(
            "[REDACTED]",
            payload["runtime"]["prebuild_log_tail"],
        )

    def test_reports_failed_target_rollback_and_redacted_runtime_diagnostics(self) -> None:
        (server_integrated.UPDATE_STATE_DIR / "update-status.json").write_text(
            json.dumps(
                {
                    "status": "FAILED_TARGET_QUARANTINED",
                    "local_sha": "a3f8e",
                    "approved_sha": "broken123",
                    "detail": "automatic retry suppressed",
                }
            ),
            encoding="utf-8",
        )
        (server_integrated.UPDATE_STATE_DIR / "deploy-state.json").write_text(
            json.dumps(
                {
                    "deployed_sha": "a3f8e",
                    "status": "ROLLED_BACK",
                    "failure_phase": "health",
                    "detail": "Master or Secure Connector health check failed",
                    "attempted_sha": "broken123",
                    "rollback_sha": "a3f8e",
                }
            ),
            encoding="utf-8",
        )
        (server_integrated.UPDATE_STATE_DIR / "deploy-failure-diagnostics.log").write_text(
            "attempted_sha=broken123\n"
            "MSC_CONNECTOR_INTERNAL_TOKEN: secret-value\n"
            "master-system exited with code 1\n",
            encoding="utf-8",
        )
        payload = server_integrated._update_status_payload()
        runtime = payload["runtime"]
        self.assertEqual(runtime["deployment_attempted_sha"], "broken123")
        self.assertEqual(runtime["deployment_rollback_sha"], "a3f8e")
        self.assertIn("master-system exited with code 1", runtime["deploy_failure_log_tail"])
        self.assertNotIn("secret-value", runtime["deploy_failure_log_tail"])
        self.assertIn("[REDACTED]", runtime["deploy_failure_log_tail"])

    def test_reports_connector_continuity_and_backup_safety_gates(self) -> None:
        (server_integrated.UPDATE_STATE_DIR / "connector-continuity.json").write_text(
            json.dumps(
                {
                    "ok": True,
                    "before_active": 2,
                    "after_active": 2,
                    "missing": [],
                }
            ),
            encoding="utf-8",
        )
        payload = server_integrated._update_status_payload()
        self.assertTrue(payload["connector_continuity"]["ok"])
        self.assertTrue(payload["runtime"]["connector_continuity_verified"])
        self.assertEqual(payload["runtime"]["active_devices_before"], 2)
        self.assertEqual(payload["runtime"]["active_devices_after"], 2)
        self.assertTrue(payload["safety"]["pre_update_backup"])
        self.assertTrue(payload["safety"]["connector_continuity_gate"])
        self.assertTrue(payload["safety"]["post_deploy_readiness_gate"])
        self.assertFalse(payload["safety"]["connector_mutation"])

    def test_staged_client_artifact_is_reported(self) -> None:
        target = server_integrated.UPDATE_CACHE_DIR / "desktop"
        target.mkdir()
        artifact = target / "MSC-Control-Center-1.2.0.exe"
        artifact.write_bytes(b"fake-exe-for-contract-test")
        target.joinpath("latest.json").write_text(
            json.dumps(
                {
                    "schema": "MSC-CLIENT-UPDATE-1.0",
                    "platform": "desktop",
                    "version": "1.2.0",
                    "filename": artifact.name,
                    "sha256": "a" * 64,
                    "size_bytes": artifact.stat().st_size,
                    "download_path": "/api/update/download/desktop",
                }
            ),
            encoding="utf-8",
        )
        payload = server_integrated._update_status_payload()
        desktop = payload["clients"]["desktop"]
        self.assertTrue(desktop["available"])
        self.assertEqual(desktop["version"], "1.2.0")
        self.assertEqual(desktop["download_url"], "/api/update/download/desktop")
        self.assertEqual(desktop["size_bytes"], artifact.stat().st_size)

    def test_rejects_unsafe_client_filename(self) -> None:
        target = server_integrated.UPDATE_CACHE_DIR / "android"
        target.mkdir()
        target.joinpath("latest.json").write_text(
            json.dumps(
                {
                    "platform": "android",
                    "version": "9.9.9",
                    "filename": "../escape.apk",
                    "sha256": "b" * 64,
                }
            ),
            encoding="utf-8",
        )
        info = server_integrated._client_artifact("android")
        self.assertFalse(info["available"])
        self.assertEqual(info["error"], "invalid_metadata")


if __name__ == "__main__":
    unittest.main()
