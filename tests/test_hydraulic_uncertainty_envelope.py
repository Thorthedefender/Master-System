"""CAP-213 source-anchored working uncertainty, scenario and authority fixtures."""
import copy
import json
import math
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_hydraulic_uncertainty_envelope import (
    CANONICAL_UNCERTAINTY_ENVELOPE_PAYLOAD_SHA256, SOURCE_REF,
    HydraulicUncertaintyEnvelopeEngine, axial_band,
)
from services.relational.msc_hydraulic_qualified_flow import calculate_qualified_flow
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class HydraulicUncertaintyEnvelopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(Path(self.tmp.name) / "relational.sqlite3")
        self.relation_id = self.store.create_relation(
            person_a_id="person-thor", person_b_id="person-els", label="Learning Thor"
        )["relation_id"]
        self.engine = HydraulicUncertaintyEnvelopeEngine(self.store)

    def tearDown(self):
        self.tmp.cleanup()

    def execute(self, **options):
        arguments = dict(relation_id=self.relation_id, request_id="cap213-test", source_ref=SOURCE_REF,
                         note="source working sensor uncertainty", actor="owner")
        arguments.update(options)
        return self.engine.run(**arguments)

    def test_identity_and_receipt_verification(self):
        item = self.execute()
        self.assertEqual(item["schema"], "MSC-HYDRAULIC-UNCERTAINTY-ENVELOPE-1.0")
        self.assertEqual(item["metadata"]["source_capability"], "CAP-213")
        self.assertEqual(item["metadata"]["audit_unit"], "LT-AUDIT-MIG-213")
        self.assertTrue(item["verification"]["ok"])

    def test_original_approximate_axis_uncertainty_is_80(self):
        item = self.execute()
        self.assertEqual(item["uncertainty_plus_minus"], 80)
        self.assertEqual(item["uncertainty_envelope_payload"]["scale"], {"minimum": 0, "maximum": 1000})
        self.assertEqual(item["uncertainty_envelope_payload"]["working_calibration"]["type"], "TAPED_SENSOR")
        self.assertEqual(item["uncertainty_envelope_payload"]["working_calibration"]["approximate_plus_minus"], 80)

    def test_clipping_does_not_exceed_axis_and_is_explicit(self):
        self.assertEqual(axial_band(0), dict(nominal=0, lower=0, upper=80, clipped_lower=True, clipped_upper=False))
        self.assertEqual(axial_band(1000), dict(nominal=1000, lower=920, upper=1000, clipped_lower=False, clipped_upper=True))
        self.assertEqual(axial_band(500)["lower"], 420)
        self.assertEqual(axial_band(500)["upper"], 580)

    def test_invalid_source_readings_fail_closed(self):
        for value in (-1, 1001, True, 1.5, float("nan"), None):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    axial_band(value)

    def test_25_days_two_lanes_four_sensors_and_exact_nominals(self):
        rows = self.execute()["uncertainty_envelope_payload"]["sensor_bands_by_date"]
        self.assertEqual(len(rows), 25)
        self.assertEqual(rows[0]["date"], "2026-08-27")
        self.assertEqual(rows[-1]["date"], "2026-09-20")
        self.assertEqual({x for x in rows[0] if x != "date"}, {"R", "S"})
        self.assertEqual({k: v["nominal"] for k,v in rows[0]["R"]["sensors"].items()},
                         {"pressure": 361, "diameter": 328, "strength": 423, "qualified_flow": 134})
        self.assertEqual({k: v["nominal"] for k,v in rows[-1]["S"]["sensors"].items()},
                         {"pressure": 394, "diameter": 572, "strength": 701, "qualified_flow": 249})

    def test_25_rows_are_annotations_not_25_observed_error_estimates(self):
        payload = self.execute()["uncertainty_envelope_payload"]
        self.assertTrue(payload["per_date_half_width_is_annotation_not_observation"])
        self.assertEqual([r["R_uncertainty_envelope"] for r in payload["daily_replay"]], [80]*25)
        self.assertEqual([r["S_uncertainty_envelope"] for r in payload["daily_replay"]], [80]*25)

    def test_upper_four_domains_preserve_source_nominals_and_diagnostic_only(self):
        payload = self.execute()["uncertainty_envelope_payload"]
        self.assertTrue(payload["upper_band_diagnostic_only"])
        upper = payload["upper_band_sensor_bands"]
        self.assertEqual([row["domain"] for row in upper], ["DC","REL","GI","CH"])
        self.assertEqual([row["source_nominal_qualified_flow"] for row in upper], [411,380,471,195])
        self.assertEqual(upper[0]["sensors"]["strength"]["nominal"], 524)
        self.assertEqual(upper[2]["sensors"]["pressure"]["nominal"], 837)

    def test_lower_source_axis_is_clipped_when_below_80(self):
        rows = self.execute()["uncertainty_envelope_payload"]["sensor_bands_by_date"]
        s_september_2 = next(row["S"] for row in rows if row["date"]=="2026-09-02")
        self.assertEqual(s_september_2["sensors"]["pressure"]["nominal"], 48)
        self.assertEqual(s_september_2["sensors"]["pressure"]["lower"], 0)
        self.assertTrue(s_september_2["sensors"]["pressure"]["clipped_lower"])

    def test_formula_corners_are_hypothetical_not_confidence_intervals(self):
        payload = self.execute()["uncertainty_envelope_payload"]
        self.assertTrue(payload["formula_corners_are_derived_nonstatistical_scenarios"])
        first = payload["sensor_bands_by_date"][0]["R"]
        bounds = first["derived_flow_corner_scenario"]
        self.assertAlmostEqual(bounds["lower"], calculate_qualified_flow(281, 248, 343))
        self.assertAlmostEqual(bounds["upper"], calculate_qualified_flow(441, 408, 503))
        self.assertLess(bounds["lower"], first["source_nominal_qualified_flow"])
        self.assertGreater(bounds["upper"], first["source_nominal_qualified_flow"])

    def test_direct_flow_axial_band_is_distinct_from_formula_scenario(self):
        first = self.execute()["uncertainty_envelope_payload"]["sensor_bands_by_date"][0]["R"]
        direct = first["sensors"]["qualified_flow"]
        corner = first["derived_flow_corner_scenario"]
        self.assertEqual((direct["lower"],direct["upper"]), (54,214))
        self.assertNotEqual(direct["lower"],corner["lower"])
        self.assertNotEqual(direct["upper"],corner["upper"])

    def test_no_probability_coverage_or_fitted_distribution_is_claimed(self):
        item = self.execute()
        payload = item["uncertainty_envelope_payload"]
        self.assertIsNone(payload["confidence_coverage_probability"])
        self.assertFalse(payload["confidence_interval_claimed"])
        self.assertEqual(payload["coefficient_status"], "STATISTICAL_DISTRIBUTION_NOT_RECOVERED")
        self.assertFalse(item["metadata"]["distribution_or_coverage_recovered"])
        self.assertFalse(item["metadata"]["new_live_coefficient_installed"])

    def test_not_source_evidence_and_no_state_or_consent_mutation(self):
        item = self.execute()
        self.assertTrue(item["historical_replay_only"])
        self.assertFalse(item["live_uncertainty_envelope_recomputed"])
        p = item["uncertainty_envelope_payload"]
        self.assertFalse(p["master_wall_mutated"])
        self.assertFalse(p["live_wall_mutated"])
        self.assertFalse(p["model_output_is_source_evidence"])
        a = item["authority"]
        for flag in ("uncertainty_envelope_mutates_master_wall", "uncertainty_envelope_mutates_live_wall",
                     "uncertainty_envelope_mutates_gates","uncertainty_envelope_mutates_consent",
                     "uncertainty_envelope_promotes_profile","uncertainty_envelope_executes_behavior"):
            self.assertFalse(a[flag])

    def test_sibling_sensor_ownership_is_out_of_scope(self):
        meta = self.execute()["metadata"]
        for cap in ("cap_209_pressure_claimed_here","cap_210_diameter_claimed_here",
                    "cap_211_strength_claimed_here","cap_212_qualified_flow_claimed_here"):
            self.assertFalse(meta[cap])
        self.assertFalse(meta["automatic_parent_simulation_materialization"])

    def test_receipt_is_idempotent_when_payload_is_identical(self):
        first=self.execute()
        second=self.execute()
        self.assertEqual(first["receipt_id"],second["receipt_id"])
        self.assertTrue(second["deduplicated"])
        self.assertTrue(second["verification"]["ok"])

    def test_changed_request_note_rejected_for_same_request_id(self):
        self.execute()
        with self.assertRaisesRegex(ValueError,"different Hydraulic Uncertainty Envelope replay"):
            self.execute(note="changed")

    def test_unknown_source_or_missing_identity_fails_closed(self):
        with self.assertRaisesRegex(ValueError,"do not fabricate a replacement replay"):
            self.execute(source_ref="unrecovered new source")
        with self.assertRaisesRegex(ValueError,"relation_id is required"):
            self.execute(relation_id="")
        with self.assertRaisesRegex(ValueError,"request_id is required"):
            self.execute(request_id="")

    def test_receipt_list_source_filter_and_hash(self):
        item=self.execute()
        self.assertEqual(item["uncertainty_envelope_payload_sha256"],CANONICAL_UNCERTAINTY_ENVELOPE_PAYLOAD_SHA256)
        receipts=self.engine.list_receipts(self.relation_id,source_ref=SOURCE_REF)
        self.assertEqual([r["receipt_id"] for r in receipts],[item["receipt_id"]])
        self.assertEqual(self.engine.list_receipts(self.relation_id,source_ref="other"),[])

    def test_stored_scenario_tampering_is_detected(self):
        item=self.execute()
        payload=copy.deepcopy(item["uncertainty_envelope_payload"])
        payload["sensor_bands_by_date"][0]["R"]["derived_flow_corner_scenario"]["upper"]=1000
        with self.store.connect() as con:
            con.execute("UPDATE hydraulic_uncertainty_envelope_receipts SET uncertainty_envelope_payload_json=? WHERE receipt_id=?",
                        (json.dumps(payload,sort_keys=True),item["receipt_id"]))
        check=self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(check["ok"])
        self.assertIn("sensor_bands_by_date_mismatch",check["errors"])
        self.assertIn("canonical_uncertainty_envelope_payload_mismatch",check["errors"])

    def test_fabricated_95_percent_confidence_claim_is_rejected(self):
        item=self.execute()
        payload=copy.deepcopy(item["uncertainty_envelope_payload"])
        payload["confidence_coverage_probability"]=0.95
        payload["confidence_interval_claimed"]=True
        with self.store.connect() as con:
            con.execute("UPDATE hydraulic_uncertainty_envelope_receipts SET uncertainty_envelope_payload_json=? WHERE receipt_id=?",
                        (json.dumps(payload,sort_keys=True),item["receipt_id"]))
        check=self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(check["ok"])
        self.assertIn("unsupported_confidence_overclaim",check["errors"])

    def test_manifest_statistical_confidence_overclaim_fails_verification(self):
        item=self.execute()
        manifest=copy.deepcopy(item["source_manifest"])
        manifest["execution_contract"]["confidence_distribution_recovered"]=True
        with self.store.connect() as con:
            con.execute("UPDATE hydraulic_uncertainty_envelope_receipts SET source_manifest_json=? WHERE receipt_id=?",
                        (json.dumps(manifest,sort_keys=True),item["receipt_id"]))
        check=self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(check["ok"])
        self.assertIn("confidence_distribution_recovered_execution_contract_invalid",check["errors"])
        self.assertIn("source_manifest_sha256_mismatch",check["errors"])


if __name__=="__main__":
    unittest.main()
