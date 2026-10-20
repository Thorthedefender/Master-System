"""CAP-212 historical Qualified Flow source parity, formula and safety tests."""
import copy
import json
import math
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_hydraulic_qualified_flow import (
    CANONICAL_QUALIFIED_FLOW_PAYLOAD_SHA256,
    FORMULA_DISPLAY_TOLERANCE,
    LEGACY_DAILY_QUALIFIED_FLOW,
    LEGACY_UPPER_BAND_QUALIFIED_FLOW,
    SOURCE_FORMULA,
    SOURCE_REF,
    HydraulicQualifiedFlowEngine,
    _source_formula_discrepancies,
    calculate_qualified_flow,
)
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class HydraulicQualifiedFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(Path(self.tmp.name) / "relational.sqlite3")
        self.relation_id = self.store.create_relation(
            person_a_id="person-thor", person_b_id="person-els", label="Learning Thor"
        )["relation_id"]
        self.engine = HydraulicQualifiedFlowEngine(self.store)

    def tearDown(self):
        self.tmp.cleanup()

    def run_flow(self, **overrides):
        values = {"relation_id": self.relation_id, "request_id": "cap212",
                  "source_ref": SOURCE_REF, "note": "source replay", "actor": "owner"}
        values.update(overrides)
        return self.engine.run(**values)

    def test_capability_identity_and_verified_receipt(self):
        item = self.run_flow()
        self.assertEqual(item["schema"], "MSC-HYDRAULIC-QUALIFIED-FLOW-1.0")
        self.assertEqual(item["metadata"]["source_capability"], "CAP-212")
        self.assertEqual(item["metadata"]["audit_unit"], "LT-AUDIT-MIG-212")
        self.assertTrue(item["verification"]["ok"])

    def test_recovered_daily_values_from_independent_source(self):
        expected = [
            ("2026-08-27", 134, 68),
            ("2026-08-28", 105, 50),
            ("2026-08-29", 87, 38),
            ("2026-08-30", 78, 30),
            ("2026-08-31", 51, 20),
            ("2026-09-01", 50, 18),
            ("2026-09-02", 50, 17),
            ("2026-09-03", 50, 16),
            ("2026-09-04", 50, 16),
            ("2026-09-05", 58, 18),
            ("2026-09-06", 120, 30),
            ("2026-09-07", 148, 47),
            ("2026-09-08", 146, 56),
            ("2026-09-09", 95, 37),
            ("2026-09-10", 127, 44),
            ("2026-09-11", 148, 47),
            ("2026-09-12", 219, 76),
            ("2026-09-13", 279, 103),
            ("2026-09-14", 331, 127),
            ("2026-09-15", 387, 152),
            ("2026-09-16", 418, 167),
            ("2026-09-17", 454, 185),
            ("2026-09-18", 502, 212),
            ("2026-09-19", 532, 230),
            ("2026-09-20", 565, 249),
        ]
        actual = [(r["date"], r["R_qualified_flow"], r["S_qualified_flow"])
                  for r in self.run_flow()["qualified_flow_payload"]["daily_replay"]]
        self.assertEqual(actual, expected)
        self.assertEqual(list(LEGACY_DAILY_QUALIFIED_FLOW), expected)

    def test_recovered_upper_band_upstream_diagnostic_values(self):
        item = self.run_flow()
        self.assertTrue(item["qualified_flow_payload"]["upper_band_flow_is_upstream_diagnostic"])
        actual = [(r["domain"], r["qualified_flow"]) for r in item["qualified_flow_payload"]["upper_band_replay"]]
        self.assertEqual(actual, [("DC", 411), ("REL", 380), ("GI", 471), ("CH", 195)])
        self.assertEqual(list(LEGACY_UPPER_BAND_QUALIFIED_FLOW), actual)

    def test_original_formula_from_recovered_source(self):
        self.assertEqual(SOURCE_FORMULA, "Pressure * sqrt(Diameter * Strength) / 1000")
        self.assertAlmostEqual(calculate_qualified_flow(200, 289, 400), 68)
        self.assertAlmostEqual(calculate_qualified_flow(0, 500, 500), 0)
        self.assertAlmostEqual(calculate_qualified_flow(1000, 1000, 1000), 1000)

    def test_input_finiteness_and_scale(self):
        for bad in (float("nan"), float("inf"), -1, 1001, "3", True):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    calculate_qualified_flow(bad, 500, 500)
        with self.assertRaises(ValueError):
            calculate_qualified_flow(500, float("-inf"), 500)
        with self.assertRaises(ValueError):
            calculate_qualified_flow(500, 500, -2)

    def test_two_source_nearest_integer_discrepancies_are_retained(self):
        expected = [
            {"date": "2026-09-11", "lane": "S", "displayed": 47, "nearest_integer_formula": 46},
            {"date": "2026-09-20", "lane": "R", "displayed": 565, "nearest_integer_formula": 564},
        ]
        self.assertEqual(_source_formula_discrepancies(), expected)
        self.assertEqual(self.run_flow()["qualified_flow_payload"]["nearest_integer_formula_discrepancies"], expected)
        self.assertEqual(FORMULA_DISPLAY_TOLERANCE, 1.0)

    def test_recovered_formula_is_not_live_calibration(self):
        item = self.run_flow()
        self.assertTrue(item["metadata"]["coefficient_formula_recovered"])
        self.assertFalse(item["metadata"]["new_live_coefficient_installed"])
        self.assertTrue(item["historical_replay_only"])
        self.assertFalse(item["live_qualified_flow_recomputed"])
        self.assertTrue(item["qualified_flow_payload"]["read_only"])
        self.assertEqual(item["qualified_flow_payload"]["source_formula"], SOURCE_FORMULA)
        self.assertEqual(item["formula_status"], "EXPLICIT FORMULA RECOVERED / HISTORICAL SANDBOX ONLY")

    def test_uncertainty_is_annotation_not_computed_envelope(self):
        item = self.run_flow()
        self.assertEqual(item["uncertainty_plus_minus"], 80)
        self.assertEqual(item["qualified_flow_payload"]["scale"], {"minimum": 0, "maximum": 1000})
        self.assertFalse(item["metadata"]["cap_213_uncertainty_envelope_claimed_here"])

    def test_no_auto_materialization_or_other_sensor_ownership(self):
        meta = self.run_flow()["metadata"]
        self.assertFalse(meta["automatic_parent_simulation_materialization"])
        for field in ("cap_209_pressure_claimed_here", "cap_210_diameter_claimed_here",
                      "cap_211_strength_claimed_here", "cap_213_uncertainty_envelope_claimed_here"):
            self.assertFalse(meta[field])

    def test_model_cannot_mutate_live_or_formal_authority(self):
        item = self.run_flow()
        p = item["qualified_flow_payload"]
        a = item["authority"]
        self.assertTrue(p["master_wall_authoritative"])
        self.assertFalse(p["master_wall_mutated"])
        self.assertFalse(p["live_wall_mutated"])
        self.assertFalse(p["qualified_flow_can_burst_selection_gate"])
        self.assertFalse(p["model_output_is_source_evidence"])
        for name in ("qualified_flow_mutates_source_state", "qualified_flow_mutates_master_wall",
                     "qualified_flow_mutates_live_wall", "qualified_flow_mutates_gates",
                     "qualified_flow_mutates_consent", "qualified_flow_promotes_profile",
                     "qualified_flow_executes_behavior"):
            self.assertFalse(a[name])

    def test_replay_is_idempotent_and_checked(self):
        first = self.run_flow()
        second = self.run_flow()
        self.assertEqual(first["receipt_id"], second["receipt_id"])
        self.assertTrue(second["deduplicated"])
        self.assertTrue(self.engine.verify_receipt(second["receipt_id"])["ok"])

    def test_conflicting_retry_is_rejected(self):
        self.run_flow()
        with self.assertRaisesRegex(ValueError, "different Hydraulic Qualified Flow replay"):
            self.run_flow(note="changed")

    def test_unknown_source_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "do not fabricate a replacement replay"):
            self.run_flow(source_ref="missing source")

    def test_missing_relation_and_request_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "relation_id is required"):
            self.run_flow(relation_id="")
        with self.assertRaisesRegex(ValueError, "request_id is required"):
            self.run_flow(request_id="")

    def test_source_ref_list_filter(self):
        receipt = self.run_flow()
        rows = self.engine.list_receipts(self.relation_id, source_ref=SOURCE_REF)
        self.assertEqual([row["receipt_id"] for row in rows], [receipt["receipt_id"]])
        self.assertEqual(self.engine.list_receipts(self.relation_id, source_ref="other"), [])

    def test_canonical_payload_hash(self):
        self.assertEqual(self.run_flow()["qualified_flow_payload_sha256"], CANONICAL_QUALIFIED_FLOW_PAYLOAD_SHA256)

    def test_replay_payload_tampering_is_detected(self):
        receipt = self.run_flow()
        payload = copy.deepcopy(receipt["qualified_flow_payload"])
        payload["daily_replay"][0]["R_qualified_flow"] = 999
        with self.store.connect() as con:
            con.execute("UPDATE hydraulic_qualified_flow_receipts SET qualified_flow_payload_json=? WHERE receipt_id=?",
                        (json.dumps(payload, sort_keys=True), receipt["receipt_id"]))
        result = self.engine.verify_receipt(receipt["receipt_id"])
        self.assertFalse(result["ok"])
        self.assertIn("canonical_qualified_flow_payload_mismatch", result["errors"])

    def test_source_formula_tampering_is_detected(self):
        receipt = self.run_flow()
        payload = copy.deepcopy(receipt["qualified_flow_payload"])
        payload["source_formula"] = "P * D * S / 1000"
        with self.store.connect() as con:
            con.execute("UPDATE hydraulic_qualified_flow_receipts SET qualified_flow_payload_json=? WHERE receipt_id=?",
                        (json.dumps(payload, sort_keys=True), receipt["receipt_id"]))
        result = self.engine.verify_receipt(receipt["receipt_id"])
        self.assertFalse(result["ok"])
        self.assertIn("source_formula_mismatch", result["errors"])

    def test_manifest_live_coefficients_overclaim_is_detected(self):
        receipt = self.run_flow()
        manifest = copy.deepcopy(receipt["source_manifest"])
        manifest["execution_contract"]["new_live_coefficient_installed"] = True
        with self.store.connect() as con:
            con.execute("UPDATE hydraulic_qualified_flow_receipts SET source_manifest_json=? WHERE receipt_id=?",
                        (json.dumps(manifest, sort_keys=True), receipt["receipt_id"]))
        result = self.engine.verify_receipt(receipt["receipt_id"])
        self.assertFalse(result["ok"])
        self.assertIn("new_live_coefficient_installed_execution_contract_invalid", result["errors"])
        self.assertIn("source_manifest_sha256_mismatch", result["errors"])


if __name__ == "__main__":
    unittest.main()
