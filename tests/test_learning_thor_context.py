import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_learning_thor_context import (
    CANDIDATE_SCHEMA,
    FEATURE_TYPE,
    extract_learning_thor_longitudinal_report_candidate,
    materialize_learning_thor_longitudinal_report,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class LearningThorContextAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.relational = RelationalCalibrationStore(
            root / "relational.sqlite3"
        )
        self.relation = self.relational.create_relation(
            person_a_id="person-thor",
            person_b_id="person-ellie",
            label="Learning Thor",
            actor="owner-admin",
        )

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
                    "actor_person_id": "person-thor",
                    "counterpart_person_id": "person-ellie",
                    "bound": True,
                }

        return Binding()

    @staticmethod
    def report_text():
        return (
            "# Learning Thor — Daily Growth Tracker — 2026-09-13\n\n"
            "## User Longitudinal Report\n"
            "Across the last several weeks I have usually returned to ordinary "
            "work and home routines after relational uncertainty. I am reporting "
            "that pattern from memory; it is not a direct observation of Ellie.\n\n"
            "## Current-day notes\n"
            "No additional direct counterpart evidence is asserted here.\n"
        )

    def candidate(self):
        candidate = extract_learning_thor_longitudinal_report_candidate(
            self.report_text(),
            relative_path="Daily Growth Tracker 2026-09-13.md",
        )
        self.assertIsNotNone(candidate)
        return candidate

    def observation(self):
        return {
            "observation_id": "observation-longitudinal-1",
            "source_id": "source-longitudinal-1",
            "feature_type": FEATURE_TYPE,
            "review_state": "approved",
            "value": {
                "relative_path": "Daily Growth Tracker 2026-09-13.md",
                "longitudinal_report_candidate": self.candidate(),
            },
        }

    @staticmethod
    def source():
        return {
            "source_id": "source-longitudinal-1",
            "source_kind": "ingest_artifact",
            "source_ref": "artifact-longitudinal-1",
            "person_id": "person-thor",
            "metadata": {
                "job_id": "job-learning-thor",
                "domain": "growth",
            },
        }

    def test_explicit_report_extracts_as_tier2_without_hidden_state_authority(self):
        candidate = self.candidate()
        self.assertEqual(candidate["schema"], CANDIDATE_SCHEMA)
        self.assertEqual(candidate["status"], "candidate_ready")
        self.assertEqual(candidate["source_date"], "2026-09-13")
        self.assertEqual(candidate["source_tier"], "tier2")
        self.assertEqual(
            candidate["source_tier_assignment"]["normalized_tier"],
            "tier2",
        )
        self.assertEqual(
            candidate["source_tier_assignment"]["basis"],
            "direct_report_or_context",
        )
        self.assertTrue(candidate["report_text_exact_within_section"])
        self.assertFalse(candidate["authoritative"])
        self.assertFalse(candidate["direct_observation"])
        self.assertFalse(candidate["hidden_state_truth"])
        self.assertFalse(candidate["counterpart_state_mutation"])
        self.assertFalse(candidate["wall_state_mutation"])
        self.assertFalse(candidate["gate_state_mutation"])
        self.assertFalse(candidate["calibration_state_mutation"])
        self.assertFalse(candidate["may_independently_raise_r_or_s"])
        self.assertFalse(candidate["may_prove_romance"])
        self.assertFalse(candidate["may_prove_exclusivity"])
        self.assertFalse(candidate["may_prove_partner_choice"])
        self.assertFalse(candidate["may_prove_consent"])
        self.assertTrue(
            candidate["corroboration_required_for_stronger_claims"]
        )

    def test_unlabeled_tracker_prose_is_not_guessed_into_manual_report(self):
        candidate = extract_learning_thor_longitudinal_report_candidate(
            (
                "# Learning Thor — Daily Growth Tracker — 2026-09-13\n\n"
                "Ordinary tracker prose mentions several weeks of behavior, "
                "but no explicit report/manual-context marker is present.\n"
            ),
            relative_path="Daily Growth Tracker 2026-09-13.md",
        )
        self.assertIsNone(candidate)

    def test_approved_report_materializes_only_as_context_manual_tier2(self):
        result = materialize_learning_thor_longitudinal_report(
            self.observation(),
            source=self.source(),
            migration_store=self.binding(),
            relational_store=self.relational,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertFalse(result["deduplicated"])
        self.assertEqual(result["source_tier"], "tier2")
        self.assertTrue(result["writes"]["context_manual_prior"])
        self.assertFalse(result["writes"]["direct_observation"])
        self.assertFalse(result["writes"]["relational_evidence_event"])
        self.assertFalse(result["writes"]["action_observation"])
        self.assertFalse(result["writes"]["wall_state"])
        self.assertFalse(result["writes"]["gate_state"])
        self.assertFalse(result["writes"]["calibration_state"])
        self.assertFalse(result["writes"]["counterpart_hidden_state"])

        with self.relational.connect() as c:
            context_rows = c.execute(
                """
                SELECT * FROM context_records
                WHERE relation_id=?
                """,
                (self.relation["relation_id"],),
            ).fetchall()
            evidence_count = c.execute(
                "SELECT COUNT(*) AS n FROM evidence_events WHERE relation_id=?",
                (self.relation["relation_id"],),
            ).fetchone()["n"]
            action_count = c.execute(
                "SELECT COUNT(*) AS n FROM action_observations WHERE relation_id=?",
                (self.relation["relation_id"],),
            ).fetchone()["n"]

        self.assertEqual(len(context_rows), 1)
        row = dict(context_rows[0])
        self.assertEqual(row["source_tier"], "tier2")
        self.assertEqual(
            row["source_kind"],
            "learning_thor_user_longitudinal_report",
        )
        self.assertEqual(evidence_count, 0)
        self.assertEqual(action_count, 0)

    def test_repeated_materialization_is_idempotent_by_report_provenance(self):
        first = materialize_learning_thor_longitudinal_report(
            self.observation(),
            source=self.source(),
            migration_store=self.binding(),
            relational_store=self.relational,
            actor="owner-admin",
        )
        second = materialize_learning_thor_longitudinal_report(
            self.observation(),
            source=self.source(),
            migration_store=self.binding(),
            relational_store=self.relational,
            actor="owner-admin",
        )
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["context_id"], second["context_id"])
        with self.relational.connect() as c:
            count = c.execute(
                """
                SELECT COUNT(*) AS n FROM context_records
                WHERE relation_id=?
                """,
                (self.relation["relation_id"],),
            ).fetchone()["n"]
        self.assertEqual(count, 1)


if __name__ == "__main__":
    unittest.main()
