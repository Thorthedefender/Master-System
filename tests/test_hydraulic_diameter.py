import copy
import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_hydraulic_diameter import (
    CANONICAL_DIAMETER_PAYLOAD_SHA256,
    ERROR,
    LEGACY_DAILY_DIAMETER,
    LEGACY_UPPER_BAND_DIAMETER,
    OUTPUT_SOURCE_TIER,
    SCALE_MAX,
    SCALE_MIN,
    SCHEMA,
    SENSOR_DEFINITION,
    SOURCE_BUILD,
    SOURCE_PROJECT,
    SOURCE_REF,
    SOURCE_STATUS,
    UNCERTAINTY_PLUS_MINUS,
    HydraulicDiameterEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class HydraulicDiameterEngineTests(unittest.TestCase):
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
        self.engine = HydraulicDiameterEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def execute(self, **overrides):
        values = {
            "relation_id": self.relation_id,
            "request_id": "hyd-diameter-1",
            "source_ref": SOURCE_REF,
            "note": "Recovered Hydraulic 1000 diameter replay.",
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.run(**values)

    def test_receipt_identifies_cap210(self):
        item = self.execute()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["output_source_tier"], OUTPUT_SOURCE_TIER)
        self.assertEqual(item["metadata"]["source_capability"], "CAP-210")
        self.assertEqual(item["metadata"]["audit_unit"], "LT-AUDIT-MIG-209")
        self.assertEqual(
            item["metadata"]["owner"],
            "Simulator/Hydraulic Sandbox",
        )
        self.assertTrue(item["verification"]["ok"])

    def test_source_identity_is_exact(self):
        item = self.execute()
        self.assertEqual(item["source_project"], SOURCE_PROJECT)
        self.assertEqual(item["source_ref"], SOURCE_REF)
        self.assertEqual(item["source_build"], SOURCE_BUILD)
        self.assertEqual(item["source_status"], SOURCE_STATUS)

    def test_sensor_definition_is_preserved(self):
        item = self.execute()
        self.assertEqual(
            item["diameter_payload"]["sensor_definition"],
            SENSOR_DEFINITION,
        )
        self.assertTrue(
            item["diameter_payload"][
                "diameter_can_widen_while_center_holds"
            ]
        )

    def test_scale_is_zero_to_one_thousand(self):
        item = self.execute()
        self.assertEqual(
            item["diameter_payload"]["scale"],
            {"minimum": SCALE_MIN, "maximum": SCALE_MAX},
        )

    def test_working_uncertainty_is_plus_minus_eighty(self):
        item = self.execute()
        calibration = item["diameter_payload"]["working_calibration"]
        self.assertEqual(
            calibration["approximate_plus_minus"],
            UNCERTAINTY_PLUS_MINUS,
        )
        self.assertEqual(item["uncertainty_plus_minus"], 80)

    def test_daily_replay_contains_exactly_twenty_five_rows(self):
        item = self.execute()
        self.assertEqual(
            len(item["diameter_payload"]["daily_replay"]),
            25,
        )

    def test_daily_replay_dates_match_source_horizon(self):
        item = self.execute()
        rows = item["diameter_payload"]["daily_replay"]
        self.assertEqual(rows[0]["date"], "2026-08-27")
        self.assertEqual(rows[-1]["date"], "2026-09-20")
        self.assertEqual(item["replay_start_date"], "2026-08-27")
        self.assertEqual(item["replay_end_date"], "2026-09-20")

    def test_daily_diameter_series_matches_recovered_source_exactly(self):
        item = self.execute()
        actual = [
            (
                row["date"],
                row["R_diameter"],
                row["S_diameter"],
            )
            for row in item["diameter_payload"]["daily_replay"]
        ]
        self.assertEqual(actual, list(LEGACY_DAILY_DIAMETER))

    def test_recovered_r_diameter_endpoints_match_source(self):
        item = self.execute()
        self.assertEqual(item["r_start_diameter"], 328)
        self.assertEqual(item["r_end_diameter"], 654)

    def test_recovered_s_diameter_endpoints_match_source(self):
        item = self.execute()
        self.assertEqual(item["s_start_diameter"], 289)
        self.assertEqual(item["s_end_diameter"], 572)

    def test_upper_band_diameter_series_matches_source_exactly(self):
        item = self.execute()
        actual = [
            (row["domain"], row["diameter"])
            for row in item["diameter_payload"]["upper_band_replay"]
        ]
        self.assertEqual(
            actual,
            list(LEGACY_UPPER_BAND_DIAMETER),
        )

    def test_all_diameter_values_stay_inside_source_scale(self):
        item = self.execute()
        for row in item["diameter_payload"]["daily_replay"]:
            self.assertGreaterEqual(row["R_diameter"], 0)
            self.assertLessEqual(row["R_diameter"], 1000)
            self.assertGreaterEqual(row["S_diameter"], 0)
            self.assertLessEqual(row["S_diameter"], 1000)
        for row in item["diameter_payload"]["upper_band_replay"]:
            self.assertGreaterEqual(row["diameter"], 0)
            self.assertLessEqual(row["diameter"], 1000)

    def test_diameter_is_historical_read_only_output(self):
        item = self.execute()
        payload = item["diameter_payload"]
        self.assertTrue(payload["historical_lane"])
        self.assertTrue(payload["read_only"])
        self.assertTrue(item["historical_replay_only"])
        self.assertFalse(item["live_diameter_recomputed"])

    def test_missing_formula_is_preserved_not_invented(self):
        item = self.execute()
        self.assertEqual(
            item["diameter_payload"]["coefficient_status"],
            "PROVISIONAL_NOT_RECOVERED",
        )
        self.assertEqual(
            item["diameter_payload"]["live_recomputation_status"],
            "NOT_AVAILABLE_FROM_RECOVERED_SOURCE",
        )
        self.assertFalse(
            item["metadata"]["coefficient_formula_recovered"]
        )
        self.assertFalse(
            item["metadata"]["new_live_coefficient_installed"]
        )
        self.assertEqual(
            item["formula_status"],
            "UNRECOVERED / DO NOT INVENT",
        )

    def test_unknown_replacement_source_is_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "do not fabricate a replacement replay",
        ):
            self.execute(source_ref="unknown diameter source")

    def test_master_and_live_wall_remain_unchanged(self):
        item = self.execute()
        payload = item["diameter_payload"]
        self.assertTrue(payload["master_wall_authoritative"])
        self.assertFalse(payload["master_wall_mutated"])
        self.assertFalse(payload["live_wall_mutated"])

    def test_selection_and_enactment_gates_remain_separate(self):
        item = self.execute()
        payload = item["diameter_payload"]
        self.assertTrue(
            payload["selection_enactment_gates_separate"]
        )
        self.assertFalse(
            payload["diameter_can_burst_selection_gate"]
        )

    def test_model_output_is_not_source_evidence(self):
        item = self.execute()
        self.assertFalse(
            item["diameter_payload"]["model_output_is_source_evidence"]
        )
        self.assertFalse(
            item["authority"]["diameter_output_is_source_evidence"]
        )

    def test_authority_firewall_is_explicit(self):
        item = self.execute()
        authority = item["authority"]
        self.assertFalse(authority["diameter_mutates_live_state"])
        self.assertFalse(
            authority["diameter_mutates_relationship_state"]
        )
        self.assertFalse(authority["diameter_mutates_master_wall"])
        self.assertFalse(authority["diameter_mutates_gates"])
        self.assertFalse(authority["diameter_mutates_consent"])
        self.assertFalse(
            authority["diameter_can_override_selection_gate"]
        )
        self.assertFalse(
            authority["diameter_can_override_enactment_gate"]
        )

    def test_same_request_is_idempotent(self):
        first = self.execute()
        second = self.execute()
        self.assertEqual(first["receipt_id"], second["receipt_id"])
        self.assertTrue(second["deduplicated"])

    def test_same_request_rejects_changed_note(self):
        self.execute()
        with self.assertRaisesRegex(
            ValueError,
            "different Hydraulic Diameter replay",
        ):
            self.execute(note="changed")

    def test_list_receipts_filters_by_source_ref(self):
        item = self.execute()
        rows = self.engine.list_receipts(
            self.relation_id,
            source_ref=SOURCE_REF,
        )
        self.assertEqual(
            [row["receipt_id"] for row in rows],
            [item["receipt_id"]],
        )
        self.assertEqual(
            self.engine.list_receipts(
                self.relation_id,
                source_ref="missing",
            ),
            [],
        )

    def test_canonical_payload_hash_is_stable(self):
        item = self.execute()
        self.assertEqual(
            item["diameter_payload_sha256"],
            CANONICAL_DIAMETER_PAYLOAD_SHA256,
        )

    def test_persisted_diameter_payload_tamper_fails_verification(self):
        item = self.execute()
        altered = copy.deepcopy(item["diameter_payload"])
        altered["daily_replay"][0]["R_diameter"] = 999
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE hydraulic_diameter_receipts
                SET diameter_payload_json=?
                WHERE receipt_id=?
                """,
                (
                    json.dumps(altered, sort_keys=True),
                    item["receipt_id"],
                ),
            )
        check = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(check["ok"])
        self.assertIn(
            "diameter_payload_sha256_mismatch",
            check["errors"],
        )
        self.assertIn(
            "canonical_diameter_payload_mismatch",
            check["errors"],
        )

    def test_persisted_manifest_formula_overclaim_fails_verification(self):
        item = self.execute()
        manifest = copy.deepcopy(item["source_manifest"])
        manifest["execution_contract"][
            "coefficient_formula_recovered"
        ] = True
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE hydraulic_diameter_receipts
                SET source_manifest_json=?
                WHERE receipt_id=?
                """,
                (
                    json.dumps(manifest, sort_keys=True),
                    item["receipt_id"],
                ),
            )
        check = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(check["ok"])
        self.assertIn(
            "coefficient_formula_recovered_execution_contract_invalid",
            check["errors"],
        )
        self.assertIn("source_manifest_sha256_mismatch", check["errors"])

    def test_persisted_manifest_gate_overclaim_fails_verification(self):
        item = self.execute()
        manifest = copy.deepcopy(item["source_manifest"])
        manifest["execution_contract"][
            "diameter_can_burst_selection_gate"
        ] = True
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE hydraulic_diameter_receipts
                SET source_manifest_json=?
                WHERE receipt_id=?
                """,
                (
                    json.dumps(manifest, sort_keys=True),
                    item["receipt_id"],
                ),
            )
        check = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(check["ok"])
        self.assertIn(
            "diameter_can_burst_selection_gate_execution_contract_invalid",
            check["errors"],
        )

    def test_cap209_and_cap211_through_cap213_remain_out_of_scope(self):
        item = self.execute()
        metadata = item["metadata"]
        self.assertFalse(metadata["cap_209_pressure_claimed_here"])
        self.assertFalse(metadata["cap_211_strength_claimed_here"])
        self.assertFalse(
            metadata["cap_212_qualified_flow_claimed_here"]
        )
        self.assertFalse(
            metadata["cap_213_uncertainty_envelope_claimed_here"]
        )

    def test_cap210_is_not_automatically_materialized_by_parent_simulation(self):
        item = self.execute()
        self.assertFalse(
            item["metadata"]["automatic_parent_simulation_materialization"]
        )

    def test_relation_is_required(self):
        with self.assertRaisesRegex(ValueError, "relation_id is required"):
            self.execute(relation_id="")

    def test_request_id_is_required(self):
        with self.assertRaisesRegex(ValueError, "request_id is required"):
            self.execute(request_id="")


if __name__ == "__main__":
    unittest.main()
