"""Run a real read-only CLI against known synthetic review-lease snapshots."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from ops.maintenance import msc_pr37_review_lease_migration_preflight as audit
from tests import test_pr37_autonomy_attempts as attempt_fixtures
from tests import test_pr37_autonomy_review_leases as lease_fixtures


class LeaseMigrationPreflightTests(unittest.TestCase):
    setUp = lease_fixtures.LeaseTests.setUp
    claim = lease_fixtures.LeaseTests.claim
    release = lease_fixtures.LeaseTests.release
    transition = lease_fixtures.LeaseTests.transition

    def inspect(self):
        self.con.commit()
        before = audit._digest(self.path)
        result = audit.preflight(self.path, before)
        self.assertEqual(audit._digest(self.path), before)
        self.assertFalse(audit._sidecars(self.path))
        self.assertFalse(result["deployment_permitted"])
        self.assertFalse(result["repair_performed"])
        self.assertTrue(result["offline_backup_digest_verified"])
        self.assertNotIn(self.task["task_id"], json.dumps(result))
        return result

    def test_valid_history_released_and_reopened(self):
        claim = self.claim()
        started = attempt_fixtures.AttemptTests.start(self, claim)
        attempt_fixtures.AttemptTests.ack(self, claim, started)
        task = self.release(claim)
        second = self.claim(task)
        self.release(second)
        result = self.inspect()
        self.assertTrue(result["reconciliation_clear"], result)
        self.assertEqual(result["counts"][audit.HISTORY], 2)
        self.assertFalse(result["hold_reasons"])
        self.assertNotIn(claim["token"], json.dumps(result))

    def test_legacy_head_holds_and_no_history_is_invented(self):
        claim = self.claim()
        self.release(claim)
        self.con.execute("DROP TABLE cognitive_autonomy_review_lease_history")
        result = self.inspect()
        self.assertFalse(result["reconciliation_clear"])
        self.assertFalse(result["history_schema_present"])
        self.assertEqual(result["legacy_unbound_task_count"], 1)
        self.assertIn("independent_lease_history_missing", result["hold_reasons"])

    def test_legacy_no_claims_allows_additive_schema_only(self):
        self.con.execute("DROP TABLE cognitive_autonomy_review_lease_history")
        result = self.inspect()
        self.assertTrue(result["reconciliation_clear"], result)
        self.assertFalse(result["history_schema_present"])
        self.assertFalse(result["deployment_permitted"])

    def test_existing_reservation_without_head_holds(self):
        self.transition("RESERVED", "review_reservation")
        result = self.inspect()
        self.assertIn("active_reservation_requires_review", result["hold_reasons"])
        self.assertIn("independent_lease_history_missing", result["hold_reasons"])

    def test_tampered_historical_receipt_holds_even_with_valid_latest(self):
        first = self.claim()
        queued = self.release(first)
        second = self.claim(queued)
        self.release(second)
        self.con.execute("UPDATE cognitive_autonomy_review_lease_history SET receipt_json='{}' WHERE generation=1")
        result = self.inspect()
        self.assertEqual(result["invalid_lease_task_count"], 1)
        self.assertIn("lease_history_binding_invalid", result["hold_reasons"])

    def test_open_attempt_requires_manual_review(self):
        claim = self.claim()
        attempt_fixtures.AttemptTests.start(self, claim)
        result = self.inspect()
        self.assertEqual(result["pending_attempt_count"], 1)
        self.assertIn("pending_attempt_requires_review", result["hold_reasons"])

    def test_corrupt_ack_holds_even_after_release(self):
        claim = self.claim()
        start = attempt_fixtures.AttemptTests.start(self, claim)
        attempt_fixtures.AttemptTests.ack(self, claim, start)
        self.release(claim)
        self.con.execute("UPDATE cognitive_autonomy_attempt_acks SET receipt_json='{}'")
        result = self.inspect()
        self.assertEqual(result["invalid_attempt_count"], 1)
        self.assertIn("attempt_history_binding_invalid", result["hold_reasons"])

    def test_backup_digest_and_sidecar_gates(self):
        self.con.commit()
        before = audit._digest(self.path)
        self.assertEqual(audit.preflight(self.path, "a" * 64)["hold_reasons"], ["backup_digest_mismatch"])
        sidecar = Path(str(self.path) + "-wal")
        sidecar.write_bytes(b"synthetic sidecar")
        self.addCleanup(sidecar.unlink, missing_ok=True)
        self.assertEqual(audit.preflight(self.path, before)["hold_reasons"], ["backup_sidecar_present"])

    def test_unrelated_database_does_not_pass_scope(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "other.db"
            with sqlite3.connect(path) as con:
                con.execute("CREATE TABLE unrelated(id INTEGER)")
            result = audit.preflight(path, audit._digest(path))
        self.assertFalse(result["reconciliation_clear"])
        self.assertEqual(result["hold_reasons"], ["review_scope_unavailable"])

    def test_cli_exit_codes_and_exact_backup_readonly(self):
        self.con.commit()
        before = audit._digest(self.path)
        command = [sys.executable, "-m", "ops.maintenance.msc_pr37_review_lease_migration_preflight",
                   "--backup", str(self.path), "--expected-sha256", before, "--confirm-offline-copy"]
        success = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(success.returncode, 0, success.stdout + success.stderr)
        self.assertTrue(json.loads(success.stdout)["reconciliation_clear"])
        self.transition_after_commit()
        before = audit._digest(self.path)
        command[-2] = before
        held = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(held.returncode, 2, held.stdout + held.stderr)
        self.assertFalse(json.loads(held.stdout)["reconciliation_clear"])
        self.assertEqual(audit._digest(self.path), before)

    def test_oversize_receipt_is_held_before_readback(self):
        self.claim()
        self.con.execute("UPDATE cognitive_autonomy_review_leases SET receipt_json=?", ("x" * 65537,))
        result = self.inspect()
        self.assertEqual(result["hold_reasons"], ["review_receipt_size_or_type_invalid"])

    def test_orphan_foreign_key_evidence_is_held(self):
        self.con.commit()
        self.con.execute("PRAGMA foreign_keys=OFF")
        self.con.execute("INSERT INTO cognitive_autonomy_attempt_acks VALUES(?, ?)", ("orphan", "{}"))
        self.con.commit()
        pinned = audit._digest(self.path)
        result = audit.preflight(self.path, pinned)
        self.assertEqual(result["hold_reasons"], ["sqlite_foreign_key_violation"])
        self.assertEqual(audit._digest(self.path), pinned)
        self.assertNotIn("orphan", json.dumps(result))

    def test_cli_requires_explicit_offline_confirmation(self):
        self.con.commit()
        pinned = audit._digest(self.path)
        result = subprocess.run(
            [sys.executable, "-m", "ops.maintenance.msc_pr37_review_lease_migration_preflight",
             "--backup", str(self.path), "--expected-sha256", pinned],
            capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn("--confirm-offline-copy", result.stderr)
        self.assertEqual(audit._digest(self.path), pinned)

    def transition_after_commit(self):
        self.con.execute("BEGIN IMMEDIATE")
        self.transition("RESERVED", "review_reservation")
        self.con.commit()
