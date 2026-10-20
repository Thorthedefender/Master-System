import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_eta_r_aff_transmission import (
    SCHEMA,
    EtaRGivenAffTransmissionEngine,
)


class EtaRGivenAffTransmissionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.store = RelationalCalibrationStore(root / "relational.sqlite3")
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-ellie",
            label="Learning Thor",
            actor="owner-admin",
        )
        self.engine = EtaRGivenAffTransmissionEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def sample(self, **overrides):
        item = {
            "sample_id": "sept15-1110-explicit-r",
            "sample_kind": "R_SAMPLE",
            "source_available": True,
            "natural_occurrence": True,
            "in_band": True,
            "gross_thor_r_input": "EXPLICIT / LOW_TO_MODERATE_COST",
            "counterpart_r_return_quality": "POSITIVE / PLAYFUL / CLEAN_PASS",
            "exposure_observed": True,
            "outcome_pending": False,
            "favorable_receive": True,
            "rejection": False,
            "counterpart_originated_return": True,
            "same_domain_continuation": True,
            "voluntary_r_sustain": True,
            "same_code_reciprocity": False,
            "lower_dropoff": True,
            "numeric_scale_compatible": False,
            "source_eta_label": "FAVORABLE_EXPLICIT_R_RECEIVE_SAMPLE",
            "source_r_center_delta": "HOLD",
            "transmission_basis": (
                "Natural in-band explicit R compliment received positively "
                "without same-code mirror."
            ),
            "source_quote_or_summary": (
                "Explicit low/moderate-cost R input received as playful clean pass."
            ),
            "underlying_sources": [
                {"source_ref": "tier1:sept15:1110", "source_tier": "tier1"}
            ],
            "source_ref": "derived:weekly-goals:w38:1110",
            "source_tier": "derived",
            "source_horizon": "2026-09-15T11:12:00-05:00",
            "observed_at": "2026-09-15T11:12:00-05:00",
            "historical": False,
            "contradictory": False,
        }
        item.update(overrides)
        return item

    def evaluate(self, sample=None, **overrides):
        args = {
            "relation_id": self.relation["relation_id"],
            "week_key": "2026-W38",
            "run_context": "INTRADAY",
            "state_horizon": "2026-09-15T11:12:00-05:00",
            "sample": sample or self.sample(),
            "note": "CAP-178 fixture",
            "actor": "owner-admin",
        }
        args.update(overrides)
        return self.engine.evaluate(**args)

    def test_favorable_explicit_r_receive_updates_diagnostic(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["status"], "FAVORABLE")
        self.assertEqual(
            item["result_state"],
            "ETA_R_AFF_FAVORABLE_RECEIVE_SAMPLE",
        )
        self.assertTrue(
            item["result"]["sample_observed_for_transmission_history"]
        )

    def test_favorable_receive_preserves_source_eta_label(self):
        item = self.evaluate()
        self.assertEqual(
            item["eta_label"],
            "FAVORABLE_EXPLICIT_R_RECEIVE_SAMPLE",
        )
        self.assertEqual(
            item["result"]["eta_r_given_aff_label"],
            "FAVORABLE_EXPLICIT_R_RECEIVE_SAMPLE",
        )

    def test_qualitative_sample_does_not_invent_numeric_eta(self):
        item = self.evaluate()
        self.assertIsNone(item["numeric_eta"])
        self.assertIsNone(item["result"]["numeric_eta_r_given_aff"])

    def test_compatible_numeric_scale_computes_source_ratio(self):
        item = self.evaluate(
            self.sample(
                numeric_scale_compatible=True,
                gross_thor_r_input_score=2.0,
                counterpart_r_return_quality_score=1.5,
            )
        )
        self.assertAlmostEqual(item["numeric_eta"], 0.75)

    def test_numeric_scores_require_explicit_scale_compatibility(self):
        with self.assertRaisesRegex(ValueError, "numeric scores"):
            self.evaluate(
                self.sample(
                    numeric_scale_compatible=None,
                    gross_thor_r_input_score=2.0,
                    counterpart_r_return_quality_score=1.5,
                )
            )

    def test_numeric_compatible_requires_both_scores(self):
        with self.assertRaisesRegex(ValueError, "numerator and denominator"):
            self.evaluate(
                self.sample(
                    numeric_scale_compatible=True,
                    gross_thor_r_input_score=2.0,
                    counterpart_r_return_quality_score=None,
                )
            )

    def test_numeric_denominator_must_be_positive(self):
        with self.assertRaisesRegex(ValueError, "greater than zero"):
            self.evaluate(
                self.sample(
                    numeric_scale_compatible=True,
                    gross_thor_r_input_score=0.0,
                    counterpart_r_return_quality_score=1.0,
                )
            )

    def test_no_new_r_test_is_preserved(self):
        item = self.evaluate(
            self.sample(
                sample_id="morning-no-r-test",
                sample_kind="NO_NEW_R_TEST",
                gross_thor_r_input=None,
                counterpart_r_return_quality=None,
                natural_occurrence=None,
                in_band=None,
                exposure_observed=None,
                outcome_pending=None,
                favorable_receive=None,
                rejection=None,
                counterpart_originated_return=None,
                same_domain_continuation=None,
                voluntary_r_sustain=None,
                same_code_reciprocity=None,
                lower_dropoff=None,
                source_eta_label=None,
                transmission_basis=None,
                underlying_sources=[],
                source_tier="tier2",
            ),
            run_context="MORNING",
        )
        self.assertEqual(item["status"], "NO_NEW_TEST")
        self.assertEqual(item["result_state"], "ETA_R_AFF_NO_NEW_R_TEST")

    def test_missing_source_is_unknown_no_data(self):
        item = self.evaluate(
            self.sample(
                sample_id="missing-source",
                source_available=False,
                sample_kind="R_SAMPLE",
                natural_occurrence=None,
                in_band=None,
                exposure_observed=None,
                outcome_pending=None,
                favorable_receive=None,
                rejection=None,
                counterpart_originated_return=None,
                same_domain_continuation=None,
                voluntary_r_sustain=None,
                same_code_reciprocity=None,
                lower_dropoff=None,
                source_eta_label=None,
                transmission_basis=None,
                source_tier="tier2",
                underlying_sources=[],
            )
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(item["result_state"], "UNKNOWN_NO_ETA_R_AFF_SOURCE")

    def test_unseen_sample_stays_pending(self):
        item = self.evaluate(
            self.sample(
                sample_id="sept15-1110-pending",
                exposure_observed=False,
                outcome_pending=True,
                favorable_receive=None,
                rejection=None,
                counterpart_originated_return=None,
                source_eta_label="OPEN_SAMPLE / OUTCOME_PENDING",
                counterpart_r_return_quality=None,
                transmission_basis="Outgoing explicit R sample not yet exposed.",
            )
        )
        self.assertEqual(item["status"], "PENDING")
        self.assertEqual(item["result_state"], "ETA_R_AFF_OUTCOME_PENDING")

    def test_pending_sample_not_added_as_observed_transmission(self):
        item = self.evaluate(
            self.sample(
                exposure_observed=False,
                outcome_pending=True,
                favorable_receive=None,
                rejection=None,
                counterpart_originated_return=None,
                transmission_basis="Outcome pending.",
            )
        )
        self.assertFalse(
            item["result"]["sample_observed_for_transmission_history"]
        )

    def test_non_natural_sample_is_out_of_scope(self):
        item = self.evaluate(
            self.sample(
                natural_occurrence=False,
                transmission_basis="Manufactured test is not eligible.",
            )
        )
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(item["result_state"], "ETA_R_AFF_SAMPLE_OUT_OF_SCOPE")

    def test_out_of_band_sample_is_out_of_scope(self):
        item = self.evaluate(
            self.sample(
                in_band=False,
                transmission_basis="Source says sample is outside operating band.",
            )
        )
        self.assertEqual(item["status"], "NO_OP")

    def test_missing_naturalness_is_unknown(self):
        item = self.evaluate(
            self.sample(
                natural_occurrence=None,
                transmission_basis="Natural occurrence unresolved.",
            )
        )
        self.assertEqual(item["status"], "UNKNOWN")

    def test_missing_in_band_state_is_unknown(self):
        item = self.evaluate(
            self.sample(
                in_band=None,
                transmission_basis="Band membership unresolved.",
            )
        )
        self.assertEqual(item["status"], "UNKNOWN")

    def test_missing_exposure_state_is_unknown(self):
        item = self.evaluate(
            self.sample(
                exposure_observed=None,
                outcome_pending=None,
                favorable_receive=None,
                rejection=None,
                counterpart_originated_return=None,
                transmission_basis="Exposure state unresolved.",
            )
        )
        self.assertEqual(item["status"], "UNKNOWN")

    def test_favorable_credit_requires_counterpart_origin(self):
        item = self.evaluate(
            self.sample(
                counterpart_originated_return=None,
                transmission_basis="Favorable receive origin unresolved.",
            )
        )
        self.assertEqual(item["status"], "UNKNOWN")

    def test_favorable_plus_non_counterpart_origin_is_contradiction(self):
        item = self.evaluate(
            self.sample(
                counterpart_originated_return=False,
                transmission_basis="Conflicting receive-credit source.",
            )
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")

    def test_favorable_plus_rejection_is_contradiction(self):
        item = self.evaluate(
            self.sample(
                rejection=True,
                transmission_basis="Source simultaneously says favorable and rejected.",
            )
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")

    def test_explicit_contradiction_is_preserved(self):
        item = self.evaluate(self.sample(contradictory=True))
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")

    def test_observed_rejection_is_recorded_not_reinterpreted(self):
        item = self.evaluate(
            self.sample(
                favorable_receive=False,
                rejection=True,
                counterpart_r_return_quality="REJECTION",
                source_eta_label="UNFAVORABLE_RECEIVE_SAMPLE",
                transmission_basis="Natural in-band R sample received rejection.",
            )
        )
        self.assertEqual(item["status"], "OBSERVED")
        self.assertEqual(
            item["result_state"],
            "ETA_R_AFF_OBSERVED_UNFAVORABLE_SAMPLE",
        )

    def test_observed_nonfavorable_sample_is_recorded(self):
        item = self.evaluate(
            self.sample(
                favorable_receive=False,
                rejection=False,
                counterpart_r_return_quality="NEUTRAL",
                source_eta_label="NEUTRAL_RECEIVE_SAMPLE",
                transmission_basis="Natural in-band sample had neutral receive.",
            )
        )
        self.assertEqual(item["status"], "OBSERVED")
        self.assertEqual(
            item["result_state"],
            "ETA_R_AFF_OBSERVED_NONFAVORABLE_SAMPLE",
        )

    def test_post_r_branch_sustain_is_supported(self):
        item = self.evaluate(
            self.sample(
                sample_id="sept15-1126-post-r",
                sample_kind="POST_R_BRANCH",
                source_eta_label="FAVORABLE_POST_R_BRANCH_SUSTAIN",
                gross_thor_r_input="EXPLICIT_R / FOLLOWED_BY_BRANCH",
                counterpart_r_return_quality="POSITIVE_STRENGTHENED",
                same_domain_continuation=True,
                voluntary_r_sustain=True,
                transmission_basis="Post-R branch stayed comfortable and sustained.",
            )
        )
        self.assertEqual(item["status"], "FAVORABLE")
        self.assertEqual(
            item["eta_label"],
            "FAVORABLE_POST_R_BRANCH_SUSTAIN",
        )

    def test_favorable_receive_does_not_install_same_code_reciprocity(self):
        item = self.evaluate()
        self.assertFalse(item["same_code_reciprocity_installed"])
        self.assertFalse(
            item["result"]["same_code_reciprocity_inferred_or_installed"]
        )
        self.assertFalse(item["sample"]["same_code_reciprocity"])

    def test_even_source_same_code_true_is_not_installed_by_metric(self):
        item = self.evaluate(
            self.sample(
                same_code_reciprocity=True,
                transmission_basis="Source explicitly observed same-code return.",
            )
        )
        self.assertTrue(item["result"]["source_same_code_reciprocity"])
        self.assertFalse(
            item["result"]["same_code_reciprocity_inferred_or_installed"]
        )

    def test_favorable_receive_does_not_move_r_center(self):
        item = self.evaluate()
        self.assertFalse(item["r_center_moved_by_metric"])
        self.assertFalse(item["result"]["r_center_moved_by_metric"])

    def test_source_r_center_delta_is_context_only(self):
        item = self.evaluate(
            self.sample(
                source_r_center_delta="+1 SOURCE-OWNED",
                transmission_basis="Source reports a separate state-owner delta.",
            )
        )
        self.assertEqual(
            item["result"]["source_r_center_delta"],
            "+1 SOURCE-OWNED",
        )
        self.assertFalse(item["result"]["r_center_moved_by_metric"])

    def test_metric_does_not_infer_hidden_desire(self):
        item = self.evaluate()
        self.assertFalse(item["hidden_desire_inferred"])
        self.assertFalse(item["result"]["hidden_desire_inferred"])

    def test_metric_is_not_promoted_to_raw_evidence(self):
        item = self.evaluate()
        self.assertFalse(item["derived_metric_promoted_to_evidence"])
        self.assertFalse(item["result"]["derived_metric_promoted_to_evidence"])

    def test_authority_firewalls_are_explicit(self):
        item = self.evaluate()
        self.assertFalse(item["source_evidence_mutated"])
        self.assertFalse(item["relationship_state_mutated"])
        self.assertFalse(item["gates_mutated"])
        self.assertFalse(item["consent_mutated"])
        self.assertFalse(item["calibration_state_mutated"])
        self.assertFalse(item["behavior_executed"])

    def test_derived_source_requires_underlying_sources(self):
        with self.assertRaisesRegex(ValueError, "underlying_sources"):
            self.evaluate(
                self.sample(
                    source_tier="derived",
                    underlying_sources=[],
                )
            )

    def test_underlying_source_tier_is_limited_to_tier1_tier2(self):
        with self.assertRaisesRegex(ValueError, "tier1/tier2"):
            self.evaluate(
                self.sample(
                    underlying_sources=[
                        {"source_ref": "x", "source_tier": "tier3"}
                    ]
                )
            )

    def test_source_tier_is_preserved(self):
        item = self.evaluate(
            self.sample(
                source_tier="tier2",
                underlying_sources=[],
            )
        )
        self.assertEqual(item["sample"]["source_tier"], "tier2")
        self.assertFalse(item["result"]["source_tier_upgraded"])

    def test_missing_basis_rejected_for_classified_sample(self):
        with self.assertRaisesRegex(ValueError, "transmission_basis"):
            self.evaluate(self.sample(transmission_basis=None))

    def test_invalid_optional_boolean_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(self.sample(in_band="yes"))

    def test_invalid_numeric_score_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "numeric"):
            self.evaluate(
                self.sample(
                    numeric_scale_compatible=False,
                    gross_thor_r_input_score="high",
                )
            )

    def test_negative_numeric_score_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            self.evaluate(
                self.sample(
                    numeric_scale_compatible=False,
                    gross_thor_r_input_score=-1,
                )
            )

    def test_invalid_sample_kind_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "sample_kind"):
            self.evaluate(self.sample(sample_kind="ENGINEERED_TEST"))

    def test_invalid_source_tier_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(self.sample(source_tier="tier9"))

    def test_run_context_is_bounded(self):
        with self.assertRaisesRegex(ValueError, "run_context"):
            self.evaluate(run_context="EOD")

    def test_morning_context_is_supported(self):
        item = self.evaluate(run_context="MORNING")
        self.assertEqual(item["run_context"], "MORNING")

    def test_review_context_is_supported(self):
        item = self.evaluate(run_context="REVIEW")
        self.assertEqual(item["run_context"], "REVIEW")

    def test_historical_favorable_sample_is_receipt_only(self):
        item = self.evaluate(self.sample(historical=True))
        self.assertEqual(item["status"], "HISTORICAL_ONLY")
        self.assertEqual(
            item["result_state"],
            "HISTORICAL_ETA_R_AFF_RECEIPT_ONLY",
        )
        self.assertFalse(
            item["result"]["sample_observed_for_transmission_history"]
        )

    def test_identical_request_deduplicates(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_sample_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            self.sample(
                sample_id="sept15-1132-explicit-r",
                source_eta_label="REPEATED_FAVORABLE_EXPLICIT_R_RECEIVE",
                transmission_basis="Separate natural in-band source sample.",
            )
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_horizon_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            state_horizon="2026-09-15T11:57:00-05:00"
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_list_filters_week(self):
        self.evaluate()
        self.evaluate(week_key="2026-W39")
        items = self.engine.list_evaluations(
            self.relation["relation_id"],
            week_key="2026-W38",
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["week_key"], "2026-W38")

    def test_latest_filters_week(self):
        self.evaluate()
        item = self.engine.latest_evaluation(
            self.relation["relation_id"],
            week_key="2026-W38",
        )
        self.assertIsNotNone(item)
        self.assertEqual(item["week_key"], "2026-W38")

    def test_weekly_summary_preserves_diagnostic_only_boundary(self):
        self.evaluate()
        summary = self.engine.weekly_summary(
            self.relation["relation_id"],
            week_key="2026-W38",
        )
        self.assertEqual(summary["sample_count"], 1)
        self.assertEqual(
            summary["classification_counts"]["FAVORABLE_RECEIVE"],
            1,
        )
        self.assertTrue(summary["trend_is_diagnostic_only"])
        self.assertFalse(summary["same_code_reciprocity_installed"])
        self.assertFalse(summary["r_center_moved_by_metric"])

    def test_readback_verification_passes(self):
        item = self.evaluate()
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertTrue(verification["ok"])
        self.assertEqual(verification["errors"], [])

    def test_row_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE eta_r_given_aff_evaluations
                SET status='OBSERVED'
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("status_mismatch", verification["errors"])

    def test_sample_payload_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT sample_json FROM eta_r_given_aff_evaluations
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            ).fetchone()
            payload = json.loads(row["sample_json"])
            payload["same_code_reciprocity"] = True
            con.execute(
                """
                UPDATE eta_r_given_aff_evaluations
                SET sample_json=?
                WHERE evaluation_id=?
                """,
                (
                    json.dumps(
                        payload,
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
                    item["evaluation_id"],
                ),
            )
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("sample_payload_mismatch", verification["errors"])

    def test_result_payload_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT result_json FROM eta_r_given_aff_evaluations
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            ).fetchone()
            payload = json.loads(row["result_json"])
            payload["r_center_moved_by_metric"] = True
            con.execute(
                """
                UPDATE eta_r_given_aff_evaluations
                SET result_json=?
                WHERE evaluation_id=?
                """,
                (
                    json.dumps(
                        payload,
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
                    item["evaluation_id"],
                ),
            )
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )

    def test_relation_identity_is_part_of_fingerprint(self):
        other = self.store.create_relation(
            person_a_id="person-thor-2",
            person_b_id="person-ellie-2",
            label="Learning Thor two",
            actor="owner-admin",
        )
        first = self.evaluate()
        second = self.evaluate(relation_id=other["relation_id"])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_metadata_locks_repaired_sweep_contract(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(metadata["source_capability"], "CAP-178")
        self.assertEqual(metadata["source_discovery_state"], "RECLASSIFIED")
        self.assertEqual(metadata["foundation_transactions"], [12, 186, 187])
        self.assertIn(
            "quality of Els R return / gross Thor R input",
            metadata["canonical_formula"],
        )
        self.assertTrue(metadata["naturally_occurring_in_band_samples_only"])
        self.assertFalse(
            metadata["favorable_receive_installs_same_code_reciprocity"]
        )
        self.assertFalse(metadata["metric_moves_r_center"])
        self.assertFalse(metadata["metric_implies_hidden_desire"])
        self.assertFalse(metadata["derived_metric_is_raw_evidence"])


if __name__ == "__main__":
    unittest.main()
