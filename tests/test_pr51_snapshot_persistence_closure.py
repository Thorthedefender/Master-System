"""Declared local snapshot persistence; disposable records, no connected services."""
import ast
from contextlib import closing
from pathlib import Path
import tempfile
import unittest

from services.fabric.msc_world_model import WorldModelStore

ROOT = Path(__file__).resolve().parents[1]


class SnapshotPersistenceClosureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "fixture.db"
        self.world = WorldModelStore(self.path)
        self.assertIsNone(self.world.fabric)
        self.assertIsNone(self.world.memory)

    def test_reopen_preserves_committed_rows_not_uncommitted_changes(self):
        entity = self.world.observe(kind="fixture", name="record", state={"value": 7})["entity"]
        before = self.world.state()
        with closing(self.world._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE world_entities SET state_json='{}' WHERE entity_id=?", (entity["entity_id"],))
            # Closing an uncommitted connection discards both row and revision changes.
        after = WorldModelStore(self.path).state()
        self.assertEqual(after["snapshot"]["revision"], before["snapshot"]["revision"])
        self.assertEqual(after["snapshot"]["restored_revision"], before["snapshot"]["revision"])
        self.assertEqual(after["entities"][0]["state"], {"value": 7})
        self.assertEqual(after["events"], before["events"])
        self.assertFalse(after["snapshot"]["restored_evidence_is_current"])
        self.assertFalse(after["snapshot"]["freshness_verified"])

    def test_committed_changes_survive_multiple_reopens_and_invalidate_prior_revision(self):
        initial = self.world.state()["snapshot"]["revision"]
        self.world.observe(kind="fixture", name="record", state={"value": 1})
        first = WorldModelStore(self.path)
        prior = first.state()["snapshot"]["revision"]
        first.observe(kind="fixture", name="record", state={"value": 2}, expected_revision=prior)
        for _ in range(2):
            restored = WorldModelStore(self.path)
            report = restored.state()
            self.assertGreater(report["snapshot"]["revision"], prior)
            self.assertEqual(report["snapshot"]["restored_revision"], report["snapshot"]["revision"])
            self.assertEqual(report["entities"][0]["state"], {"value": 2})
            self.assertFalse(restored.revision_matches(initial))
            self.assertFalse(restored.revision_matches(prior))
            self.assertFalse(report["snapshot"]["freshness_verified"])

    def test_bounded_projection_is_deterministic_and_reports_full_count(self):
        ts = "2020-01-01T00:00:00+00:00"
        with closing(self.world._connect()) as db, db:
            db.executemany("INSERT INTO world_entities VALUES(?,?,?,?,?,?,?,?,?,?)",
                           [(f"e{i:03d}", "fixture", f"row{i:03d}", "{}", .8, .5, None, None, ts, ts)
                            for i in range(205)])
        restored = WorldModelStore(self.path)
        for limit, actual in ((0, 1), (3, 3), (1000, 200)):
            report = restored.state(limit=limit)
            self.assertEqual(report["snapshot"]["bounded_row_limit"], actual)
            self.assertEqual(report["summary"]["entities"], 205)
            self.assertEqual([row["entity_id"] for row in report["entities"]],
                             [f"e{i:03d}" for i in range(actual)])

    def test_read_projection_does_not_advance_persisted_revision(self):
        self.world.observe(kind="fixture", name="record", state={"value": 1})
        rev = self.world.state()["snapshot"]["revision"]
        for _ in range(3):
            report = self.world.state()
            self.assertEqual(report["snapshot"]["schema"], "MSC-WORLD-SNAPSHOT-1.0")
            self.assertTrue(report["snapshot"]["atomic_within_world_store"])
            self.assertFalse(report["snapshot"]["cross_store_atomic"])
            self.assertTrue(self.world.revision_matches(rev))
        self.assertEqual(WorldModelStore(self.path).state()["snapshot"]["revision"], rev)

    def test_native_read_wiring_is_static_and_does_not_claim_freshness(self):
        native = ast.parse((ROOT / "server_integrated.py").read_text())
        route = next(n for n in ast.walk(native) if isinstance(n, ast.If)
                     and ast.unparse(n.test) == "parsed.path == '/api/world/state'")
        self.assertIn("WORLD_STORE.state(limit=limit)", ast.unparse(route))
        source = ast.parse((ROOT / "services/fabric/msc_world_model.py").read_text())
        method = next(n for n in ast.walk(source) if isinstance(n, ast.FunctionDef) and n.name == "state")
        self.assertIn("mode=ro", ast.unparse(method))
        self.assertIn("'BEGIN'", ast.unparse(method))


if __name__ == "__main__":
    unittest.main()
