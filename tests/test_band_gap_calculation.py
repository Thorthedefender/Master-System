import tempfile
import unittest
from pathlib import Path

from services.relational.msc_band_gap_calculation import (
    AUTHORITY_LAWS,
    DOMAINS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    BandGapCalculationEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class BandGapCalculationEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Learning Thor",
        )
        self.relation_id = self.relation["relation_id"]
        self.engine = BandGapCalculationEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def evaluate(
        self,
        *,
        domain="R",
        pre_band="R4",
        post_band="R5",
        pre=4,
        post=7,
        adjacent=True,
        source_ref="fixture:band-gap",
        source_tier="tier1",
        source_identity="source:band-gap",
    ):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            domain_key=domain,
            pre_band_key=pre_band,
            post_band_key=post_band,
            pre_transition_ceiling=pre,
            post_transition_floor=post,
            adjacent=adjacent,
            source_ref=source_ref,
            source_tier=source_tier,
            source_identity=source_identity,
        )

    def test_source_formula_reproduces_positive_gap(self):
        before = self.store.state(self.relation_id)
        result = self.evaluate(pre=4, post=7)
        after = self.store.state(self.relation_id)
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["band_gap"], 3)
        self.assertEqual(result["result_state"], "BAND_GAP_RESOLVED")
        self.assertEqual(result["status"], "ANALYTICS_RESOLVED")
        self.assertEqual(
            result["metadata"]["formula"],
            "BandGap_i = PostTransitionFloor_i - PreTransitionCeiling_i",
        )
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_negative_gap_is_preserved_not_clamped(self):
        result = self.evaluate(pre=8, post=6)
        self.assertEqual(result["band_gap"], -2)
        self.assertFalse(
            result["source_manifest"]["arithmetic_manifest"][
                "negative_gap_clamped"
            ]
        )

    def test_zero_gap_is_preserved(self):
        result = self.evaluate(pre=5, post=5)
        self.assertEqual(result["band_gap"], 0)
        self.assertFalse(result["metadata"]["zero_gap_implies_no_relationship_change"])

    def test_fractional_gap_uses_exact_decimal_arithmetic_manifest(self):
        result = self.evaluate(pre="4.25", post="5.75")
        self.assertEqual(result["band_gap"], 1.5)
        arithmetic = result["arithmetic_manifest"]
        self.assertEqual(arithmetic["pre_decimal"], "4.25")
        self.assertEqual(arithmetic["post_decimal"], "5.75")
        self.assertEqual(arithmetic["gap_decimal"], "1.5")

    def test_numeric_string_inputs_are_supported(self):
        result = self.evaluate(pre="10", post="12")
        self.assertEqual(result["band_gap"], 2)

    def test_r_domain_is_supported(self):
        result = self.evaluate(domain="R", pre_band="R5", post_band="R6")
        self.assertEqual(result["domain_key"], "R")

    def test_s_domain_is_supported(self):
        result = self.evaluate(
            domain="S",
            pre_band="S4",
            post_band="S5",
            pre=3,
            post=6,
        )
        self.assertEqual(result["domain_key"], "S")
        self.assertEqual(result["band_gap"], 3)

    def test_non_rs_domain_rejects(self):
        with self.assertRaisesRegex(ValueError, "domain_key must be R or S"):
            self.evaluate(domain="REL")

    def test_adjacent_band_assertion_is_required(self):
        with self.assertRaisesRegex(ValueError, "known adjacent bands are required"):
            self.evaluate(adjacent=False)

    def test_same_band_key_rejects(self):
        with self.assertRaisesRegex(ValueError, "adjacent bands must be distinct"):
            self.evaluate(pre_band="R5", post_band="R5")

    def test_missing_source_identity_rejects(self):
        with self.assertRaisesRegex(
            ValueError,
            "source_ref, source_tier, and source_identity are required",
        ):
            self.evaluate(source_identity="")

    def test_boolean_numeric_input_rejects(self):
        with self.assertRaisesRegex(ValueError, "must be a finite number"):
            self.evaluate(pre=True)

    def test_nonfinite_numeric_input_rejects(self):
        with self.assertRaisesRegex(ValueError, "must be a finite number"):
            self.evaluate(post=float("inf"))

    def test_non_numeric_input_rejects(self):
        with self.assertRaisesRegex(ValueError, "must be a finite number"):
            self.evaluate(pre="not-a-number")

    def test_equivalent_request_deduplicates(self):
        first = self.evaluate(pre=4, post=7)
        second = self.evaluate(pre=4, post=7)
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_source_provenance_change_creates_new_receipt(self):
        first = self.evaluate(source_ref="fixture:one")
        second = self.evaluate(source_ref="fixture:two")
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["band_gap"], second["band_gap"])
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_value_change_creates_new_receipt_preserving_prior(self):
        first = self.evaluate(pre=4, post=7)
        second = self.evaluate(pre=4, post=8)
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["band_gap"], 3)
        self.assertEqual(second["band_gap"], 4)
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        kwargs = {
            "relation_id": self.relation_id,
            "domain_key": "R",
            "pre_band_key": "R4",
            "post_band_key": "R5",
            "pre_transition_ceiling": 4,
            "post_transition_floor": 7,
            "adjacent": True,
            "source_ref": "fixture:tamper",
            "source_tier": "tier1",
            "source_identity": "source:tamper",
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE band_gap_calculations
                SET band_gap_json='99'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("band_gap_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_calculation_does_not_promote_floor_or_calibration(self):
        result = self.evaluate(pre=4, post=7)
        self.assertFalse(result["metadata"]["floors_promoted_here"])
        self.assertFalse(result["metadata"]["thresholds_calibrated_here"])
        self.assertFalse(result["floor_mutated"])
        self.assertFalse(result["calibration_mutated"])

    def test_gap_does_not_create_selection_enactment_or_consent(self):
        result = self.evaluate(pre=4, post=9)
        self.assertFalse(result["selection_mutated"])
        self.assertFalse(result["enactment_mutated"])
        self.assertFalse(result["consent_mutated"])
        self.assertFalse(result["metadata"]["positive_gap_implies_escalation"])

    def test_authority_scope_and_native_error_identity_are_stable(self):
        self.assertEqual(DOMAINS, ("R", "S"))
        self.assertEqual(PRIMARY_AUTHORITY_LAW, "AUTH-036")
        self.assertIn("AUTH-023", AUTHORITY_LAWS)
        self.assertIn("AUTH-040", AUTHORITY_LAWS)
        result = self.evaluate()
        self.assertFalse(
            result["metadata"][
                "transaction_154_local_vs_global_escalation_implemented_here"
            ]
        )
        self.assertFalse(
            result["metadata"][
                "transaction_155_high_state_settlement_implemented_here"
            ]
        )
        self.assertFalse(
            result["metadata"][
                "transaction_165_threshold_calibration_implemented_here"
            ]
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                domain_key="R",
                pre_band_key="R4",
                post_band_key="R5",
                pre_transition_ceiling=4,
                post_transition_floor=7,
                adjacent=True,
                source_ref="fixture",
                source_tier="tier1",
                source_identity="source",
            )


if __name__ == "__main__":
    unittest.main()
