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
            "READY",
        )
        self.assertTrue(
            record["next_day_boot_checkpoint_verification"]["ok"]
        )
        self.assertTrue(
            record["close_rules"]["next_day_checkpoint_ready"]
        )
        self.assertTrue(
            record["close_rules"][
                "next_day_checkpoint_hash_verified"
            ]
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

    def test_formal_eod_freeze_records_immutable_close_receipt(self):
        record = self.close()
        freeze = record["formal_eod_freeze"]
        verification = record[
            "formal_eod_freeze_verification"
        ]

        self.assertEqual(
            freeze["schema"],
            "MSC-RELATIONAL-FORMAL-EOD-FREEZE-1.0",
        )
        self.assertEqual(freeze["owner"], "FormalClose")
        self.assertEqual(freeze["status"], "FROZEN")
        self.assertEqual(
            freeze["timeline_status"],
            "FROZEN / FORMAL EOD CHRONOLOGY",
        )
        self.assertEqual(
            freeze["later_evidence_policy"],
            "HISTORICAL_ADDENDUM_ONLY",
        )
        self.assertFalse(freeze["silent_rewrite_allowed"])
        self.assertFalse(
            freeze["unsourced_remainder_is_noncontact"]
        )
        self.assertEqual(
            freeze["close_id"],
            record["close_id"],
        )
        self.assertEqual(
            freeze["snapshot_id"],
            self.snapshot["snapshot_id"],
        )
        self.assertEqual(
            freeze["runtime_run_id"],
            self.run["run"]["run_id"],
        )
        self.assertEqual(
            freeze["source_horizon"],
            record["source_horizon_stamp"],
        )
        self.assertEqual(len(freeze["snapshot_sha256"]), 64)
        self.assertEqual(len(freeze["freeze_sha256"]), 64)
        self.assertTrue(
            freeze["metadata"]["formal_close_is_immutable"]
        )
        self.assertFalse(
            freeze["metadata"][
                "same_day_reclose_mutation_allowed"
            ]
        )
        self.assertEqual(
            freeze["metadata"][
                "later_recovered_same_day_evidence"
            ],
            "historical_addendum_only",
        )
        self.assertFalse(
            freeze["metadata"][
                "next_day_checkpoint_in_freeze_scope"
            ]
        )
        self.assertEqual(
            freeze["metadata"]["next_day_checkpoint_owner"],
            "transaction 67",
        )
        self.assertEqual(
            freeze["metadata"]["late_evidence_addendum_owner"],
            "transaction 68",
        )
        self.assertTrue(verification["ok"])
        self.assertEqual(verification["errors"], [])
        self.assertTrue(
            record["close_rules"]["formal_close_frozen"]
        )
        self.assertTrue(
            record["close_rules"]["formal_close_immutable"]
        )
        self.assertTrue(
            record["close_rules"][
                "later_same_day_evidence_addendum_only"
            ]
        )
        self.assertFalse(
            record["close_rules"][
                "silent_same_day_rewrite_allowed"
            ]
        )

        with self.store.connect() as con:
            durable = con.execute(
                """
                SELECT * FROM relational_formal_eod_freezes
                WHERE relation_id=? AND close_date='2026-09-15'
                """,
                (self.relation_id,),
            ).fetchone()
        self.assertIsNotNone(durable)
        self.assertEqual(
            durable["freeze_id"],
            freeze["freeze_id"],
        )
        self.assertEqual(
            durable["freeze_sha256"],
            freeze["freeze_sha256"],
        )

    def test_late_same_day_evidence_cannot_rewrite_formal_freeze(self):
        record = self.close()
        freeze = record["formal_eod_freeze"]
        frozen_snapshot_hash = freeze["snapshot_sha256"]
        frozen_freeze_hash = freeze["freeze_sha256"]
        frozen_horizon = freeze["source_horizon"]

        late = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_migration",
            source_ref="late-sept15-addendum",
            source_revision_id="e" * 64,
            evidence_unit_id="late-sept15-only",
            event_time="2026-09-15T18:51:00-05:00",
            available_to_engine_at="2026-09-16T08:20:00-05:00",
            source_tier="tier2",
            modality="text",
            summary="Later recovered same-day evidence",
            event_origin="migrated_legacy_derivation",
            runtime_eligible=False,
        )
        self.assertGreater(late["ingest_sequence"], 0)

        verified = self.eod.verify_formal_freeze(
            relation_id=self.relation_id,
            close_date="2026-09-15",
        )
        self.assertTrue(verified["ok"])
        state = self.eod.state(self.relation_id)
        durable = state["formal_freezes"][0]
        self.assertEqual(
            durable["snapshot_sha256"],
            frozen_snapshot_hash,
        )
        self.assertEqual(
            durable["freeze_sha256"],
            frozen_freeze_hash,
        )
        self.assertEqual(
            durable["source_horizon"],
            frozen_horizon,
        )
        self.assertEqual(
            durable["metadata"][
                "later_recovered_same_day_evidence"
            ],
            "historical_addendum_only",
        )

    def test_conflicting_same_day_reclose_cannot_mutate_frozen_close(self):
        record = self.close()
        original_freeze = record["formal_eod_freeze"]
        replacement = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="eod",
            as_of_time="2026-09-15T21:00:00-05:00",
            coordinates=[
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": 81,
                    "live_value": 81,
                    "floor_value": 75,
                    "confidence": 0.8,
                    "observability": "observed",
                    "source_type": "calibrated",
                }
            ],
        )

        with self.assertRaisesRegex(
            ValueError,
            "formal EOD freeze is immutable",
        ):
            self.close(
                snapshot_id=replacement["snapshot_id"],
                source_horizon="2026-09-15T21:00:00-05:00",
                summary="Forbidden reclose.",
            )

        with self.store.connect() as con:
            closes = con.execute(
                """
                SELECT * FROM eod_closes
                WHERE relation_id=? AND close_date='2026-09-15'
                """,
                (self.relation_id,),
            ).fetchall()
            freezes = con.execute(
                """
                SELECT * FROM relational_formal_eod_freezes
                WHERE relation_id=? AND close_date='2026-09-15'
                """,
                (self.relation_id,),
            ).fetchall()
        self.assertEqual(len(closes), 1)
        self.assertEqual(len(freezes), 1)
        self.assertEqual(
            closes[0]["close_id"],
            record["close_id"],
        )
        self.assertEqual(
            freezes[0]["freeze_id"],
            original_freeze["freeze_id"],
        )
        self.assertEqual(
            freezes[0]["freeze_sha256"],
            original_freeze["freeze_sha256"],
        )

    def test_formal_eod_freeze_tamper_is_detected(self):
        record = self.close()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_formal_eod_freezes
                SET freeze_sha256='tampered'
                WHERE freeze_id=?
                """,
                (record["formal_eod_freeze"]["freeze_id"],),
            )
        verification = self.eod.verify_formal_freeze(
            relation_id=self.relation_id,
            close_date="2026-09-15",
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "freeze_hash_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-FORMAL-EOD-FREEZE-001",
        ):
            self.close()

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

    def test_eod_auto_carries_governed_pending_branch(self):
        source = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref="sept15-pending-dm",
            source_revision_id="branch-eod-v1",
            evidence_unit_id="sept15-1907",
            event_time="2026-09-15T19:07:00-05:00",
            available_to_engine_at="2026-09-15T19:07:00-05:00",
            source_tier="tier1",
            modality="message",
            channel="DM",
            actor_person_id="person-a",
            target_person_id="person-b",
            summary="Aff-heavy check-in pending unseen at close",
        )
        with self.store.connect() as con:
            source_before = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (source["event_id"],),
                ).fetchone()
            )
        branch = self.runtime.register_pending_branch(
            relation_id=self.relation_id,
            source_event_id=source["event_id"],
            branch_kind="MESSAGE_RETURN",
            pending_basis="UNSEEN_PENDING",
            resolution_condition={
                "any_of": [
                    "verified_seen_event",
                    "direct_reply_event",
                ]
            },
        )
        self.run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )

        record = self.close(open_cross_day_branches=[])
        checkpoint = record["next_day_boot_checkpoint"]
        persistence = record["cross_day_branch_persistence"]

        self.assertEqual(
            record["open_cross_day_branches"][0]["branch_id"],
            branch["branch_id"],
        )
        self.assertEqual(
            checkpoint["open_cross_day_branches"][0]["branch_id"],
            branch["branch_id"],
        )
        self.assertEqual(
            checkpoint["open_cross_day_branches"][0]["opened_at"],
            "2026-09-15T19:07:00-05:00",
        )
        self.assertTrue(persistence["verified"])
        self.assertEqual(persistence["carry_count"], 1)
        self.assertEqual(
            persistence["branch_ids"],
            [branch["branch_id"]],
        )
        self.assertFalse(persistence["branch_resolution_performed"])
        self.assertTrue(
            record["close_rules"]["governed_cross_day_branch_store"]
        )
        self.assertEqual(
            record["close_rules"]["governed_open_branch_count"],
            1,
        )
        self.assertEqual(
            record["close_rules"]["compatibility_open_branch_count"],
            0,
        )
        self.assertFalse(
            record["close_rules"]["branch_resolution_performed"]
        )
        self.assertFalse(
            record["close_rules"]["pending_branch_is_negative_evidence"]
        )

        durable_branch = self.runtime.list_pending_branches(
            self.relation_id,
            status="OPEN",
        )
        self.assertEqual(len(durable_branch), 1)
        self.assertEqual(
            durable_branch[0]["branch_id"],
            branch["branch_id"],
        )
        carries = self.runtime.list_cross_day_branch_carries(
            self.relation_id,
            close_id=record["close_id"],
        )
        self.assertEqual(len(carries), 1)
        self.assertEqual(carries[0]["status"], "CARRIED_OPEN")
        self.assertEqual(
            carries[0]["checkpoint_id"],
            checkpoint["checkpoint_id"],
        )
        self.assertFalse(
            carries[0]["metadata"]["branch_status_mutated"]
        )
        self.assertFalse(
            carries[0]["metadata"]["branch_resolution_performed"]
        )

        with self.store.connect() as con:
            source_after = dict(
                con.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (source["event_id"],),
                ).fetchone()
            )
        self.assertEqual(source_before, source_after)

        next_run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-16",
        )
        consumption = next_run["run"]["metadata"][
            "next_day_boot_checkpoint_consumption"
        ]
        self.assertEqual(
            consumption["open_cross_day_branches"][0]["branch_id"],
            branch["branch_id"],
        )
        self.assertFalse(
            consumption["late_prior_day_noncontact_invented"]
        )
        self.assertFalse(consumption["frozen_prior_day_reopened"])
        still_open = self.runtime.list_pending_branches(
            self.relation_id,
            status="OPEN",
        )
        self.assertEqual(
            [item["branch_id"] for item in still_open],
            [branch["branch_id"]],
        )

    def test_next_day_checkpoint_detects_branch_store_tamper(self):
        source = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref="tamper-pending-dm",
            source_revision_id="branch-tamper-v1",
            evidence_unit_id="tamper-branch-source",
            event_time="2026-09-15T18:30:00-05:00",
            available_to_engine_at="2026-09-15T18:30:00-05:00",
            source_tier="tier1",
            modality="message",
            channel="DM",
            actor_person_id="person-a",
            target_person_id="person-b",
            summary="pending branch for checkpoint integrity test",
        )
        branch = self.runtime.register_pending_branch(
            relation_id=self.relation_id,
            source_event_id=source["event_id"],
            branch_kind="MESSAGE_RETURN",
            pending_basis="UNSEEN_PENDING",
            resolution_condition={"direct_reply_event": True},
        )
        self.run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        record = self.close()
        checkpoint = record["next_day_boot_checkpoint"]
        verified = self.eod.verify_next_day_boot_checkpoint(
            relation_id=self.relation_id,
            local_date="2026-09-16",
        )
        self.assertTrue(verified["ok"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_pending_branches
                SET branch_fingerprint='tampered'
                WHERE branch_id=?
                """,
                (branch["branch_id"],),
            )
        tampered = self.eod.verify_next_day_boot_checkpoint(
            relation_id=self.relation_id,
            local_date="2026-09-16",
        )
        self.assertFalse(tampered["ok"])
        self.assertIn(
            "cross_day_branch_fingerprint_mismatch",
            tampered["errors"],
        )
        self.assertEqual(
            checkpoint["open_cross_day_branches"][0]["branch_id"],
            branch["branch_id"],
        )

    def test_branch_resolution_does_not_rewrite_prior_eod_checkpoint(self):
        source = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref="prior-eod-resolution-source",
            source_revision_id="branch-resolution-eod-v1",
            evidence_unit_id="prior-eod-branch-source",
            event_time="2026-09-15T19:07:00-05:00",
            available_to_engine_at="2026-09-15T19:07:00-05:00",
            source_tier="tier1",
            modality="message",
            channel="DM",
            actor_person_id="person-a",
            target_person_id="person-b",
            summary="pending unseen branch before formal close",
        )
        branch = self.runtime.register_pending_branch(
            relation_id=self.relation_id,
            source_event_id=source["event_id"],
            branch_kind="MESSAGE_RETURN",
            pending_basis="UNSEEN_PENDING",
            resolution_condition={"direct_reply_event": True},
        )
        self.run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-15",
        )
        record = self.close()
        checkpoint = record["next_day_boot_checkpoint"]
        checkpoint_hash = checkpoint["checkpoint_sha256"]
        frozen_branches = list(record["open_cross_day_branches"])

        reply = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref="next-day-resolution-reply",
            source_revision_id="branch-resolution-eod-v1",
            evidence_unit_id="next-day-reply",
            event_time="2026-09-16T02:32:00-05:00",
            available_to_engine_at="2026-09-16T02:32:00-05:00",
            source_tier="tier2",
            modality="message",
            channel="DM",
            actor_person_id="person-b",
            target_person_id="person-a",
            causal_parent_ids=[source["event_id"]],
            summary="later matching reply resolves carried branch",
        )
        resolution = self.runtime.resolve_pending_branch(
            relation_id=self.relation_id,
            branch_id=branch["branch_id"],
            resolution_event_id=reply["event_id"],
            resolution_kind="DIRECT_REPLY",
        )
        self.assertEqual(resolution["final_status"], "RESOLVED")
        self.assertFalse(
            resolution["metadata"]["prior_formal_eod_rewritten"]
        )

        verified = self.eod.verify_next_day_boot_checkpoint(
            relation_id=self.relation_id,
            local_date="2026-09-16",
        )
        self.assertTrue(verified["ok"])
        state = self.eod.state(self.relation_id)
        durable_checkpoint = state["next_day_boot_checkpoints"][0]
        durable_close = state["closes"][0]
        self.assertEqual(
            durable_checkpoint["checkpoint_sha256"],
            checkpoint_hash,
        )
        self.assertEqual(
            durable_close["open_cross_day_branches"],
            frozen_branches,
        )
        self.assertEqual(
            durable_close["open_cross_day_branches"][0]["status"],
            "OPEN",
        )
        self.assertEqual(
            durable_close["open_cross_day_branches"][0]["branch_id"],
            branch["branch_id"],
        )
        current = self.runtime.list_pending_branches(
            self.relation_id,
            status="RESOLVED",
        )
        self.assertEqual(
            [item["branch_id"] for item in current],
            [branch["branch_id"]],
        )
        carries = self.runtime.list_cross_day_branch_carries(
            self.relation_id,
            branch_id=branch["branch_id"],
        )
        self.assertEqual(len(carries), 1)
        self.assertEqual(carries[0]["status"], "CARRIED_OPEN")
        self.assertFalse(
            carries[0]["metadata"]["branch_resolution_performed"]
        )

    def test_next_day_checkpoint_is_consumed_before_analytics(self):
        record = self.close(
            unresolved_items=[
                "formal selection remains unresolved"
            ],
            open_cross_day_branches=[
                {
                    "branch_id": "branch-next-day",
                    "status": "OPEN",
                    "branch":
                        "deeper independent initiation / same-code return",
                    "branch_fingerprint":
                        "legacy-shape-does-not-imply-governed",
                }
            ],
        )
        checkpoint = record["next_day_boot_checkpoint"]

        self.assertEqual(
            checkpoint["schema"],
            "MSC-RELATIONAL-NEXT-DAY-BOOT-CHECKPOINT-1.0",
        )
        self.assertEqual(
            checkpoint["owner"],
            "CheckpointBuilder",
        )
        self.assertEqual(checkpoint["date"], "2026-09-16")
        self.assertEqual(
            checkpoint["local_date"],
            "2026-09-16",
        )
        self.assertEqual(checkpoint["status"], "READY")
        self.assertEqual(
            checkpoint["prior_formal_eod_close_id"],
            record["close_id"],
        )
        self.assertEqual(
            checkpoint["formal_freeze_id"],
            record["formal_eod_freeze"]["freeze_id"],
        )
        self.assertEqual(
            checkpoint["formal_freeze_sha256"],
            record["formal_eod_freeze"]["freeze_sha256"],
        )
        self.assertEqual(
            checkpoint["formal_snapshot_sha256"],
            record["formal_eod_freeze"]["snapshot_sha256"],
        )
        self.assertEqual(
            checkpoint["prior_source_horizon"],
            record["source_horizon_stamp"],
        )
        self.assertEqual(
            checkpoint["open_cross_day_branches"][0][
                "branch_id"
            ],
            "branch-next-day",
        )
        self.assertFalse(
            checkpoint["open_cross_day_branches"][0][
                "governed_branch_store"
            ]
        )
        self.assertFalse(
            checkpoint["carry_forward"][
                "prior_day_observations_copied"
            ]
        )
        self.assertFalse(
            checkpoint["carry_forward"][
                "frozen_prior_day_reopened"
            ]
        )
        self.assertFalse(
            checkpoint["carry_forward"][
                "late_prior_day_noncontact_invented"
            ]
        )
        self.assertEqual(len(checkpoint["checkpoint_sha256"]), 64)
        self.assertIn(
            "Do not reopen or reinterpret 2026-09-15",
            checkpoint["opening_instruction"],
        )

        run = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-16",
        )
        consumption = run["run"]["metadata"][
            "next_day_boot_checkpoint_consumption"
        ]
        self.assertEqual(consumption["status"], "PASS")
        self.assertTrue(
            consumption["checkpoint_consumed_this_run"]
        )
        self.assertFalse(
            consumption["checkpoint_already_consumed"]
        )
        self.assertEqual(
            consumption["checkpoint_id"],
            checkpoint["checkpoint_id"],
        )
        self.assertEqual(
            consumption["prior_formal_eod"]["close_id"],
            record["close_id"],
        )
        self.assertTrue(all(consumption["checks"].values()))
        self.assertEqual(consumption["failures"], [])
        self.assertEqual(
            consumption["open_cross_day_branches"][0][
                "branch_id"
            ],
            "branch-next-day",
        )
        self.assertFalse(
            consumption[
                "late_prior_day_noncontact_invented"
            ]
        )
        self.assertFalse(
            consumption["frozen_prior_day_reopened"]
        )
        self.assertEqual(
            consumption["initialized"]["runtime_run_id"],
            run["run"]["run_id"],
        )
        self.assertEqual(
            consumption["initialized"]["boot_receipt_id"],
            run["run"]["boot_receipt_id"],
        )
        self.assertEqual(
            consumption["initialized"]["daily_state_id"],
            run["run"]["metadata"]["daily_state"][
                "daily_state_id"
            ],
        )
        self.assertEqual(
            consumption["initialized"]["event_register_id"],
            run["run"]["metadata"]["event_register"][
                "event_register_id"
            ],
        )

        boot_receipt = next(
            receipt
            for receipt in run["receipts"]
            if receipt["receipt_kind"] == "BOOT"
        )
        self.assertEqual(
            boot_receipt["payload"][
                "next_day_boot_checkpoint_consumption"
            ],
            consumption,
        )
        self.assertEqual(
            run["run"]["metadata"][
                "boot_receipt_verification"
            ]["next_day_boot_checkpoint"],
            consumption,
        )

        with self.store.connect() as con:
            durable = con.execute(
                """
                SELECT * FROM relational_next_day_boot_checkpoints
                WHERE checkpoint_id=?
                """,
                (checkpoint["checkpoint_id"],),
            ).fetchone()
            legacy = con.execute(
                """
                SELECT * FROM relational_day_checkpoints
                WHERE checkpoint_id=?
                """,
                (checkpoint["checkpoint_id"],),
            ).fetchone()

        self.assertEqual(durable["status"], "CONSUMED_PASS")
        self.assertEqual(
            durable["consumed_run_id"],
            run["run"]["run_id"],
        )
        self.assertEqual(
            durable["consumed_boot_receipt_id"],
            run["run"]["boot_receipt_id"],
        )
        self.assertIsNotNone(durable["consumed_at"])
        self.assertEqual(legacy["status"], "CONSUMED_PASS")
        self.assertIsNotNone(legacy["consumed_at"])

        self.assertEqual(
            run["verification"]["checks"][
                "next_day_boot_checkpoint_schema"
            ],
            "MSC-RELATIONAL-NEXT-DAY-BOOT-CHECKPOINT-1.0",
        )
        self.assertEqual(
            run["verification"]["checks"][
                "next_day_boot_checkpoint_status"
            ],
            "PASS",
        )
        self.assertTrue(
            run["verification"]["checks"][
                "next_day_boot_checkpoint_consumed_this_run"
            ]
        )
        self.assertEqual(
            run["verification"]["checks"][
                "next_day_boot_checkpoint_durable_status"
            ],
            "CONSUMED_PASS",
        )
        self.assertFalse(
            run["contracts"][
                "formal_eod_freeze_next_day_checkpoint_owned_by_transaction_67"
            ]
        )
        self.assertEqual(
            run["contracts"]["next_day_boot_checkpoint_owner"],
            "CheckpointBuilder",
        )
        self.assertTrue(
            run["contracts"][
                "next_day_boot_checkpoint_consumed_before_analytics"
            ]
        )

    def test_consumed_next_day_checkpoint_is_not_consumed_twice(self):
        record = self.close()
        checkpoint_id = record[
            "next_day_boot_checkpoint"
        ]["checkpoint_id"]

        first = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-16",
        )
        with self.store.connect() as con:
            consumed = con.execute(
                """
                SELECT consumed_run_id,consumed_boot_receipt_id,
                       consumed_at
                FROM relational_next_day_boot_checkpoints
                WHERE checkpoint_id=?
                """,
                (checkpoint_id,),
            ).fetchone()

        second = self.runtime.cold_start(
            self.relation_id,
            local_date="2026-09-16",
        )
        replay = second["run"]["metadata"][
            "next_day_boot_checkpoint_consumption"
        ]
        self.assertEqual(replay["status"], "PASS")
        self.assertFalse(
            replay["checkpoint_consumed_this_run"]
        )
        self.assertTrue(
            replay["checkpoint_already_consumed"]
        )
        self.assertEqual(
            replay["original_consumed_run_id"],
            first["run"]["run_id"],
        )
        self.assertEqual(
            replay["original_consumed_boot_receipt_id"],
            first["run"]["boot_receipt_id"],
        )

        with self.store.connect() as con:
            after = con.execute(
                """
                SELECT consumed_run_id,consumed_boot_receipt_id,
                       consumed_at
                FROM relational_next_day_boot_checkpoints
                WHERE checkpoint_id=?
                """,
                (checkpoint_id,),
            ).fetchone()
        self.assertEqual(
            after["consumed_run_id"],
            consumed["consumed_run_id"],
        )
        self.assertEqual(
            after["consumed_boot_receipt_id"],
            consumed["consumed_boot_receipt_id"],
        )
        self.assertEqual(
            after["consumed_at"],
            consumed["consumed_at"],
        )

    def test_tampered_next_day_checkpoint_blocks_boot_before_analytics(self):
        record = self.close()
        checkpoint_id = record[
            "next_day_boot_checkpoint"
        ]["checkpoint_id"]
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_next_day_boot_checkpoints
                SET checkpoint_sha256='tampered'
                WHERE checkpoint_id=?
                """,
                (checkpoint_id,),
            )

        with self.assertRaisesRegex(
            RuntimeError,
            "MSC-RC-NEXT-DAY-CHECKPOINT-001",
        ):
            self.runtime.cold_start(
                self.relation_id,
                local_date="2026-09-16",
            )

        with self.store.connect() as con:
            failed = con.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE relation_id=?
                ORDER BY started_at DESC LIMIT 1
                """,
                (self.relation_id,),
            ).fetchone()
            head = con.execute(
                """
                SELECT status FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (self.relation_id,),
            ).fetchone()
            durable = con.execute(
                """
                SELECT status,consumed_at
                FROM relational_next_day_boot_checkpoints
                WHERE checkpoint_id=?
                """,
                (checkpoint_id,),
            ).fetchone()
            feature_count = con.execute(
                """
                SELECT COUNT(*) FROM relational_feature_results
                WHERE run_id=?
                """,
                (failed["run_id"],),
            ).fetchone()[0]
            boot_receipt = con.execute(
                """
                SELECT status,payload_json
                FROM relational_runtime_receipts
                WHERE run_id=? AND receipt_kind='BOOT'
                """,
                (failed["run_id"],),
            ).fetchone()

        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(
            failed["error_code"],
            "MSC-RC-NEXT-DAY-CHECKPOINT-001",
        )
        self.assertEqual(
            head["status"],
            "NEXT_DAY_CHECKPOINT_BLOCKED",
        )
        self.assertEqual(durable["status"], "READY")
        self.assertIsNone(durable["consumed_at"])
        self.assertEqual(feature_count, 0)
        self.assertEqual(boot_receipt["status"], "BLOCKED")
        payload = __import__("json").loads(
            boot_receipt["payload_json"]
        )
        self.assertEqual(
            payload[
                "next_day_boot_checkpoint_consumption"
            ]["status"],
            "BLOCKED",
        )
        self.assertIn(
            "checkpoint_hash_matches",
            payload[
                "next_day_boot_checkpoint_consumption"
            ]["failures"],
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
