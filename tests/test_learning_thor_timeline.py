import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_learning_thor_timeline import (
    materialize_learning_thor_timeline_candidate,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_relational_historian import RelationalHistorian
from services.relational.msc_relational_runtime import (
    RelationalRuntimeController,
)


class LearningThorTimelineAdapterTests(unittest.TestCase):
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
        self.historian = RelationalHistorian(self.store)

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
    def candidate():
        return {
            "candidate_id": "candidate-timeline",
            "artifact_id": "artifact-event-ledger",
            "job_id": "job-learning-thor",
            "source_name": "Learning Thor.zip",
            "source_project": "Learning Thor",
            "relative_path": (
                "Growth Engine Runtime/Timeline/GE_Event_Ledger.jsonl"
            ),
            "artifact_sha256": "f" * 64,
            "confidence": 0.99,
            "status": "approved",
            "updated_at": "2026-09-28T17:00:00-05:00",
            "payload": {
                "schema": (
                    "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0"
                ),
                "source_project": "Learning Thor",
                "artifact_class": "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
                "replay_role": "timeline_historian_import",
                "source_tier": "GROWTH_RUNTIME",
                "raw_source": False,
                "timeline_candidate": {
                    "schema": "MSC-LT-TIMELINE-CANDIDATE-1.0",
                    "status": "candidate_ready",
                    "source_kind": "event_ledger",
                    "event_count": 2,
                    "runtime_eligible": False,
                    "events": [
                        {
                            "event_key": "GE-EOD-2026-09-14",
                            "legacy_record_type": (
                                "FORMAL_EOD_CHECKPOINT"
                            ),
                            "event_time": (
                                "2026-09-14T20:10:00-05:00"
                            ),
                            "source_time_precision": "timestamp",
                            "channel": None,
                            "context_regime": "formal_eod_checkpoint",
                            "summary": (
                                "Formal Eod Checkpoint: IMMUTABLE"
                            ),
                            "runtime_eligible": False,
                            "historian_eligible": True,
                        },
                        {
                            "event_key": "GE-XDAY-1",
                            "legacy_record_type": (
                                "CROSS_DAY_BRANCH_RESOLUTION"
                            ),
                            "event_time": (
                                "2026-09-15T02:32:00-05:00"
                            ),
                            "source_time_precision": "timestamp",
                            "channel": "direct_dm",
                            "context_regime": (
                                "cross_day_branch_resolution"
                            ),
                            "summary": (
                                "Cross Day Branch Resolution: "
                                "POSITIVE_RETURN_AND_SUSTAIN"
                            ),
                            "runtime_eligible": False,
                            "historian_eligible": True,
                        },
                    ],
                    "temporal_samples": [
                        {
                            "event_key": "GE-XDAY-1",
                            "channel": "direct_dm",
                            "context_regime": (
                                "cross_day_branch_resolution"
                            ),
                            "sample_kind": "legacy_resolution_latency",
                            "sample_seconds": 26700.0,
                            "eligible": False,
                            "exclusion_reason": (
                                "derived_learning_thor_timeline_record"
                            ),
                            "observed_at": (
                                "2026-09-15T02:32:00-05:00"
                            ),
                        }
                    ],
                },
                "migration_semantics": {
                    "owner_review_required": True,
                    "wall_values_auto_applied": False,
                    "calibration_auto_applied": False,
                },
            },
        }

    def test_materializes_historian_chronology_without_live_evidence(self):
        result = materialize_learning_thor_timeline_candidate(
            self.candidate(),
            migration_store=self.binding(),
            relational_store=self.store,
            relational_runtime=self.runtime,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertEqual(result["event_count"], 2)
        self.assertEqual(result["temporal_sample_count"], 1)
        self.assertEqual(result["runtime_eligible_events"], 0)
        self.assertFalse(result["writes"]["live_runtime_evidence"])
        self.assertFalse(result["writes"]["wall_state"])

        with self.store.connect() as c:
            events = c.execute(
                """
                SELECT event_origin,runtime_eligible,channel,
                       evidence_unit_id,metadata_json
                FROM evidence_events
                WHERE relation_id=?
                ORDER BY event_time
                """,
                (self.relation["relation_id"],),
            ).fetchall()
            samples = c.execute(
                """
                SELECT eligible,sample_kind,channel
                FROM relational_temporal_samples
                WHERE relation_id=?
                """,
                (self.relation["relation_id"],),
            ).fetchall()
            snapshots = c.execute(
                "SELECT COUNT(*) FROM snapshots WHERE relation_id=?",
                (self.relation["relation_id"],),
            ).fetchone()[0]
        self.assertEqual(len(events), 2)
        self.assertTrue(
            all(
                row["event_origin"] == "migrated_legacy_derivation"
                for row in events
            )
        )
        self.assertTrue(
            all(not bool(row["runtime_eligible"]) for row in events)
        )
        self.assertEqual(events[1]["channel"], "direct_dm")
        self.assertEqual(
            events[0]["evidence_unit_id"],
            "GE-EOD-2026-09-14",
        )
        self.assertEqual(len(samples), 1)
        self.assertFalse(bool(samples[0]["eligible"]))
        self.assertEqual(
            samples[0]["sample_kind"],
            "legacy_resolution_latency",
        )
        self.assertEqual(snapshots, 0)

        history = self.historian.query_patterns(
            self.relation["relation_id"],
            runtime_eligible_only=False,
        )
        self.assertEqual(history["summary"]["episode_count"], 2)
        regimes = {
            item["context_regime"] for item in history["episodes"]
        }
        self.assertIn("formal_eod_checkpoint", regimes)
        self.assertIn("cross_day_branch_resolution", regimes)

        live = self.historian.query_patterns(
            self.relation["relation_id"],
            runtime_eligible_only=True,
        )
        self.assertEqual(live["summary"]["episode_count"], 0)

    def test_replay_is_idempotent_for_events_and_temporal_samples(self):
        first = materialize_learning_thor_timeline_candidate(
            self.candidate(),
            migration_store=self.binding(),
            relational_store=self.store,
            relational_runtime=self.runtime,
            actor="owner-admin",
        )
        second = materialize_learning_thor_timeline_candidate(
            self.candidate(),
            migration_store=self.binding(),
            relational_store=self.store,
            relational_runtime=self.runtime,
            actor="owner-admin",
        )
        self.assertEqual(first["deduplicated_events"], 0)
        self.assertEqual(second["deduplicated_events"], 2)
        self.assertEqual(
            second["deduplicated_temporal_samples"],
            1,
        )
        with self.store.connect() as c:
            event_count = c.execute(
                "SELECT COUNT(*) FROM evidence_events WHERE relation_id=?",
                (self.relation["relation_id"],),
            ).fetchone()[0]
            sample_count = c.execute(
                """
                SELECT COUNT(*) FROM relational_temporal_samples
                WHERE relation_id=?
                """,
                (self.relation["relation_id"],),
            ).fetchone()[0]
        self.assertEqual(event_count, 2)
        self.assertEqual(sample_count, 1)


if __name__ == "__main__":
    unittest.main()
