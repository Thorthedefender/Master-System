import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_calibration_candidate_staging import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    REQUIRED_WRITE_RULES,
    SCHEMA,
    CalibrationCandidateStagingEngine,
)
from services.relational.msc_relational_calibration_registry import (
    RelationalCalibrationRegistry,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class CalibrationCandidateStagingEngineTests(unittest.TestCase):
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
        self.engine = CalibrationCandidateStagingEngine(self.store)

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
    def trigger(
        *,
        kind="RESIDUAL",
        trigger_ref="residual:sample-1",
        source_ref="timeline:packet-1",
        source_tier="tier1",
        runtime_eligible=True,
        source_horizon="2026-09-15T15:43:00-05:00",
    ):
        return {
            "trigger_kind": kind,
            "trigger_ref": trigger_ref,
            "source_ref": source_ref,
            "source_horizon": source_horizon,
            "source_tier": source_tier,
            "runtime_eligible": runtime_eligible,
        }

    @staticmethod
    def proposal(
        *,
        target_key="R2-maintenance",
        previous_state=None,
        candidate_state=None,
        delta=None,
        reason="new naturalistic residual/anchor requires replay",
        material_motion=True,
    ):
        if previous_state is None:
            previous_state = {"status": "PROVISIONAL"}
        if candidate_state is None:
            candidate_state = {"status": "PROVISIONAL_RECHECK"}
        return {
            "target_key": target_key,
            "previous_state": previous_state,
            "candidate_state": candidate_state,
            "delta": delta,
            "reason": reason,
            "material_motion_requested": material_motion,
        }

    @staticmethod
    def anchor(
        *,
        anchor_id="anchor-1",
        metric_key="R2-maintenance",
        kind="OCCURRENCE",
        source_ref="timeline:anchor-1",
        source_tier="tier1",
        runtime_eligible=True,
        source_horizon="2026-09-15T15:43:00-05:00",
        payload=None,
    ):
        return {
            "anchor_id": anchor_id,
            "metric_key": metric_key,
            "anchor_kind": kind,
            "source_ref": source_ref,
            "source_horizon": source_horizon,
            "source_tier": source_tier,
            "source_basis": "naturalistic calibration anchor",
            "runtime_eligible": runtime_eligible,
            "payload": (
                {"pre_action_state": [1, 2, 3]}
                if payload is None
                else payload
            ),
        }

    def evaluate(
        self,
        *,
        candidate_key="candidate:R2-maintenance:v-next",
        trigger=None,
        proposal=None,
        anchors=None,
        lineage_id=None,
    ):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            source_lineage_id=lineage_id or self.lineage["lineage_id"],
            candidate_key=candidate_key,
            trigger=self.trigger() if trigger is None else trigger,
            proposal=self.proposal() if proposal is None else proposal,
            anchor_history=[self.anchor()] if anchors is None else anchors,
        )

    def test_live_occurrence_stages_candidate_pending_replay(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "CANDIDATE_STAGED_PENDING_REPLAY_VALIDATION",
        )
        self.assertEqual(result["status"], "STAGED_PENDING_VALIDATION")
        self.assertTrue(result["candidate_staged"])
        self.assertTrue(result["verification"]["ok"])

    def test_residual_new_anchor_model_mismatch_and_bug_triggers_are_supported(self):
        for kind in (
            "RESIDUAL",
            "NEW_ANCHOR",
            "MODEL_MISMATCH",
            "MODEL_BUG_CORRECTION",
        ):
            with self.subTest(kind=kind):
                result = self.evaluate(
                    candidate_key=f"candidate:{kind}",
                    trigger=self.trigger(
                        kind=kind,
                        trigger_ref=f"trigger:{kind}",
                    ),
                )
                self.assertTrue(result["candidate_staged"])

    def test_clean_nonoccurrence_is_usable_candidate_history(self):
        result = self.evaluate(
            anchors=[self.anchor(kind="CLEAN_NONOCCURRENCE")]
        )
        self.assertEqual(result["usable_anchor_count"], 1)
        self.assertTrue(result["candidate_staged"])

    def test_historical_only_candidate_is_staged_historical(self):
        result = self.evaluate(
            trigger=self.trigger(runtime_eligible=False),
            anchors=[self.anchor(runtime_eligible=False)],
        )
        self.assertEqual(
            result["result_state"],
            "HISTORICAL_CANDIDATE_STAGED_PENDING_REPLAY",
        )
        self.assertEqual(result["status"], "STAGED_HISTORICAL")
        self.assertEqual(result["historical_anchor_count"], 1)
        self.assertTrue(result["candidate_staged"])

    def test_live_trigger_with_historical_anchor_is_live_basis(self):
        result = self.evaluate(
            trigger=self.trigger(runtime_eligible=True),
            anchors=[self.anchor(runtime_eligible=False)],
        )
        self.assertEqual(
            result["result_state"],
            "CANDIDATE_STAGED_PENDING_REPLAY_VALIDATION",
        )
        self.assertTrue(result["result"]["live_basis_present"])

    def test_historical_trigger_with_live_anchor_is_live_basis(self):
        result = self.evaluate(
            trigger=self.trigger(runtime_eligible=False),
            anchors=[self.anchor(runtime_eligible=True)],
        )
        self.assertEqual(
            result["result_state"],
            "CANDIDATE_STAGED_PENDING_REPLAY_VALIDATION",
        )

    def test_contradiction_stages_review_required(self):
        result = self.evaluate(
            anchors=[self.anchor(kind="CONTRADICTORY")]
        )
        self.assertEqual(
            result["result_state"],
            "CANDIDATE_STAGED_REVIEW_REQUIRED",
        )
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertEqual(result["contradiction_anchor_count"], 1)
        self.assertTrue(result["candidate_staged"])

    def test_excluded_anchor_classes_do_not_become_support(self):
        for index, kind in enumerate(
            (
                "GATE_CENSORED",
                "INVALID_POSITIVE",
                "PENDING_UNREAD",
                "SHORT_UNRESOLVED",
            ),
            start=1,
        ):
            with self.subTest(kind=kind):
                result = self.evaluate(
                    candidate_key=f"candidate:excluded:{index}",
                    anchors=[
                        self.anchor(
                            anchor_id=f"excluded-{index}",
                            kind=kind,
                            source_ref=f"timeline:excluded-{index}",
                        )
                    ],
                )
                self.assertEqual(
                    result["result_state"],
                    "CANDIDATE_NOT_STAGED_NO_USABLE_ANCHOR",
                )
                self.assertFalse(result["candidate_staged"])
                self.assertEqual(result["usable_anchor_count"], 0)
                self.assertEqual(result["excluded_anchor_count"], 1)

    def test_pending_unread_does_not_become_nonoccurrence(self):
        result = self.evaluate(
            anchors=[self.anchor(kind="PENDING_UNREAD")]
        )
        self.assertFalse(result["candidate_staged"])
        self.assertFalse(
            result["metadata"]["pending_unread_becomes_nonoccurrence"]
        )

    def test_short_unresolved_does_not_become_zero_output(self):
        result = self.evaluate(
            anchors=[self.anchor(kind="SHORT_UNRESOLVED")]
        )
        self.assertFalse(result["candidate_staged"])
        self.assertFalse(
            result["metadata"]["short_unresolved_becomes_zero_output"]
        )

    def test_empty_anchor_history_is_explicit_unknown(self):
        result = self.evaluate(anchors=[])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_ANCHOR_HISTORY",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertFalse(result["candidate_staged"])

    def test_missing_trigger_is_explicit_unknown(self):
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            source_lineage_id=self.lineage["lineage_id"],
            candidate_key="candidate:no-trigger",
            trigger=None,
            proposal=self.proposal(),
            anchor_history=[self.anchor()],
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_MISSING_CANDIDATE_TRIGGER",
        )
        self.assertFalse(result["candidate_staged"])

    def test_mixed_history_preserves_usable_excluded_and_contradictory(self):
        result = self.evaluate(
            anchors=[
                self.anchor(),
                self.anchor(
                    anchor_id="clean-nonoccurrence",
                    kind="CLEAN_NONOCCURRENCE",
                    source_ref="timeline:clean-nonoccurrence",
                ),
                self.anchor(
                    anchor_id="pending",
                    kind="PENDING_UNREAD",
                    source_ref="timeline:pending",
                ),
                self.anchor(
                    anchor_id="conflict",
                    kind="CONTRADICTORY",
                    source_ref="timeline:conflict",
                ),
            ]
        )
        self.assertEqual(result["usable_anchor_count"], 2)
        self.assertEqual(result["excluded_anchor_count"], 1)
        self.assertEqual(result["contradiction_anchor_count"], 1)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")

    def test_candidate_stage_requires_later_replay_validation(self):
        result = self.evaluate()
        self.assertTrue(result["result"]["replay_validation_required"])
        self.assertFalse(result["result"]["replay_validation_performed"])
        self.assertFalse(
            result["result"]["negative_control_validation_performed"]
        )

    def test_candidate_stage_is_not_promotion(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["promotion_performed"])
        self.assertFalse(result["profile_promoted"])
        self.assertTrue(
            result["result"][
                "previous_validated_calibration_remains_controlling"
            ]
        )

    def test_material_and_nonmaterial_proposals_can_be_staged_without_motion(self):
        material = self.evaluate(
            candidate_key="candidate:material",
            proposal=self.proposal(material_motion=True),
        )
        nonmaterial = self.evaluate(
            candidate_key="candidate:confidence-only",
            proposal=self.proposal(
                target_key="R2-confidence",
                material_motion=False,
                reason="confidence-only candidate",
            ),
        )
        self.assertTrue(material["candidate_staged"])
        self.assertTrue(nonmaterial["candidate_staged"])
        for result in (material, nonmaterial):
            self.assertFalse(result["result"]["wall_motion_performed"])
            self.assertFalse(result["result"]["center_motion_performed"])
            self.assertFalse(result["result"]["threshold_motion_performed"])

    def test_anti_inference_firewalls_are_explicit(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "candidate_stage_is_permission",
            "candidate_stage_implies_hidden_state",
            "candidate_stage_implies_selection",
            "candidate_stage_implies_enactment",
            "candidate_stage_implies_consent",
        ):
            self.assertFalse(metadata[key])

    def test_source_tiers_are_preserved_and_output_is_tier3(self):
        result = self.evaluate(
            trigger=self.trigger(source_tier="tier2"),
            anchors=[self.anchor(source_tier="tier1")],
        )
        self.assertEqual(result["trigger"]["source_tier"], "tier2")
        self.assertEqual(result["anchor_history"][0]["source_tier"], "tier1")
        self.assertEqual(result["metadata"]["output_source_tier"], "tier3")
        self.assertFalse(
            result["metadata"]["derived_output_can_upgrade_source_tier"]
        )

    def test_trigger_validation_fails_closed(self):
        bad = self.trigger(kind="GUESSED")
        with self.assertRaisesRegex(ValueError, "trigger_kind"):
            self.evaluate(trigger=bad)
        bad = self.trigger(source_tier="tier9")
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(trigger=bad)
        bad = self.trigger()
        bad["runtime_eligible"] = "yes"
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(trigger=bad)

    def test_proposal_validation_fails_closed(self):
        bad = self.proposal()
        bad["reason"] = ""
        with self.assertRaisesRegex(ValueError, "target_key and reason"):
            self.evaluate(proposal=bad)
        bad = self.proposal()
        bad["material_motion_requested"] = "yes"
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(proposal=bad)

    def test_proposal_and_anchor_payload_must_be_json_serializable(self):
        bad = self.proposal(candidate_state=object())
        with self.assertRaisesRegex(ValueError, "JSON serializable"):
            self.evaluate(proposal=bad)
        bad_anchor = self.anchor(payload=object())
        with self.assertRaisesRegex(ValueError, "JSON serializable"):
            self.evaluate(anchors=[bad_anchor])

    def test_anchor_validation_fails_closed(self):
        bad = self.anchor(kind="GUESSED")
        with self.assertRaisesRegex(ValueError, "anchor_kind"):
            self.evaluate(anchors=[bad])
        bad = self.anchor(source_tier="tier9")
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(anchors=[bad])
        bad = self.anchor()
        bad["runtime_eligible"] = "yes"
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(anchors=[bad])

    def test_conflicting_duplicate_anchor_id_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
            self.evaluate(
                anchors=[
                    self.anchor(),
                    self.anchor(kind="CLEAN_NONOCCURRENCE"),
                ]
            )

    def test_equivalent_duplicate_anchor_is_deduped_within_history(self):
        anchor = self.anchor()
        result = self.evaluate(anchors=[anchor, dict(anchor)])
        self.assertEqual(len(result["anchor_history"]), 1)
        self.assertEqual(result["usable_anchor_count"], 1)

    def test_source_lineage_guards_fail_closed(self):
        wrong_kind = self.make_lineage(
            version="LT-RS-CAL-WRONG",
            source_kind="manual_calibration",
            revision="b",
        )
        with self.assertRaisesRegex(ValueError, "not Learning Thor"):
            self.evaluate(lineage_id=wrong_kind["lineage_id"])

        draft = self.make_lineage(
            version="LT-RS-CAL-DRAFT",
            source_status="DRAFT",
            legacy_promoted=False,
            revision="c",
        )
        with self.assertRaisesRegex(ValueError, "status is not promoted"):
            self.evaluate(lineage_id=draft["lineage_id"])

    def test_write_rule_drift_fails_closed(self):
        rules = dict(REQUIRED_WRITE_RULES)
        rules["growth_engine_may_promote_without_replay_validation"] = True
        lineage = self.make_lineage(
            version="LT-RS-CAL-BAD-RULE",
            write_rules=rules,
            revision="d",
        )
        with self.assertRaisesRegex(ValueError, "write rule mismatch"):
            self.evaluate(lineage_id=lineage["lineage_id"])

    def test_wrong_relation_lineage_fails_closed(self):
        other = self.store.create_relation(
            person_a_id="person-c",
            person_b_id="person-d",
            label="Other",
        )
        with self.assertRaisesRegex(ValueError, "does not belong"):
            self.engine.evaluate(
                relation_id=other["relation_id"],
                source_lineage_id=self.lineage["lineage_id"],
                candidate_key="candidate:wrong-relation",
                trigger=self.trigger(),
                proposal=self.proposal(),
                anchor_history=[self.anchor()],
            )

    def test_no_authoritative_mutation_occurs(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "evaluation_mutates_source_evidence",
            "evaluation_mutates_wall_state",
            "evaluation_mutates_center",
            "evaluation_mutates_thresholds",
            "evaluation_mutates_calibration_overlay",
            "evaluation_promotes_calibration_profile",
            "evaluation_performs_historical_replay",
        ):
            self.assertFalse(metadata[key])

    def test_adjacent_calibration_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "cap_137_freeze_policy_implemented_here",
            "cap_138_center_hold_implemented_here",
            "cap_139_confidence_strengthening_implemented_here",
            "cap_196_residual_tracking_implemented_here",
            "cap_198_historical_replay_validation_implemented_here",
            "cap_199_append_only_promotion_implemented_here",
        ):
            self.assertFalse(metadata[key])

    def test_lifecycle_contract_is_frozen_into_manifest(self):
        contract = self.evaluate()["source_manifest"]["source_contract"]
        self.assertEqual(
            contract["lifecycle"],
            [
                "STAGE_CANDIDATE",
                "HISTORICAL_REPLAY_VALIDATE",
                "PROMOTE_NEW_VERSION",
            ],
        )
        self.assertTrue(contract["stage_is_not_validation"])
        self.assertTrue(contract["stage_is_not_promotion"])
        self.assertFalse(
            contract[
                "growth_engine_may_promote_without_replay_validation"
            ]
        )

    def test_candidate_key_and_proposal_delta_are_preserved(self):
        result = self.evaluate(
            candidate_key="candidate:R2:delta",
            proposal=self.proposal(delta={"center": -0.25}),
        )
        self.assertEqual(result["candidate_key"], "candidate:R2:delta")
        self.assertEqual(result["proposal"]["delta"], {"center": -0.25})

    def test_equivalent_request_deduplicates_after_verification(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_proposal_or_anchor_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            proposal=self.proposal(reason="changed candidate rationale")
        )
        third = self.evaluate(
            proposal=self.proposal(reason="changed candidate rationale"),
            anchors=[
                self.anchor(
                    anchor_id="anchor-2",
                    source_ref="timeline:anchor-2",
                )
            ],
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertNotEqual(second["evaluation_id"], third["evaluation_id"])
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )

    def test_tamper_detection_blocks_deduped_readback(self):
        first = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE calibration_candidate_staging_evaluations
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
                FROM calibration_candidate_staging_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["proposal"]["reason"] = "tampered"
            con.execute(
                """
                UPDATE calibration_candidate_staging_evaluations
                SET source_manifest_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(manifest), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("proposal_mismatch", verification["errors"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )

    def test_list_filter_and_required_identity_validation(self):
        wanted = self.evaluate(candidate_key="candidate:wanted")
        self.evaluate(
            candidate_key="candidate:other",
            trigger=self.trigger(trigger_ref="residual:other"),
        )
        items = self.engine.list_evaluations(
            self.relation_id,
            candidate_key="candidate:wanted",
        )
        self.assertEqual(
            [item["evaluation_id"] for item in items],
            [wanted["evaluation_id"]],
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                source_lineage_id=self.lineage["lineage_id"],
                candidate_key="candidate:x",
                trigger=self.trigger(),
                proposal=self.proposal(),
                anchor_history=[self.anchor()],
            )

    def test_authority_partition_is_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(
            metadata["primary_authority_law"],
            PRIMARY_AUTHORITY_LAW,
        )
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertEqual(metadata["owner"], "Calibration/Candidate Manager")


if __name__ == "__main__":
    unittest.main()
