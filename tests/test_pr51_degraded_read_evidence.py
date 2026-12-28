"""Disposable read-only degraded-mode evidence regressions."""
import tempfile
import unittest
from pathlib import Path

from services.system.msc_master_degraded_policy import degraded_policy, independent_world_read
from services.fabric.msc_world_model import WorldModelStore


class DegradedReadEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.world = WorldModelStore(self.root / "world-model.sqlite3")
        self.world.observe(kind="service", name="fixture", state={"ok": True})
        self.row = {"store": "world-model.sqlite3", "status": "schema_readable"}
        self.failed = {"store": "master.db", "status": "unavailable"}

    def report(self, boot):
        result = degraded_policy("server_integrated", self.root, boot)
        self.assertFalse(result["grants_authority"])
        self.assertFalse(result["automatic_retry_or_fallback_write"])
        self.assertEqual(result["local_mutation"], "hold_during_degraded_boot")
        return result

    def test_conflicting_and_duplicate_world_observations_hold(self):
        for rows in ([self.row, {**self.row, "status": "missing"}],
                     [self.row, self.row]):
            with self.subTest(rows=rows):
                self.assertFalse(independent_world_read("server_integrated", self.root,
                                 {"stage": "degraded", "stores": rows}))
                self.assertEqual(self.report({"stage":"degraded","stores": rows})[
                    "independent_world_read_reason"], "conflicting_store_observations")

    def test_malformed_observation_is_held_without_exception_or_value_echo(self):
        for boot in (None, {"stage":"degraded","stores": None},
                     {"stage":"degraded","stores":[self.row, "synthetic-marker"]},
                     {"stage":"degraded","stores":[self.row, {"store":"master.db","status":3}]}):
            with self.subTest(boot=boot):
                result=self.report(boot)
                self.assertFalse(result["independent_world_read_available"])
                self.assertNotIn("synthetic-marker", str(result))

    def test_oversize_observation_held(self):
        report=self.report({"stage":"degraded", "stores":[self.row]+[
            {"store": f"fixture-{i}", "status":"unavailable"} for i in range(128)]})
        self.assertFalse(report["independent_world_read_available"])

    def test_unaffected_world_reads_only_with_unique_positive_evidence(self):
        before=(self.root/"world-model.sqlite3").read_bytes()
        report=self.report({"stage":"degraded", "stores":[self.failed,self.row]})
        self.assertTrue(report["independent_world_read_available"])
        self.assertEqual(report["independent_world_read_reason"], "recorded_schema_readable_path_present")
        self.assertEqual(self.world.state()["summary"]["entities"],1)
        self.assertEqual(before,(self.root/"world-model.sqlite3").read_bytes())
        missing=self.report({"stage":"degraded","stores":[self.failed]})
        self.assertFalse(missing["independent_world_read_available"])
        self.assertEqual(missing["independent_world_read_reason"], "world_schema_not_observed_readable")

    def test_stopped_or_unrecognized_stage_never_eligible(self):
        for stage in ("stopping","synthetic-marker", None):
            report=self.report({"stage":stage, "stores":[self.row]})
            self.assertFalse(report["independent_world_read_available"])
            self.assertNotIn("synthetic-marker",str(report))
