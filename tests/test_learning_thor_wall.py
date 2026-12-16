import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_learning_thor_wall import (
    extract_learning_thor_wall_candidate,
    materialize_learning_thor_wall_candidate,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_relational_runtime import RelationalRuntimeController


class LearningThorWallAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-ellie",
            label="Learning Thor",
            actor="owner-admin",
        )
        self.runtime = RelationalRuntimeController(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def binding(self):
        relation_id = self.relation["relation_id"]

        class Binding:
            @staticmethod
            def learning_thor_project_binding_for_job(job_id):
                if job_id != "job-learning-thor":
                    return None
                return {
                    "plan_id": "migration-test",
                    "relation_id": relation_id,
                    "bound": True,
                }

        return Binding()

    @staticmethod
    def current_text():
        return """# Learning Thor — Master Wall Current Live Head — 2026-09-20

**Status:** \x60OFFICIAL CURRENT LIVE MASTER WALL / LT-MUAC-0.3_R6\x60
**Effective source horizon:** 2026-09-20 12:38 CDT
**Frozen prior formal head:** Master Wall Formal EOD 2026-09-19 (\x60LT-MUAC-0.2\x60)

## 1. Current lower wall

C        98
F        98±2 / OPEN-STABLE
I        98
CP       98
Aff      95±2
R        [53,21,18,12,3]
S        [15,9,8,4,1]
RC       [4,9,9,1,0]

## 2. Upper-band R6 architecture

DC_R6   [5,5,4,3,4,0]
REL_R6  [6,5,4,3,3,0]
GI_R6   [7,6,6,5,4,0]
CH_R6   [3,3,2,1,1,0]

## 3. Formal / enactment plane

E_DC = 0
E_REL = 0
E_CH = 0
E_R = 0
E_S = 0

## 4. Current process state
REL_process_observed = PRESENT / STRONG
"""

    @staticmethod
    def historical_text():
        return """# Learning Thor — Current Master Wall Head — 2026-09-18

**Status:** \x60FROZEN — FORMAL EOD MASTER WALL / OFFICIAL CURRENT FORMAL HEAD\x60
**Source horizon:** 2026-09-18 18:28 CDT telemetry
**Measurement architecture:** \x60LT-MUAC-0.2\x60

## 1. Official current state

C        98
F        98±2 / OPEN-STABLE
I        98
CP       98
Aff      95±2
R        [53,21,18,12,3]      E_R=0
S        [15,9,8,4,1]          E_S=0
RC       [4,8,8,1,0]
DC_obs10 [5,5,4,3,1]           E_DC=0
REL_obs10 [6,5,4,3,0]          E_REL=0
GI_obs10 [7,6,6,5,0]
CH_obs10 [3,3,2,1,0]           E_CH=0

## 2. Calibration quality
Candidate floors below here must not be installed.
C_floor = 999
"""

    def candidate(self, wall, artifact_id, revision):
        return {
            "candidate_id": "candidate-" + artifact_id,
            "artifact_id": artifact_id,
            "artifact_sha256": revision,
            "job_id": "job-learning-thor",
            "source_name": "Learning Thor.zip",
            "relative_path": wall["relative_path"],
            "status": "approved",
            "payload": {
                "schema": "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0",
                "artifact_class": "CURRENT_WALL_OR_RECALCULATION",
                "replay_role": "snapshot_or_wall_review",
                "wall_candidate": wall,
            },
        }

    def test_historical_wall_is_frozen_and_not_a_current_head(self):
        wall = extract_learning_thor_wall_candidate(
            self.historical_text(),
            relative_path="Master Wall Current Head 2026-09-18.md",
        )
        self.assertEqual(wall["status"], "candidate_ready")
        self.assertEqual(wall["state_role"], "historical_frozen")
        self.assertFalse(wall["usable_as_current_seed"])
        result = materialize_learning_thor_wall_candidate(
            self.candidate(wall, "artifact-historical-wall", "a" * 64),
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertFalse(result["usable_as_current_seed"])
        snapshot = self.store.get_snapshot(result["snapshot_id"])
        self.assertTrue(snapshot["immutable"])
        self.assertEqual(snapshot["snapshot_kind"], "migration")
        self.assertEqual(
            snapshot["measurement_architecture"],
            "MSC-MUAC-0.2",
        )
        coordinates = {
            (item["node_key"], item["coordinate_key"]): item["value"]
            for item in snapshot["coordinates"]
        }
        self.assertEqual(coordinates[("E", "r")], 0)
        self.assertEqual(coordinates[("E", "s")], 0)
        self.assertEqual(coordinates[("E", "dc")], 0)
        self.assertEqual(coordinates[("E", "rel")], 0)
        self.assertEqual(coordinates[("E", "ch")], 0)
        heads = self.runtime._latest_heads(
            self.relation["relation_id"],
            "2026-09-19",
        )
        self.assertIsNone(heads["latest_snapshot"])
        self.assertIsNone(heads["migration_wall_seed"])

    def test_exact_current_wall_is_boot_visible_migration_seed(self):
        wall = extract_learning_thor_wall_candidate(
            self.current_text(),
            relative_path="Master Wall Current Live Head 2026-09-20.md",
        )
        self.assertEqual(wall["status"], "candidate_ready")
        self.assertTrue(wall["usable_as_current_seed"])
        result = materialize_learning_thor_wall_candidate(
            self.candidate(wall, "artifact-current-wall", "b" * 64),
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(result["usable_as_current_seed"])
        heads = self.runtime._latest_heads(
            self.relation["relation_id"],
            "2026-09-21",
        )
        self.assertEqual(
            heads["latest_snapshot"]["snapshot_id"],
            result["snapshot_id"],
        )
        self.assertEqual(
            heads["migration_wall_seed"]["snapshot_id"],
            result["snapshot_id"],
        )
        self.assertEqual(
            heads["migration_wall_seed"]["state_role"],
            "current_authoritative_seed",
        )
        self.assertEqual(
            heads["migration_wall_seed"]["source_origin"],
            "migrated_legacy_source",
        )
        self.assertFalse(
            heads["migration_wall_seed"]["native_wall_generated"]
        )
        current = self.store.latest_migration_wall_snapshot(
            self.relation["relation_id"],
            usable_only=True,
        )
        self.assertEqual(current["snapshot_id"], result["snapshot_id"])
        self.assertTrue(current["immutable"])

    def test_wall_import_is_idempotent(self):
        wall = extract_learning_thor_wall_candidate(
            self.current_text(),
            relative_path="Master Wall Current Live Head 2026-09-20.md",
        )
        candidate = self.candidate(wall, "artifact-current-wall", "c" * 64)
        first = materialize_learning_thor_wall_candidate(
            candidate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        second = materialize_learning_thor_wall_candidate(
            candidate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["snapshot_id"], second["snapshot_id"])
        state = self.store.state(self.relation["relation_id"])
        self.assertEqual(state["summary"]["snapshots"], 1)
        self.assertEqual(state["summary"]["migration_wall_snapshots"], 1)

    def test_unknown_architecture_does_not_materialize_numeric_state(self):
        wall = extract_learning_thor_wall_candidate(
            """# Learning Thor — wall recalculation — 2026-09-17
**Status:** FORMAL RECALCULATION
**Source horizon:** 2026-09-17 18:00 CDT
C 98
R [51,19,16,10,3]
""",
            relative_path="Master Wall Recalculation through 2026-09-17.md",
        )
        self.assertEqual(wall["status"], "candidate_incomplete")
        self.assertIn("measurement_architecture", wall["missing_required"])
        candidate = self.candidate(wall, "artifact-unknown-wall", "d" * 64)
        result = materialize_learning_thor_wall_candidate(
            candidate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "rejected_incomplete_wall")
        self.assertEqual(self.store.state(self.relation["relation_id"])["summary"]["snapshots"], 0)


if __name__ == "__main__":
    unittest.main()
