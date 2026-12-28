import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_calibration_freeze_policy import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    REQUIRED_WRITE_RULES,
    SCHEMA,
    CalibrationFreezePolicyEngine,
)
from services.relational.msc_relational_calibration_registry import (
    RelationalCalibrationRegistry,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class CalibrationFreezePolicyEngineTests(unittest.TestCase):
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
        self.lineage = self.make_lineage()
        self.engine = CalibrationFreezePolicyEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def make_lineage(
        self,
        *,
        version="LT-RS-CAL-0.8",
        source_kind="learning_thor_calibration_state",
        source_status="VALIDATED_AND_PROMOTED",
        legacy_promoted=True,
        write_rules=None,
        relation_id=None,
        revision="a",
    ):
        return self.registry.register_source_calibration(
            relation_id=relation_id or self.relation_id,
            version=version,
            semantic_schema="LT-RS-ACTION-SEM-0.1",
            source_status=source_status,
            source_kind=source_kind,
            source_ref=f"calibration-{version}-{revision}",
            source_revision_id=revision * 64,
            source_horizon="2026-09-12T15:57:00-05:00",
            legacy_promoted=legacy_promoted,
            payload={
                "write_rules": (
                    dict(REQUIRED_WRITE_RULES)
                    if write_rules is None
                    else write_rules
                ),
                "legacy_promotion_is_source_lineage_only": True,
            },
        )

    @staticmethod
    def residual(
        *,
        value=0.25,
        motion=True,
        source_tier="tier3",
        runtime_eligible=True,
        source_ref="candidate-residual:1",
    ):
        return {
            "candidate_key": "R2-maintenance",
            "residual_value": value,
            "material_motion_requested": motion,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": "2026-09-15T15:43:00-05:00",
            "runtime_eligible": runtime_eligible,
        }

    @staticmethod
    def new_source(
        *,
        is_new=True,
        runtime_eligible=True,
        source_tier="tier1",
        revision="b",
        source_ref="timeline:new-packet",
    ):
        return {
            "source_ref": source_ref,
            "source_revision_id": revision * 64,
            "source_tier": source_tier,
            "source_horizon": "2026-09-15T16:00:00-05:00",
            "is_new_since_calibration_horizon": is_new,
            "runtime_eligible": runtime_eligible,
        }

    @staticmethod
    def model_bug(*, confirmed=True):
        return {
            "bug_id": "CAL-BUG-001",
            "source_ref": "bug-report:CAL-BUG-001",
            "correction_scope": "threshold transform implementation",
            "confirmed": confirmed,
        }

    def evaluate(
        self,
        *,
        residual=None,
        new_source=None,
        model_bug=None,
        lineage_id=None,
    ):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            source_lineage_id=lineage_id or self.lineage["lineage_id"],
            candidate_residual=(
                self.residual() if residual is None else residual
            ),
            new_source=new_source,
            model_bug=model_bug,
        )

    def test_no_new_source_or_bug_freezes_material_motion(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "CALIBRATION_FROZEN_NO_NEW_SOURCE_OR_MODEL_BUG",
        )
        self.assertEqual(result["status"], "FROZEN")
        self.assertTrue(result["freeze_active"])
        self.assertFalse(result["material_motion_eligible"])
        self.assertTrue(result["verification"]["ok"])

    def test_residual_magnitude_does_not_unfreeze(self):
        low = self.evaluate(residual=self.residual(value=0.001))
        high = self.evaluate(
            residual=self.residual(value=999999.0, source_ref="candidate:huge")
        )
        self.assertTrue(low["freeze_active"])
        self.assertTrue(high["freeze_active"])
        self.assertFalse(
            high["candidate_residual"]["residual_magnitude_unfreezes_calibration"]
        )

    def test_new_governed_source_makes_motion_eligible_pending_validation(self):
        result = self.evaluate(new_source=self.new_source())
        self.assertEqual(
            result["result_state"],
            "MATERIAL_MOTION_ELIGIBLE_NEW_SOURCE_PENDING_VALIDATION",
        )
        self.assertEqual(result["status"], "ELIGIBLE_PENDING_VALIDATION")
        self.assertFalse(result["freeze_active"])
        self.assertTrue(result["material_motion_eligible"])

    def test_late_historical_new_source_can_enter_validation_without_becoming_live(self):
        result = self.evaluate(
            new_source=self.new_source(runtime_eligible=False)
        )
        self.assertTrue(result["material_motion_eligible"])
        self.assertFalse(result["new_source"]["runtime_eligible"])
        self.assertTrue(
            result["metadata"]["late_historical_new_source_can_enter_validation"]
        )
        self.assertFalse(
            result["metadata"]["late_historical_new_source_becomes_live_state"]
        )

    def test_nonnew_source_does_not_unfreeze(self):
        result = self.evaluate(new_source=self.new_source(is_new=False))
        self.assertTrue(result["freeze_active"])
        self.assertFalse(result["material_motion_eligible"])

    def test_confirmed_model_bug_makes_motion_eligible_pending_validation(self):
        result = self.evaluate(model_bug=self.model_bug(confirmed=True))
        self.assertEqual(
            result["result_state"],
            "MATERIAL_MOTION_ELIGIBLE_MODEL_BUG_PENDING_VALIDATION",
        )
        self.assertTrue(result["material_motion_eligible"])
        self.assertFalse(result["profile_promoted"])

    def test_unconfirmed_model_bug_does_not_unfreeze(self):
        result = self.evaluate(model_bug=self.model_bug(confirmed=False))
        self.assertEqual(
            result["result_state"],
            "CALIBRATION_FROZEN_NO_NEW_SOURCE_OR_MODEL_BUG",
        )
        self.assertTrue(result["freeze_active"])

    def test_new_source_and_bug_are_preserved_as_combined_basis(self):
        result = self.evaluate(
            new_source=self.new_source(),
            model_bug=self.model_bug(),
        )
        self.assertEqual(
            result["result_state"],
            "MATERIAL_MOTION_ELIGIBLE_NEW_SOURCE_AND_MODEL_BUG_PENDING_VALIDATION",
        )
        self.assertEqual(
            result["eligibility_basis"],
            "NEW_GOVERNED_SOURCE_AND_CONFIRMED_MODEL_BUG",
        )

    def test_no_material_motion_request_remains_frozen(self):
        result = self.evaluate(residual=self.residual(motion=False))
        self.assertEqual(
            result["result_state"],
            "FREEZE_ACTIVE_NO_MATERIAL_MOTION_REQUEST",
        )
        self.assertTrue(result["freeze_active"])
        self.assertFalse(result["material_motion_eligible"])

    def test_missing_candidate_residual_is_explicit_unknown(self):
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            source_lineage_id=self.lineage["lineage_id"],
            candidate_residual=None,
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_MISSING_CANDIDATE_RESIDUAL",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertTrue(result["freeze_active"])

    def test_candidate_can_stage_while_frozen_but_not_promote(self):
        result = self.evaluate()
        manifest = result["source_manifest"]["source_contract"]
        self.assertTrue(result["candidate_residual"])
        self.assertTrue(result["metadata"]["candidate_staging_allowed_while_frozen"])
        self.assertTrue(manifest["growth_engine_may_stage_candidate_updates"])
        self.assertFalse(
            manifest["growth_engine_may_promote_without_replay_validation"]
        )
        self.assertFalse(result["profile_promoted"])

    def test_eligibility_is_not_promotion_or_center_movement(self):
        result = self.evaluate(new_source=self.new_source())
        self.assertTrue(result["material_motion_eligible"])
        self.assertFalse(result["metadata"]["eligibility_is_promotion"])
        self.assertFalse(result["metadata"]["eligibility_is_center_movement"])
        self.assertFalse(result["thresholds_mutated"])
        self.assertFalse(result["wall_mutated"])

    def test_repeated_model_run_and_simulator_output_cannot_unfreeze(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["repeated_model_run_can_unfreeze"])
        self.assertFalse(metadata["simulator_output_can_unfreeze"])
        self.assertFalse(metadata["live_wall_recenter_can_unfreeze_thresholds"])

    def test_source_write_rules_are_frozen_into_manifest(self):
        result = self.evaluate()
        lineage = result["source_manifest"]["calibration_lineage"]
        self.assertEqual(lineage["write_rules"], REQUIRED_WRITE_RULES)
        contract = result["source_manifest"]["source_contract"]
        self.assertTrue(contract["never_overwrite_previous_version"])
        self.assertTrue(contract["promote_only_after_validation"])
        self.assertEqual(
            contract["no_new_source_repeated_run_result"],
            "NO_MATERIAL_THRESHOLD_CHANGE",
        )

    def test_mismatched_write_rule_fails_closed(self):
        rules = dict(REQUIRED_WRITE_RULES)
        rules["new_source_required_for_material_motion_unless_model_bug_correction"] = False
        lineage = self.make_lineage(
            version="LT-RS-CAL-BAD-RULE",
            write_rules=rules,
            revision="c",
        )
        with self.assertRaisesRegex(ValueError, "write rule mismatch"):
            self.evaluate(lineage_id=lineage["lineage_id"])

    def test_wrong_source_kind_fails_closed(self):
        lineage = self.make_lineage(
            version="LT-RS-CAL-WRONG-KIND",
            source_kind="manual_calibration",
            revision="d",
        )
        with self.assertRaisesRegex(ValueError, "not Learning Thor calibration state"):
            self.evaluate(lineage_id=lineage["lineage_id"])

    def test_nonpromoted_lineage_fails_closed(self):
        lineage = self.make_lineage(
            version="LT-RS-CAL-DRAFT",
            source_status="DRAFT",
            legacy_promoted=False,
            revision="e",
        )
        with self.assertRaisesRegex(ValueError, "status is not promoted"):
            self.evaluate(lineage_id=lineage["lineage_id"])

    def test_wrong_relation_lineage_fails_closed(self):
        other = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="Other",
        )
        with self.assertRaisesRegex(ValueError, "does not belong"):
            self.engine.evaluate(
                relation_id=other["relation_id"],
                source_lineage_id=self.lineage["lineage_id"],
                candidate_residual=self.residual(),
            )

    def test_candidate_residual_validation_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(residual=self.residual(source_tier="tier9"))
        bad = self.residual()
        bad["residual_value"] = float("inf")
        with self.assertRaisesRegex(ValueError, "finite"):
            self.evaluate(residual=bad)
        bad = self.residual()
        bad["material_motion_requested"] = "yes"
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(residual=bad)

    def test_new_source_validation_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "sha256"):
            self.evaluate(
                new_source=self.new_source(revision="x")
            )
        bad = self.new_source()
        bad["is_new_since_calibration_horizon"] = "yes"
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(new_source=bad)

    def test_model_bug_requires_explicit_confirmation_boolean(self):
        bad = self.model_bug()
        bad["confirmed"] = "true"
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(model_bug=bad)

    def test_source_tier_is_preserved_and_output_is_tier3(self):
        result = self.evaluate(
            residual=self.residual(source_tier="tier2"),
            new_source=self.new_source(source_tier="tier1"),
        )
        self.assertEqual(result["candidate_residual"]["source_tier"], "tier2")
        self.assertEqual(result["new_source"]["source_tier"], "tier1")
        self.assertEqual(result["metadata"]["output_source_tier"], "tier3")
        self.assertFalse(result["metadata"]["derived_output_can_upgrade_source_tier"])

    def test_no_authoritative_mutation_occurs(self):
        metadata = self.evaluate(new_source=self.new_source())["metadata"]
        for key in (
            "evaluation_mutates_source_evidence",
            "evaluation_mutates_wall_state",
            "evaluation_mutates_thresholds",
            "evaluation_mutates_calibration_overlay",
            "evaluation_promotes_calibration_profile",
            "evaluation_overwrites_prior_calibration",
        ):
            self.assertFalse(metadata[key])

    def test_adjacent_calibration_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "cap_138_center_hold_implemented_here",
            "cap_139_confidence_strengthening_implemented_here",
            "cap_196_residual_tracking_implemented_here",
            "cap_197_candidate_staging_implemented_here",
            "cap_198_historical_replay_validation_implemented_here",
            "cap_199_append_only_promotion_implemented_here",
        ):
            self.assertFalse(metadata[key])

    def test_equivalent_request_deduplicates_after_verification(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_residual_or_source_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            residual=self.residual(value=0.5, source_ref="candidate:changed")
        )
        third = self.evaluate(
            residual=self.residual(value=0.5, source_ref="candidate:changed"),
            new_source=self.new_source(),
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertNotEqual(second["evaluation_id"], third["evaluation_id"])
        self.assertTrue(self.engine.verify_evaluation(first["evaluation_id"])["ok"])

    def test_tamper_detection_blocks_deduped_readback(self):
        first = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE calibration_freeze_policy_evaluations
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
                FROM calibration_freeze_policy_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["candidate_residual"]["residual_value"] = 999.0
            con.execute(
                """
                UPDATE calibration_freeze_policy_evaluations
                SET source_manifest_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(manifest), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("candidate_residual_mismatch", verification["errors"])
        self.assertIn("source_manifest_sha256_mismatch", verification["errors"])

    def test_list_and_required_identity_validation(self):
        item = self.evaluate()
        items = self.engine.list_evaluations(self.relation_id)
        self.assertIn(item["evaluation_id"], [x["evaluation_id"] for x in items])
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                source_lineage_id=self.lineage["lineage_id"],
                candidate_residual=self.residual(),
            )

    def test_authority_partition_is_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(metadata["primary_authority_law"], PRIMARY_AUTHORITY_LAW)
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertEqual(metadata["owner"], "Calibration/Freeze Policy")


if __name__ == "__main__":
    unittest.main()
