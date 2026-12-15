import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_automatic_center_hold import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    AutomaticCenterHoldEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class AutomaticCenterHoldEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Learning Thor",
        )
        self.relation_id = relation["relation_id"]
        self.engine = AutomaticCenterHoldEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def state(
        *,
        center=89,
        uncertainty="±2",
        source_tier="tier1",
        runtime_eligible=True,
        state_ref="live-wall:2026-09-15:10:37",
    ):
        return {
            "center": center,
            "uncertainty": uncertainty,
            "state_ref": state_ref,
            "source_horizon": "2026-09-15T10:37:00-05:00",
            "source_tier": source_tier,
            "runtime_eligible": runtime_eligible,
        }

    @staticmethod
    def packet(
        *,
        threshold="BELOW_MOVEMENT_THRESHOLD",
        same_band=True,
        persistent_edge=False,
        direction="SAME_DIRECTION",
        boundary=False,
        source_tier="tier1",
        runtime_eligible=True,
        source_ref="screenshot:15671.jpg",
    ):
        return {
            "movement_threshold_state": threshold,
            "same_band_micro_event": same_band,
            "persistent_edge_displacement": persistent_edge,
            "direction": direction,
            "boundary_gate_blocks_motion": boundary,
            "source_ref": source_ref,
            "source_horizon": "2026-09-15T11:09:00-05:00",
            "source_tier": source_tier,
            "runtime_eligible": runtime_eligible,
        }

    def evaluate(self, *, state=None, packet=None, lane_key="Aff"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            lane_key=lane_key,
            current_state=self.state() if state is None else state,
            packet=self.packet() if packet is None else packet,
        )

    def test_same_band_below_threshold_holds_center(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "CENTER_HOLD_BELOW_MOVEMENT_THRESHOLD",
        )
        self.assertEqual(result["status"], "HOLD")
        self.assertTrue(result["hold_center"])
        self.assertFalse(result["recenter_candidate"])
        self.assertEqual(result["current_state"]["center"], 89)
        self.assertTrue(result["verification"]["ok"])

    def test_hold_preserves_center_exactly(self):
        result = self.evaluate(state=self.state(center=[50, 18, 15, 9, 3]), lane_key="R")
        self.assertEqual(
            result["current_state"]["center"],
            [50.0, 18.0, 15.0, 9.0, 3.0],
        )
        self.assertFalse(result["center_mutated"])

    def test_same_direction_same_band_routes_to_confidence_model_only(self):
        result = self.evaluate()
        self.assertTrue(result["confidence_route_eligible"])
        self.assertFalse(result["confidence_mutated"])
        self.assertTrue(
            result["metadata"]["confidence_route_is_cap_139_handoff_only"]
        )

    def test_opposing_below_threshold_still_holds_without_confidence_route(self):
        result = self.evaluate(packet=self.packet(direction="OPPOSING"))
        self.assertTrue(result["hold_center"])
        self.assertFalse(result["confidence_route_eligible"])

    def test_mixed_below_threshold_still_holds_without_confidence_route(self):
        result = self.evaluate(packet=self.packet(direction="MIXED"))
        self.assertTrue(result["hold_center"])
        self.assertFalse(result["confidence_route_eligible"])

    def test_non_same_band_below_threshold_holds_without_same_band_basis(self):
        result = self.evaluate(packet=self.packet(same_band=False))
        self.assertTrue(result["hold_center"])
        self.assertEqual(result["eligibility_basis"], "BELOW_MOVEMENT_THRESHOLD")
        self.assertFalse(result["confidence_route_eligible"])

    def test_at_or_above_threshold_creates_candidate_but_does_not_move(self):
        result = self.evaluate(
            packet=self.packet(threshold="AT_OR_ABOVE_MOVEMENT_THRESHOLD")
        )
        self.assertEqual(
            result["result_state"],
            "RECENTER_CANDIDATE_AT_OR_ABOVE_THRESHOLD_PENDING_REVIEW",
        )
        self.assertTrue(result["hold_center"])
        self.assertTrue(result["recenter_candidate"])
        self.assertFalse(result["center_mutated"])

    def test_persistent_edge_displacement_creates_candidate(self):
        result = self.evaluate(
            packet=self.packet(persistent_edge=True)
        )
        self.assertEqual(
            result["result_state"],
            "RECENTER_CANDIDATE_PERSISTENT_EDGE_DISPLACEMENT_PENDING_REVIEW",
        )
        self.assertTrue(result["recenter_candidate"])
        self.assertTrue(result["hold_center"])

    def test_persistent_edge_takes_precedence_over_below_threshold(self):
        result = self.evaluate(
            packet=self.packet(
                threshold="BELOW_MOVEMENT_THRESHOLD",
                persistent_edge=True,
            )
        )
        self.assertEqual(
            result["eligibility_basis"],
            "PERSISTENT_EDGE_DISPLACEMENT",
        )

    def test_boundary_gate_override_blocks_candidate(self):
        result = self.evaluate(
            packet=self.packet(
                threshold="AT_OR_ABOVE_MOVEMENT_THRESHOLD",
                persistent_edge=True,
                boundary=True,
            )
        )
        self.assertEqual(
            result["result_state"],
            "CENTER_HOLD_BOUNDARY_GATE_OVERRIDE",
        )
        self.assertTrue(result["hold_center"])
        self.assertFalse(result["recenter_candidate"])

    def test_unknown_movement_threshold_is_explicit_unknown_and_holds(self):
        result = self.evaluate(
            packet=self.packet(threshold="UNKNOWN")
        )
        self.assertEqual(result["result_state"], "UNKNOWN_MOVEMENT_THRESHOLD")
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertTrue(result["hold_center"])
        self.assertFalse(result["recenter_candidate"])

    def test_historical_packet_is_receipt_only(self):
        result = self.evaluate(
            packet=self.packet(runtime_eligible=False)
        )
        self.assertEqual(
            result["result_state"],
            "HISTORICAL_CENTER_HOLD_RECEIPT_ONLY",
        )
        self.assertEqual(result["status"], "HISTORICAL_ONLY")
        self.assertFalse(result["confidence_route_eligible"])

    def test_historical_state_is_receipt_only(self):
        result = self.evaluate(
            state=self.state(runtime_eligible=False)
        )
        self.assertEqual(
            result["result_state"],
            "HISTORICAL_CENTER_HOLD_RECEIPT_ONLY",
        )
        self.assertFalse(result["metadata"]["historical_packet_self_promotes_live"])

    def test_no_universal_numeric_threshold_is_invented(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["numeric_universal_movement_threshold_invented"])
        self.assertTrue(metadata["below_threshold_packet_holds_center"])

    def test_same_band_microevents_do_not_mechanically_recenter(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["same_band_microevent_mechanically_recenters"])

    def test_candidate_is_not_center_move(self):
        result = self.evaluate(
            packet=self.packet(threshold="AT_OR_ABOVE_MOVEMENT_THRESHOLD")
        )
        self.assertTrue(result["recenter_candidate"])
        self.assertFalse(result["metadata"]["recenter_candidate_moves_center"])
        self.assertFalse(result["center_mutated"])

    def test_no_confidence_or_floor_delta_is_applied_here(self):
        result = self.evaluate()
        self.assertFalse(result["confidence_mutated"])
        self.assertFalse(result["metadata"]["evaluation_mutates_floor"])
        self.assertFalse(result["metadata"]["evaluation_mutates_confidence"])

    def test_source_tiers_are_preserved_and_output_is_tier3(self):
        result = self.evaluate(
            state=self.state(source_tier="tier2"),
            packet=self.packet(source_tier="tier1"),
        )
        self.assertEqual(result["current_state"]["source_tier"], "tier2")
        self.assertEqual(result["packet"]["source_tier"], "tier1")
        self.assertEqual(result["metadata"]["output_source_tier"], "tier3")
        self.assertFalse(result["metadata"]["derived_output_can_upgrade_source_tier"])

    def test_center_scalar_vector_and_text_forms_are_preserved(self):
        scalar = self.evaluate(state=self.state(center=94.0))
        vector = self.evaluate(
            state=self.state(
                center=[52, 20, 17, 11, 3],
                state_ref="state-vector",
            ),
            lane_key="R",
        )
        text = self.evaluate(
            state=self.state(center="HOLD_89_PLUS_MINUS_2", state_ref="state-text"),
            lane_key="Aff-text",
        )
        self.assertEqual(scalar["current_state"]["center"], 94.0)
        self.assertEqual(vector["current_state"]["center"], [52.0, 20.0, 17.0, 11.0, 3.0])
        self.assertEqual(text["current_state"]["center"], "HOLD_89_PLUS_MINUS_2")

    def test_bad_current_state_fails_closed(self):
        bad = self.state()
        bad["center"] = float("inf")
        with self.assertRaisesRegex(ValueError, "finite"):
            self.evaluate(state=bad)
        bad = self.state()
        bad["source_tier"] = "tier9"
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(state=bad)
        bad = self.state()
        bad["runtime_eligible"] = "true"
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(state=bad)

    def test_bad_packet_state_fails_closed(self):
        bad = self.packet()
        bad["movement_threshold_state"] = "MAYBE"
        with self.assertRaisesRegex(ValueError, "threshold state"):
            self.evaluate(packet=bad)
        bad = self.packet()
        bad["direction"] = "UP"
        with self.assertRaisesRegex(ValueError, "direction"):
            self.evaluate(packet=bad)
        bad = self.packet()
        bad["persistent_edge_displacement"] = "yes"
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(packet=bad)

    def test_missing_provenance_fails_closed(self):
        bad = self.packet()
        bad["source_ref"] = ""
        with self.assertRaisesRegex(ValueError, "provenance"):
            self.evaluate(packet=bad)
        bad_state = self.state()
        bad_state["state_ref"] = ""
        with self.assertRaisesRegex(ValueError, "provenance"):
            self.evaluate(state=bad_state)

    def test_no_authoritative_mutation_occurs(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "evaluation_mutates_source_evidence",
            "evaluation_mutates_wall_state",
            "evaluation_mutates_center",
            "evaluation_mutates_floor",
            "evaluation_mutates_confidence",
            "evaluation_mutates_thresholds",
            "evaluation_promotes_calibration_profile",
        ):
            self.assertFalse(metadata[key])

    def test_adjacent_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "cap_137_freeze_policy_implemented_here",
            "cap_139_confidence_strengthening_implemented_here",
            "cap_196_residual_tracking_implemented_here",
            "cap_197_candidate_staging_implemented_here",
            "cap_198_replay_validation_implemented_here",
            "cap_199_promotion_implemented_here",
        ):
            self.assertFalse(metadata[key])

    def test_equivalent_request_deduplicates_after_verification(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_packet_or_state_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            packet=self.packet(source_ref="screenshot:changed")
        )
        third = self.evaluate(
            state=self.state(center=90, state_ref="live-wall:changed"),
            packet=self.packet(source_ref="screenshot:changed"),
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertNotEqual(second["evaluation_id"], third["evaluation_id"])
        self.assertTrue(self.engine.verify_evaluation(first["evaluation_id"])["ok"])

    def test_tamper_detection_blocks_deduped_readback(self):
        first = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE automatic_center_hold_evaluations
                SET result_state='TAMPERED'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("result_state_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.evaluate()

    def test_manifest_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT source_manifest_json
                FROM automatic_center_hold_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["packet"]["persistent_edge_displacement"] = True
            con.execute(
                """
                UPDATE automatic_center_hold_evaluations
                SET source_manifest_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(manifest), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("packet_mismatch", verification["errors"])
        self.assertIn("source_manifest_sha256_mismatch", verification["errors"])

    def test_list_filter_and_required_identity_validation(self):
        aff = self.evaluate(lane_key="Aff")
        self.evaluate(
            lane_key="R",
            state=self.state(center=[50, 18, 15, 9, 3], state_ref="state-r"),
            packet=self.packet(source_ref="packet-r"),
        )
        items = self.engine.list_evaluations(self.relation_id, lane_key="Aff")
        self.assertEqual([x["evaluation_id"] for x in items], [aff["evaluation_id"]])
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                lane_key="Aff",
                current_state=self.state(),
                packet=self.packet(),
            )

    def test_authority_partition_is_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(metadata["primary_authority_law"], PRIMARY_AUTHORITY_LAW)
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertEqual(metadata["owner"], "Calibration/Hold Policy")


if __name__ == "__main__":
    unittest.main()
