import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_registry import (
    RelationalCalibrationRegistry,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class RelationalCalibrationRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        relation = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="A ↔ B",
        )
        self.relation_id = relation["relation_id"]
        self.registry = RelationalCalibrationRegistry(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def add_event(self, suffix):
        return self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref=f"artifact-{suffix}",
            source_revision_id=f"sha-{suffix}",
            evidence_unit_id=f"message-{suffix}",
            event_time=f"2026-09-15T12:0{suffix}:00-05:00",
            available_to_engine_at=f"2026-09-15T12:0{suffix}:00-05:00",
            source_tier="tier1",
            modality="message",
            summary=f"event {suffix}",
        )

    def create_profile(self, version="cal-1", horizon=0, payload=None):
        return self.registry.create_profile(
            relation_id=self.relation_id,
            version=version,
            semantic_schema="MSC-RS-ACTION-SEM-1",
            payload=payload or {
                "historical_frontiers": {"S": "S5"},
                "current_frontiers": {"S": "S1"},
                "initiator_alpha": {
                    "ACTOR_A_INIT": 3.25,
                    "ACTOR_B_INIT": 0.5,
                    "MUTUAL": 0.25,
                },
            },
            source_kind="migration_artifact",
            source_ref=f"learning-thor:{version}",
            source_tier="tier2",
            evidence_horizon_sequence=horizon,
        )

    def test_profile_requires_explicit_promotion_and_supersedes_prior(self):
        first = self.create_profile("cal-1")
        self.assertEqual(first["status"], "candidate")
        self.assertIsNone(self.registry.current_profile(self.relation_id))

        promoted = self.registry.promote_profile(first["profile_id"])
        self.assertEqual(promoted["status"], "promoted")
        self.assertEqual(
            self.registry.current_profile(self.relation_id)["profile_id"],
            first["profile_id"],
        )

        second = self.create_profile("cal-2")
        self.registry.promote_profile(second["profile_id"])
        current = self.registry.current_profile(self.relation_id)
        self.assertEqual(current["profile_id"], second["profile_id"])

        with self.store.connect() as con:
            previous = con.execute(
                """
                SELECT status FROM relational_calibration_profiles
                WHERE profile_id=?
                """,
                (first["profile_id"],),
            ).fetchone()
        self.assertEqual(previous["status"], "superseded")

    def test_invalid_nonmonotonic_lattice_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "monotonic"):
            self.create_profile(
                payload={
                    "s_lattice": [
                        {"level": "S1", "low": 0.2, "central": 0.3, "high": 0.4},
                        {"level": "S2", "low": 0.1, "central": 0.5, "high": 0.6},
                    ]
                }
            )

    def test_evidence_fingerprint_tracks_immutable_source_horizon(self):
        first = self.add_event("1")
        fp1 = self.registry.evidence_fingerprint(self.relation_id)
        self.assertEqual(fp1["event_count"], 1)
        self.assertEqual(fp1["horizon_sequence"], first["ingest_sequence"])

        self.add_event("2")
        fp2 = self.registry.evidence_fingerprint(self.relation_id)
        self.assertEqual(fp2["event_count"], 2)
        self.assertNotEqual(fp1["sha256"], fp2["sha256"])

        frozen = self.registry.evidence_fingerprint(
            self.relation_id,
            through_sequence=first["ingest_sequence"],
        )
        self.assertEqual(frozen["sha256"], fp1["sha256"])

    def test_simulation_is_persisted_as_model_output_not_evidence(self):
        event = self.add_event("1")
        profile = self.create_profile(
            "cal-sim",
            horizon=event["ingest_sequence"],
        )
        self.registry.promote_profile(profile["profile_id"])

        before = self.store.state(self.relation_id)["summary"]
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=2_000,
            test_mode=True,
        )
        after = self.store.state(self.relation_id)["summary"]

        self.assertTrue(result["ok"])
        self.assertFalse(result["result"]["release_valid"])
        self.assertEqual(result["mutations"]["evidence"], False)
        self.assertEqual(result["mutations"]["gates"], False)
        self.assertEqual(result["mutations"]["wall"], False)
        self.assertEqual(result["mutations"]["profile_promoted"], False)
        self.assertEqual(before["events"], after["events"])
        self.assertEqual(before["gates"], after["gates"])
        self.assertEqual(before["snapshots"], after["snapshots"])

        runs = self.registry.simulation_runs(self.relation_id)
        self.assertEqual(len(runs), 1)
        self.assertEqual(
            runs[0]["simulation_run_id"],
            result["simulation_run_id"],
        )
        self.assertFalse(runs[0]["release_valid"])

    def test_simulation_requires_promoted_profile(self):
        self.create_profile("candidate-only")
        with self.assertRaisesRegex(ValueError, "no promoted calibration profile"):
            self.registry.run_simulation(
                self.relation_id,
                simulation_count=100,
                test_mode=True,
            )


if __name__ == "__main__":
    unittest.main()
