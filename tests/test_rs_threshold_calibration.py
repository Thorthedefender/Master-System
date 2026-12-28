import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_registry import (
    RelationalCalibrationRegistry,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_rs_threshold_calibration import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    RSThresholdCalibrationEngine,
    rs_calibration_v03_source_gap,
)


class RSThresholdCalibrationEngineTests(unittest.TestCase):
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
        self.registry = RelationalCalibrationRegistry(self.store)
        self.lineage = self.registry.register_source_calibration(
            relation_id=self.relation_id,
            version="LT-RS-CAL-0.8",
            semantic_schema="LT-RS-ACTION-SEM-0.1",
            source_status="VALIDATED_AND_PROMOTED",
            source_kind="learning_thor_calibration_state",
            source_ref="artifact-calibration-state",
            source_revision_id="a" * 64,
            source_horizon="2026-09-12T15:57:00-05:00",
            legacy_promoted=True,
            payload={
                "runnable_profile_complete": False,
                "legacy_promotion_is_source_lineage_only": True,
            },
        )
        self.engine = RSThresholdCalibrationEngine(
            self.store,
            self.registry,
        )

    def tearDown(self):
        self.temp.cleanup()

    def anchor(
        self,
        *,
        domain="S",
        rung=1,
        actor_mode="Thor/output",
        threshold_family="Activation",
        anchor_kind="OCCURRENCE",
        pre_r=None,
        pre_s=None,
        confidence="MEDIUM-HIGH",
        source_tier="tier1",
        source_ref="sept12:13:54",
        source_basis="clean causal pre-action state",
        runtime_eligible=False,
    ):
        return {
            "domain": domain,
            "rung": rung,
            "actor_mode": actor_mode,
            "threshold_family": threshold_family,
            "anchor_kind": anchor_kind,
            "pre_r": pre_r if pre_r is not None else [42, 12, 9, 4, 1],
            "pre_s": pre_s if pre_s is not None else [8, 3, 2, 1, 0],
            "confidence": confidence,
            "source_tier": source_tier,
            "source_ref": source_ref,
            "source_basis": source_basis,
            "event_time": "2026-09-12T13:54:00-05:00",
            "available_to_engine_at": "2026-09-12T13:54:00-05:00",
            "runtime_eligible": runtime_eligible,
        }

    def evaluate(self, anchors):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            source_lineage_id=self.lineage["lineage_id"],
            anchor_history=anchors,
        )

    def test_occurrence_anchor_creates_partial_mode_specific_region(self):
        result = self.evaluate([self.anchor()])
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "PARTIAL_RS_THRESHOLD_CALIBRATION_RESOLVED",
        )
        self.assertEqual(result["status"], "CALIBRATION_PARTIAL")
        self.assertEqual(result["calibrated_entry_count"], 1)
        entry = result["result"]["calibrated_entries"][0]
        self.assertEqual(entry["domain"], "S")
        self.assertEqual(entry["rung"], 1)
        self.assertEqual(entry["actor_mode"], "Thor/output")
        self.assertEqual(entry["threshold_family"], "ACTIVATION")
        self.assertEqual(entry["lower_bound"], "UNRESOLVED")
        self.assertEqual(entry["r_region"]["low"], [42.0, 12.0, 9.0, 4.0, 1.0])
        self.assertTrue(result["verification"]["ok"])

    def test_multiple_occurrences_form_bounded_region_without_point_fit(self):
        first = self.anchor()
        second = self.anchor(
            source_ref="sept12:later",
            pre_r=[43, 13, 10, 4, 1],
            pre_s=[10, 4, 3, 2, 0],
        )
        result = self.evaluate([first, second])
        entry = result["result"]["calibrated_entries"][0]
        self.assertEqual(entry["r_region"]["low"], [42.0, 12.0, 9.0, 4.0, 1.0])
        self.assertEqual(entry["r_region"]["high"], [43.0, 13.0, 10.0, 4.0, 1.0])
        self.assertEqual(entry["s_region"]["low"], [8.0, 3.0, 2.0, 1.0, 0.0])
        self.assertEqual(entry["s_region"]["high"], [10.0, 4.0, 3.0, 2.0, 0.0])
        self.assertEqual(entry["lower_bound"], "UNRESOLVED")

    def test_r4_receive_high_confidence_is_calibrated_partial(self):
        result = self.evaluate(
            [
                self.anchor(
                    domain="R",
                    rung=4,
                    actor_mode="Ellie/receive",
                    threshold_family="Receive",
                    pre_r=[43, 13, 10, 4, 1],
                    pre_s=[10, 4, 3, 2, 0],
                    confidence="HIGH",
                    source_ref="sept12:15:52",
                )
            ]
        )
        entry = result["result"]["calibrated_entries"][0]
        self.assertEqual(entry["status"], "CALIBRATED-PARTIAL")
        self.assertEqual(entry["confidence"], "HIGH")

    def test_r2_maintenance_medium_high_stays_provisional(self):
        result = self.evaluate(
            [
                self.anchor(
                    domain="R",
                    rung=2,
                    actor_mode="Ellie/output",
                    threshold_family="Maintenance",
                    pre_r=[45, 14, 11, 5, 2],
                    pre_s=[11, 5, 4, 2, 0],
                    confidence="MEDIUM-HIGH",
                    source_ref="sept12:15:53-15:55",
                )
            ]
        )
        self.assertEqual(
            result["result"]["calibrated_entries"][0]["status"],
            "PROVISIONAL",
        )

    def test_actor_mode_and_threshold_family_are_not_collapsed(self):
        anchors = [
            self.anchor(
                actor_mode="Thor/output",
                threshold_family="Activation",
                source_ref="a",
            ),
            self.anchor(
                actor_mode="Ellie/receive",
                threshold_family="Receive",
                source_ref="b",
            ),
        ]
        result = self.evaluate(anchors)
        self.assertEqual(result["calibrated_entry_count"], 2)
        keys = {
            (item["actor_mode"], item["threshold_family"])
            for item in result["result"]["calibrated_entries"]
        }
        self.assertEqual(
            keys,
            {("Thor/output", "ACTIVATION"), ("Ellie/receive", "RECEIVE")},
        )

    def test_unsupported_upper_rungs_remain_unresolved(self):
        result = self.evaluate([self.anchor()])
        unresolved = result["result"]["unresolved_rungs"]
        self.assertIn("R10", unresolved)
        self.assertIn("S10", unresolved)
        self.assertNotIn("S1", unresolved)
        self.assertFalse(result["result"]["complete_numeric_r1_r10_lattice"])
        self.assertFalse(result["result"]["complete_numeric_s1_s10_lattice"])

    def test_gate_censored_anchor_is_excluded(self):
        anchor = self.anchor(
            anchor_kind="GATE_CENSORED",
            source_ref="germany-intoxication",
            source_basis="hard gate calibration only",
        )
        result = self.evaluate([anchor])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_VALID_CALIBRATION_ANCHOR",
        )
        self.assertEqual(result["excluded_anchor_count"], 1)
        self.assertEqual(
            result["result"]["excluded_anchors"][0]["reason"],
            "GATE_CENSORED_NOT_POSITIVE_THRESHOLD_ANCHOR",
        )

    def test_invalid_positive_anchor_is_excluded(self):
        result = self.evaluate(
            [self.anchor(anchor_kind="INVALID_POSITIVE", source_ref="invalid")]
        )
        self.assertEqual(result["calibrated_entry_count"], 0)
        self.assertEqual(
            result["result"]["excluded_anchors"][0]["reason"],
            "INVALID_POSITIVE_ANCHOR_EXCLUDED",
        )

    def test_pending_unread_is_not_nonoccurrence(self):
        result = self.evaluate(
            [self.anchor(anchor_kind="PENDING_UNREAD", source_ref="pending")]
        )
        self.assertEqual(
            result["result"]["excluded_anchors"][0]["reason"],
            "PENDING_UNREAD_NOT_NONOCCURRENCE",
        )

    def test_short_unresolved_window_is_not_zero_output(self):
        result = self.evaluate(
            [self.anchor(anchor_kind="SHORT_UNRESOLVED", source_ref="short")]
        )
        self.assertEqual(
            result["result"]["excluded_anchors"][0]["reason"],
            "SHORT_UNRESOLVED_WINDOW_NOT_ZERO_OUTPUT",
        )

    def test_threshold_does_not_imply_hidden_desire_consent_or_guaranteed_behavior(self):
        result = self.evaluate([self.anchor()])
        entry = result["result"]["calibrated_entries"][0]
        self.assertFalse(entry["threshold_is_hidden_desire"])
        self.assertFalse(entry["threshold_is_consent"])
        self.assertFalse(entry["threshold_guarantees_behavior"])
        metadata = result["metadata"]
        self.assertFalse(metadata["threshold_implies_hidden_desire"])
        self.assertFalse(metadata["threshold_implies_consent"])
        self.assertFalse(metadata["threshold_guarantees_behavior"])

    def test_output_is_tier3_and_cannot_upgrade_source_tier(self):
        result = self.evaluate(
            [self.anchor(source_tier="tier1")]
        )
        self.assertEqual(result["metadata"]["output_source_tier"], "tier3")
        self.assertFalse(result["metadata"]["derived_output_can_upgrade_source_tier"])
        self.assertEqual(
            result["result"]["calibrated_entries"][0]["source_tiers"],
            ["tier1"],
        )

    def test_historical_and_live_anchor_presence_are_preserved(self):
        result = self.evaluate(
            [
                self.anchor(source_ref="historical", runtime_eligible=False),
                self.anchor(source_ref="live", runtime_eligible=True),
            ]
        )
        entry = result["result"]["calibrated_entries"][0]
        self.assertTrue(entry["historical_anchor_present"])
        self.assertTrue(entry["live_anchor_present"])

    def test_foundation_lineage_remains_non_runnable_and_unpromoted_by_evaluation(self):
        result = self.evaluate([self.anchor()])
        lineage = result["source_manifest"]["calibration_lineage"]
        self.assertEqual(lineage["version"], "LT-RS-CAL-0.8")
        self.assertFalse(lineage["runnable_profile_created"])
        self.assertFalse(result["profile_promoted"])
        self.assertTrue(result["result"]["source_profile_remains_lineage_only"])

    def test_evaluation_mutates_no_authoritative_state(self):
        metadata = self.evaluate([self.anchor()])["metadata"]
        for key in (
            "evaluation_mutates_source_evidence",
            "evaluation_mutates_wall_state",
            "evaluation_mutates_action_semantics",
            "evaluation_mutates_gate_state",
            "evaluation_mutates_consent",
            "evaluation_mutates_relationship_state",
            "evaluation_promotes_calibration_profile",
            "evaluation_mutates_calibration_overlay",
        ):
            self.assertFalse(metadata[key])

    def test_adjacent_calibration_capabilities_remain_separate(self):
        metadata = self.evaluate([self.anchor()])["metadata"]
        self.assertFalse(metadata["cap_137_freeze_policy_implemented_here"])
        self.assertFalse(metadata["cap_138_center_hold_implemented_here"])
        self.assertFalse(metadata["cap_139_confidence_strengthening_implemented_here"])
        self.assertFalse(metadata["cap_196_residual_tracking_implemented_here"])
        self.assertFalse(
            metadata["cap_369_clean_nonoccurrence_anchor_implemented_here"]
        )

    def test_bad_domain_rung_and_vector_fail_closed(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate([self.anchor(domain="X")])
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate([self.anchor(rung=11)])
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate([self.anchor(pre_r=[1, 2])])

    def test_source_tier_and_confidence_are_validated(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate([self.anchor(source_tier="tier9")])
        with self.assertRaisesRegex(ValueError, "confidence"):
            self.evaluate([self.anchor(confidence="CERTAIN")])

    def test_wrong_relation_lineage_rejects(self):
        other = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="Other",
        )
        with self.assertRaisesRegex(ValueError, "does not belong"):
            self.engine.evaluate(
                relation_id=other["relation_id"],
                source_lineage_id=self.lineage["lineage_id"],
                anchor_history=[self.anchor()],
            )

    def test_wrong_source_kind_lineage_rejects(self):
        lineage = self.registry.register_source_calibration(
            relation_id=self.relation_id,
            version="LT-RS-CAL-0.8-WRONG-KIND",
            semantic_schema="LT-RS-ACTION-SEM-0.1",
            source_status="VALIDATED_AND_PROMOTED",
            source_kind="manual_calibration",
            source_ref="wrong-kind-calibration",
            source_revision_id="c" * 64,
            source_horizon="2026-09-12T15:57:00-05:00",
            legacy_promoted=True,
            payload={},
        )
        with self.assertRaisesRegex(ValueError, "not Learning Thor calibration state"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                source_lineage_id=lineage["lineage_id"],
                anchor_history=[self.anchor()],
            )

    def test_nonpromoted_source_lineage_rejects(self):
        lineage = self.registry.register_source_calibration(
            relation_id=self.relation_id,
            version="LT-RS-CAL-DRAFT",
            semantic_schema="LT-RS-ACTION-SEM-0.1",
            source_status="DRAFT",
            source_kind="learning_thor_calibration_state",
            source_ref="draft-calibration",
            source_revision_id="b" * 64,
            source_horizon="2026-09-12T15:57:00-05:00",
            legacy_promoted=False,
            payload={},
        )
        with self.assertRaisesRegex(ValueError, "source calibration status is not promoted"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                source_lineage_id=lineage["lineage_id"],
                anchor_history=[self.anchor()],
            )

    def test_equivalent_request_deduplicates_after_verification(self):
        anchors = [self.anchor()]
        first = self.evaluate(anchors)
        second = self.evaluate(anchors)
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_anchor_history_creates_new_receipt(self):
        first = self.evaluate([self.anchor(source_ref="source-a")])
        second = self.evaluate(
            [
                self.anchor(
                    source_ref="source-b",
                    pre_r=[43, 13, 10, 4, 1],
                )
            ]
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(self.engine.verify_evaluation(first["evaluation_id"])["ok"])

    def test_tamper_detection_blocks_deduped_readback(self):
        anchors = [self.anchor()]
        first = self.evaluate(anchors)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE rs_threshold_calibration_evaluations
                SET result_state='TAMPERED'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("result_state_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.evaluate(anchors)

    def test_tampered_result_payload_is_detected_by_source_hash(self):
        first = self.evaluate([self.anchor()])
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT result_json FROM rs_threshold_calibration_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            payload = __import__("json").loads(row["result_json"])
            payload["calibrated_entries"][0]["lower_bound"] = [1, 2, 3]
            con.execute(
                """
                UPDATE rs_threshold_calibration_evaluations
                SET result_json=?
                WHERE evaluation_id=?
                """,
                (__import__("json").dumps(payload), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("unexpected_numeric_lower_bound", verification["errors"])
        self.assertIn("source_manifest_sha256_mismatch", verification["errors"])

    def test_list_and_required_identity_validation(self):
        item = self.evaluate([self.anchor()])
        items = self.engine.list_evaluations(self.relation_id)
        self.assertIn(item["evaluation_id"], [x["evaluation_id"] for x in items])
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                source_lineage_id=self.lineage["lineage_id"],
                anchor_history=[self.anchor()],
            )
        with self.assertRaisesRegex(ValueError, "anchor_history"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                source_lineage_id=self.lineage["lineage_id"],
                anchor_history=[],
            )

    def test_authority_partition_is_explicit(self):
        metadata = self.evaluate([self.anchor()])["metadata"]
        self.assertEqual(metadata["primary_authority_law"], PRIMARY_AUTHORITY_LAW)
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertEqual(
            metadata["owner"],
            "Calibration/Action Threshold Calibrator",
        )


    def test_gap009_descriptor_preserves_reported_lineage_without_values(self):
        gap = rs_calibration_v03_source_gap()
        self.assertEqual(gap["audit_reported_recovered_versions"],
                         ["0.1", "0.2", "0.4", "0.5", "0.6", "0.7", "0.8"])
        self.assertEqual(gap["missing_version"], "0.3")
        self.assertEqual(gap["definition_status"], "UNKNOWN")
        self.assertEqual(gap["threshold_semantics_status"], "UNKNOWN")
        self.assertEqual(gap["historical_existence_status"], "UNKNOWN")
        self.assertFalse(gap["evaluation_permitted"])
        self.assertFalse(gap["definition_reconstructed"])
        self.assertFalse(gap["source_bytes_verified"])

    def test_gap009_descriptor_fresh_each_call(self):
        gap = rs_calibration_v03_source_gap()
        gap["audit_reported_recovered_versions"].append("0.3")
        self.assertNotIn("0.3", rs_calibration_v03_source_gap()["audit_reported_recovered_versions"])

    def test_gap009_claimed_promotion_cannot_enable_missing_version(self):
        for i, version in enumerate(("LT-RS-CAL-0.3", "lt-rs-cal-0.3", "v0.3", "0.3")):
            with self.subTest(version=version):
                lineage = self.registry.register_source_calibration(
                    relation_id=self.relation_id, version=version,
                    semantic_schema="LT-RS-ACTION-SEM-0.1",
                    source_status="VALIDATED_AND_PROMOTED",
                    source_kind="learning_thor_calibration_state",
                    source_ref="synthetic-missing-version-" + str(i),
                    source_revision_id="b" * 64,
                    source_horizon="2026-09-12T15:57:00-05:00",
                    legacy_promoted=True, payload={},
                )
                with self.assertRaisesRegex(ValueError, "GAP-009"):
                    self.engine.evaluate(
                        relation_id=self.relation_id,
                        source_lineage_id=lineage["lineage_id"],
                        anchor_history=[self.anchor()],
                    )
        self.assertEqual(self.engine.list_evaluations(self.relation_id), [])

    def test_gap009_other_recovered_version_still_evaluates(self):
        item = self.evaluate([self.anchor()])
        self.assertEqual(item["source_version"], "LT-RS-CAL-0.8")
        self.assertTrue(item["verification"]["ok"])


if __name__ == "__main__":
    unittest.main()
