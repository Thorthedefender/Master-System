import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import RelationalCalibrationStore
from services.relational.msc_relational_runtime import (
    ANALYTIC_STAGES,
    DASHBOARD_SECTIONS,
    FEATURE_REGISTRY,
    POST_COMMIT_STAGES,
    PRE_ANALYTIC_STAGES,
    RelationalRuntimeController,
)


class RelationalRuntimeControllerTests(unittest.TestCase):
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
        self.runtime = RelationalRuntimeController(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def test_cold_start_requires_boot_receipt_and_explicit_everything(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        self.assertTrue(run["ok"])
        self.assertEqual(run["run"]["status"], "PASS")
        self.assertTrue(run["verification"]["ok"])

        stages = {(item["phase"], item["stage"]) for item in run["stages"]}
        expected = {
            ("pre_analytic", name) for name in PRE_ANALYTIC_STAGES
        } | {
            ("analytic", name) for name in ANALYTIC_STAGES
        } | {
            ("post_commit", name) for name in POST_COMMIT_STAGES
        }
        self.assertEqual(stages, expected)
        self.assertEqual(len(run["features"]), len(FEATURE_REGISTRY))
        self.assertEqual(len(run["dashboard_audit"]), len(DASHBOARD_SECTIONS))

        kinds = [item["receipt_kind"] for item in run["receipts"]]
        self.assertEqual(kinds, ["BOOT", "WRITEBACK"])
        self.assertEqual(
            run["run"]["boot_receipt_id"],
            run["receipts"][0]["receipt_id"],
        )
        self.assertEqual(
            run["run"]["writeback_receipt_id"],
            run["receipts"][1]["receipt_id"],
        )
        self.assertTrue(
            run["contracts"]["analytics_before_boot_receipt_forbidden"]
        )
        self.assertTrue(run["contracts"]["silent_feature_omission_forbidden"])
        self.assertTrue(run["contracts"]["silent_dashboard_omission_forbidden"])

    def test_runtime_stamps_outputs_with_bitemporal_source_horizon(self):
        current = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="telegram",
            source_ref="source-current",
            source_revision_id="a" * 64,
            evidence_unit_id="current-message",
            event_time="2026-09-15T18:00:00-05:00",
            available_to_engine_at="2026-09-15T18:01:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Current-day message",
        )
        late = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="telegram",
            source_ref="source-late-recovered",
            source_revision_id="b" * 64,
            evidence_unit_id="late-message",
            event_time="2026-09-14T12:00:00-05:00",
            available_to_engine_at="2026-09-15T18:05:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Late recovered prior-day message",
        )

        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        stamp = run["source_horizon"]
        self.assertEqual(stamp["schema"], "MSC-SOURCE-HORIZON-1.0")
        self.assertEqual(
            stamp["through_ingest_sequence"],
            late["ingest_sequence"],
        )
        self.assertEqual(stamp["included_event_count"], 2)
        self.assertEqual(
            stamp["latest_ingested_event_id"],
            late["event_id"],
        )
        self.assertEqual(
            stamp["event_time_horizon"],
            current["event_time"],
        )
        self.assertEqual(
            stamp["event_time_horizon_event_id"],
            current["event_id"],
        )
        self.assertEqual(
            stamp["available_to_engine_horizon"],
            late["available_to_engine_at"],
        )
        self.assertEqual(
            stamp["available_to_engine_horizon_event_id"],
            late["event_id"],
        )
        self.assertTrue(stamp["late_recovered_event_safe"])
        self.assertTrue(stamp["event_time_is_not_knowledge_time"])
        self.assertFalse(stamp["horizon_stamp_moves_relational_state"])

        self.assertEqual(
            run["run"]["metadata"]["source_horizon"],
            stamp,
        )
        self.assertTrue(
            run["contracts"]["analysis_outputs_source_horizon_stamped"]
        )
        self.assertTrue(
            all(
                item["output"]["source_horizon"] == stamp
                for item in run["features"]
            )
        )
        self.assertTrue(
            all(
                item["payload"]["source_horizon"] == stamp
                for item in run["dashboard_audit"]
            )
        )
        self.assertTrue(
            all(
                item["payload"]["source_horizon"] == stamp
                for item in run["receipts"]
            )
        )

    def test_stale_backward_runtime_date_is_rejected(self):
        self.runtime.cold_start(self.relation_id, local_date="2026-09-15")
        with self.assertRaisesRegex(ValueError, "MSC-RC-DAY-ROLLOVER-001"):
            self.runtime.cold_start(
                self.relation_id,
                local_date="2026-09-14",
            )

    def test_receipt_mismatch_fails_post_commit_verification(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_runtime_heads
                SET latest_writeback_receipt_id='stale-receipt'
                WHERE relation_id=?
                """,
                (self.relation_id,),
            )
        verification = self.runtime.verify_consistency(
            self.relation_id,
            run_id=run["run"]["run_id"],
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "MSC-RC-RECEIPT-COHERENCE-001",
            verification["errors"],
        )

    def test_missing_feature_or_dashboard_section_invalidates_runtime(self):
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        run_id = run["run"]["run_id"]
        with self.store.connect() as con:
            con.execute(
                """
                DELETE FROM relational_feature_results
                WHERE run_id=? AND feature_key=?
                """,
                (run_id, next(iter(FEATURE_REGISTRY))),
            )
            con.execute(
                """
                DELETE FROM relational_dashboard_audit
                WHERE run_id=? AND section_key=?
                """,
                (run_id, DASHBOARD_SECTIONS[0]),
            )
        verification = self.runtime.verify_consistency(
            self.relation_id,
            run_id=run_id,
        )
        self.assertFalse(verification["ok"])
        self.assertIn("MSC-RC-FEATURE-OMISSION-001", verification["errors"])
        self.assertIn("MSC-RC-DASH-CONTRACT-015", verification["errors"])

    def test_temporal_learning_keeps_channel_and_context_regimes_separate(self):
        samples = [
            ("telegram", "normal", 20),
            ("telegram", "normal", 30),
            ("telegram", "normal", 40),
            ("telegram", "normal", 50),
            ("telegram", "normal", 60),
            ("telegram", "travel", 600),
            ("sms", "normal", 120),
        ]
        for index, (channel, regime, seconds) in enumerate(samples, start=1):
            self.runtime.record_temporal_sample(
                relation_id=self.relation_id,
                event_id=None,
                channel=channel,
                context_regime=regime,
                sample_kind="post_view_latency",
                sample_seconds=seconds,
                eligible=True,
                observed_at=f"2026-09-15T12:{index:02d}:00-05:00",
            )

        normal = self.runtime.temporal_model(
            self.relation_id,
            channel="telegram",
            context_regime="normal",
        )
        self.assertEqual(normal["n"], 5)
        self.assertEqual(normal["status"], "PASS")
        self.assertEqual(normal["median_seconds"], 40.0)
        self.assertFalse(normal["provisional"])
        self.assertFalse(normal["unseen_elapsed_is_latency"])
        self.assertFalse(normal["timing_overrides_gates"])

        travel = self.runtime.temporal_model(
            self.relation_id,
            channel="telegram",
            context_regime="travel",
        )
        self.assertEqual(travel["n"], 1)
        self.assertEqual(travel["status"], "PARTIAL")
        self.assertTrue(travel["provisional"])


if __name__ == "__main__":
    unittest.main()
