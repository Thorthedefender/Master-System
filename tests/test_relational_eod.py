import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_registry import (
    RelationalCalibrationRegistry,
)
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore
from services.relational.msc_relational_eod import RelationalEODCoordinator
from services.relational.msc_relational_growth import RelationalGrowthEngine
from services.relational.msc_relational_historian import RelationalHistorian
from services.relational.msc_relational_runtime import (
    FEATURE_REGISTRY,
    RelationalRuntimeController,
)


class RelationalEODTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        relation = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
        )
        self.relation_id = relation["relation_id"]
        self.historian = RelationalHistorian(self.store)
        self.growth = RelationalGrowthEngine(self.store)
        self.runtime = RelationalRuntimeController(
            self.store,
            historian=self.historian,
            growth=self.growth,
        )
        self.calibration = RelationalCalibrationRegistry(self.store)
        self.eod = RelationalEODCoordinator(
            self.store,
            runtime=self.runtime,
            growth=self.growth,
            calibration=self.calibration,
        )
        self.snapshot = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="eod",
            as_of_time="2026-09-15T19:59:00-05:00",
            coordinates=[
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": 80,
                    "live_value": 80,
                    "floor_value": 75,
                    "confidence": 0.8,
                    "observability": "observed",
                    "source_type": "calibrated",
                }
            ],
        )
        self.run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )

    def tearDown(self):
        self.temp.cleanup()

    def feature_outputs(self):
        return {
            key: {"status": "NO_OP", "source": "test"}
            for key in FEATURE_REGISTRY
        }

    def close(self, **overrides):
        kwargs = dict(
            relation_id=self.relation_id,
            close_date="2026-09-15",
            snapshot_id=self.snapshot["snapshot_id"],
            source_horizon="2026-09-15T19:59:00-05:00",
            summary="Formal verified test close.",
            weekly_goal_state={"status": "ACTIVE", "theme": "TEST"},
            feature_outputs=self.feature_outputs(),
            dc_obs10={"status": "UNKNOWN", "coordinates": []},
            live_calibration_overlay={"status": "NO_PROMOTED_PROFILE"},
            floor_ratchet_decisions=[],
            frontier_updates=[],
            calibration_candidates=[],
            unresolved_items=["test unresolved item"],
            open_cross_day_branches=[],
        )
        kwargs.update(overrides)
        return self.eod.close_day(**kwargs)

    def test_formal_close_requires_complete_feature_registry(self):
        outputs = self.feature_outputs()
        outputs.pop(next(iter(FEATURE_REGISTRY)))
        with self.assertRaisesRegex(ValueError, "feature output mismatch"):
            self.close(feature_outputs=outputs)

    def test_formal_close_cannot_pass_failed_runtime_writeback(self):
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_runtime_heads
                SET latest_writeback_receipt_id='stale'
                WHERE relation_id=?
                """,
                (self.relation_id,),
            )
        with self.assertRaisesRegex(RuntimeError, "writeback verification"):
            self.close()

        with self.store.connect() as con:
            count = con.execute(
                """
                SELECT COUNT(*) FROM eod_closes
                WHERE relation_id=? AND close_date='2026-09-15'
                """,
                (self.relation_id,),
            ).fetchone()[0]
        self.assertEqual(count, 0)

    def test_verified_close_promotes_head_and_prepares_next_day_checkpoint(self):
        record = self.close()
        self.assertEqual(record["status"], "PASS")
        self.assertFalse(record["deduplicated"])
        self.assertEqual(
            record["formal_eod_head_promotion"]["status"],
            "PASS_VERIFIED",
        )
        self.assertEqual(
            record["next_day_boot_checkpoint"]["date"],
            "2026-09-16",
        )
        self.assertEqual(
            record["next_day_boot_checkpoint"]["status"],
            "PREPARED",
        )
        self.assertTrue(
            record["writeback_verification"]["ok"]
        )
        self.assertFalse(
            record["live_calibration_overlay"]["simulation_output_promotes_wall"]
        )
        self.assertEqual(
            record["source_horizon_stamp"]["schema"],
            "MSC-SOURCE-HORIZON-1.0",
        )
        self.assertEqual(
            record["writeback_verification"]["source_horizon"],
            record["source_horizon_stamp"],
        )
        self.assertEqual(
            record["formal_eod_head_promotion"]["source_horizon"],
            record["source_horizon_stamp"],
        )
        self.assertTrue(record["close_rules"]["source_horizon_stamped"])

        snapshot = self.store.get_snapshot(self.snapshot["snapshot_id"])
        self.assertTrue(snapshot["immutable"])

        with self.store.connect() as con:
            head = con.execute(
                """
                SELECT formal_eod_close_id,status
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
        self.assertEqual(
            head["formal_eod_close_id"],
            record["close_id"],
        )
        self.assertEqual(head["status"], "FORMAL_EOD_CLOSED")

        repeated = self.close()
        self.assertTrue(repeated["deduplicated"])
        self.assertEqual(repeated["eod_record_id"], record["eod_record_id"])

    def test_next_day_boot_resolves_latest_native_prior_formal_close(self):
        record = self.close()
        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-16",
        )
        stage = next(
            item for item in run["stages"]
            if item["stage"] == "RESOLVE_PREVIOUS_FORMAL_EOD"
        )
        self.assertEqual(stage["status"], "PASS")
        resolution = stage["detail"]["resolution"]
        self.assertEqual(resolution["status"], "RESOLVED")
        self.assertEqual(
            resolution["selected_close_id"],
            record["close_id"],
        )
        self.assertEqual(
            resolution["selected_close_date"],
            "2026-09-15",
        )
        self.assertEqual(
            resolution["selected_source_origin"],
            "native_verified_formal_close",
        )
        self.assertTrue(resolution["native_candidate_present"])
        self.assertFalse(resolution["migrated_candidate_present"])
        self.assertTrue(resolution["current_day_close_excluded"])
        self.assertFalse(
            resolution["late_evidence_rewrites_formal_close"]
        )
        prior = stage["detail"]["prior_formal_eod"]
        self.assertTrue(prior["native_eod_close"])
        self.assertTrue(prior["frozen_formal_reference"])
        self.assertLess(prior["close_date"], run["run"]["local_date"])
        self.assertTrue(
            run["contracts"]["prior_formal_eod_must_precede_local_day"]
        )
        self.assertTrue(
            run["contracts"]["prior_formal_eod_is_frozen_reference"]
        )
        self.assertTrue(
            run["contracts"]["late_evidence_cannot_rewrite_prior_formal_eod"]
        )
        daily_state = run["run"]["metadata"]["daily_state"]
        self.assertEqual(
            daily_state["schema"],
            "MSC-RELATIONAL-DAILY-STATE-1.0",
        )
        self.assertEqual(daily_state["local_date"], "2026-09-16")
        self.assertEqual(daily_state["status"], "OPEN")
        self.assertEqual(
            daily_state["prior_formal_eod_close_id"],
            record["close_id"],
        )
        self.assertEqual(
            daily_state["prior_formal_eod_close_date"],
            "2026-09-15",
        )
        self.assertEqual(
            daily_state["prior_formal_eod_source_origin"],
            "native_verified_formal_close",
        )
        self.assertEqual(daily_state["morning_telemetry"], {})
        self.assertEqual(daily_state["objectives"], [])
        self.assertEqual(daily_state["observations"], [])
        self.assertEqual(daily_state["unknowns"], [])
        self.assertFalse(daily_state["prior_day_observations_copied"])
        self.assertFalse(
            daily_state["prior_baseline_rebound_on_load"]
        )

    def test_same_day_formal_close_is_not_used_as_prior_formal_eod(self):
        self.close()
        heads = self.runtime._latest_heads(
            self.relation_id,
            "2026-09-15",
        )
        self.assertIsNone(heads["prior_formal_eod"])
        self.assertEqual(
            heads["prior_formal_eod_resolution"]["status"],
            "NO_PRIOR_FORMAL_EOD",
        )
        self.assertTrue(
            heads["prior_formal_eod_resolution"][
                "current_day_close_excluded"
            ]
        )

    def test_nonlive_historical_event_does_not_advance_live_eod_horizon(self):
        historical = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_migration",
            source_ref="historical-recovered",
            source_revision_id="f" * 64,
            evidence_unit_id="historical-only",
            event_time="2026-09-12T12:00:00-05:00",
            available_to_engine_at="2026-09-15T20:05:00-05:00",
            source_tier="tier2",
            modality="text",
            summary="Recovered historical event",
            event_origin="migrated_legacy_derivation",
            runtime_eligible=False,
        )
        self.assertGreater(historical["ingest_sequence"], 0)

        record = self.close()
        stamp = record["source_horizon_stamp"]
        self.assertEqual(stamp["through_ingest_sequence"], 0)
        self.assertEqual(stamp["included_event_count"], 0)
        self.assertEqual(record["source_horizon_sequence"], 0)
        self.assertEqual(record["status"], "PASS")

    def test_eod_preserves_unresolved_and_cross_day_branches(self):
        record = self.close(
            unresolved_items=["formal selection unresolved"],
            open_cross_day_branches=[
                {
                    "branch_id": "branch-1",
                    "status": "PENDING_LIVE_VALIDATION",
                }
            ],
        )
        self.assertEqual(
            record["unresolved_items"],
            ["formal selection unresolved"],
        )
        self.assertEqual(
            record["open_cross_day_branches"][0]["status"],
            "PENDING_LIVE_VALIDATION",
        )
        self.assertTrue(
            record["close_rules"]["open_cross_day_branches_preserved"]
        )


if __name__ == "__main__":
    unittest.main()
