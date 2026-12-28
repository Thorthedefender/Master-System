import copy
import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_hydraulic_pressure import (
    CANONICAL_PRESSURE_PAYLOAD_SHA256,
    ERROR,
    LEGACY_DAILY_PRESSURE,
    LEGACY_UPPER_BAND_PRESSURE,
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
    HydraulicPressureEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class HydraulicPressureEngineTests(unittest.TestCase):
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
        self.engine = HydraulicPressureEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def execute(self, **overrides):
        values = {
            "relation_id": self.relation_id,
            "request_id": "hyd-pressure-1",
            "source_ref": SOURCE_REF,
            "note": "Recovered Hydraulic 1000 pressure replay.",
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.run(**values)

    def test_receipt_identifies_cap209(self):
        item = self.execute()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["output_source_tier"], OUTPUT_SOURCE_TIER)
        self.assertEqual(item["metadata"]["source_capability"], "CAP-209")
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
            item["pressure_payload"]["sensor_definition"],
            SENSOR_DEFINITION,
        )
        self.assertTrue(
            item["pressure_payload"][
                "pressure_can_rise_while_center_holds"
            ]
        )

    def test_scale_is_zero_to_one_thousand(self):
        item = self.execute()
        self.assertEqual(
            item["pressure_payload"]["scale"],
            {"minimum": SCALE_MIN, "maximum": SCALE_MAX},
        )

    def test_working_uncertainty_is_plus_minus_eighty(self):
        item = self.execute()
        calibration = item["pressure_payload"]["working_calibration"]
        self.assertEqual(
            calibration["approximate_plus_minus"],
            UNCERTAINTY_PLUS_MINUS,
        )
        self.assertEqual(item["uncertainty_plus_minus"], 80)

    def test_daily_replay_contains_exactly_twenty_five_rows(self):
        item = self.execute()
        self.assertEqual(
            len(item["pressure_payload"]["daily_replay"]),
            25,
        )

    def test_daily_replay_dates_match_source_horizon(self):
        item = self.execute()
        rows = item["pressure_payload"]["daily_replay"]
        self.assertEqual(rows[0]["date"], "2026-08-27")
        self.assertEqual(rows[-1]["date"], "2026-09-20")
        self.assertEqual(item["replay_start_date"], "2026-08-27")
        self.assertEqual(item["replay_end_date"], "2026-09-20")

    def test_daily_pressure_series_matches_recovered_source_exactly(self):
        item = self.execute()
        actual = [
            (
                row["date"],
                row["R_pressure"],
                row["S_pressure"],
            )
            for row in item["pressure_payload"]["daily_replay"]
        ]
        self.assertEqual(actual, list(LEGACY_DAILY_PRESSURE))

    def test_recovered_r_pressure_endpoints_match_source(self):
        item = self.execute()
        self.assertEqual(item["r_start_pressure"], 361)
        self.assertEqual(item["r_end_pressure"], 806)

    def test_recovered_s_pressure_endpoints_match_source(self):
        item = self.execute()
        self.assertEqual(item["s_start_pressure"], 200)
        self.assertEqual(item["s_end_pressure"], 394)

    def test_upper_band_pressure_series_matches_source_exactly(self):
        item = self.execute()
        actual = [
            (row["domain"], row["pressure"])
            for row in item["pressure_payload"]["upper_band_replay"]
        ]
        self.assertEqual(
            actual,
            list(LEGACY_UPPER_BAND_PRESSURE),
        )

    def test_all_pressure_values_stay_inside_source_scale(self):
        item = self.execute()
        for row in item["pressure_payload"]["daily_replay"]:
            self.assertGreaterEqual(row["R_pressure"], 0)
            self.assertLessEqual(row["R_pressure"], 1000)
            self.assertGreaterEqual(row["S_pressure"], 0)
            self.assertLessEqual(row["S_pressure"], 1000)
        for row in item["pressure_payload"]["upper_band_replay"]:
            self.assertGreaterEqual(row["pressure"], 0)
            self.assertLessEqual(row["pressure"], 1000)

    def test_pressure_is_historical_read_only_output(self):
        item = self.execute()
        payload = item["pressure_payload"]
        self.assertTrue(payload["historical_lane"])
        self.assertTrue(payload["read_only"])
        self.assertTrue(item["historical_replay_only"])
        self.assertFalse(item["live_pressure_recomputed"])

    def test_missing_formula_is_preserved_not_invented(self):
        item = self.execute()
        self.assertEqual(
            item["pressure_payload"]["coefficient_status"],
            "PROVISIONAL_NOT_RECOVERED",
        )
        self.assertEqual(
            item["pressure_payload"]["live_recomputation_status"],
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
            self.execute(source_ref="unknown pressure source")

    def test_master_and_live_wall_remain_unchanged(self):
        item = self.execute()
        payload = item["pressure_payload"]
        self.assertTrue(payload["master_wall_authoritative"])
        self.assertFalse(payload["master_wall_mutated"])
        self.assertFalse(payload["live_wall_mutated"])

    def test_selection_and_enactment_gates_remain_separate(self):
        item = self.execute()
        payload = item["pressure_payload"]
        self.assertTrue(
            payload["selection_enactment_gates_separate"]
        )
        self.assertFalse(
            payload["pressure_can_burst_selection_gate"]
        )

    def test_model_output_is_not_source_evidence(self):
        item = self.execute()
        self.assertFalse(
            item["pressure_payload"]["model_output_is_source_evidence"]
        )
        self.assertFalse(
            item["authority"]["pressure_output_is_source_evidence"]
        )

    def test_authority_firewall_is_explicit(self):
        item = self.execute()
        authority = item["authority"]
        self.assertFalse(authority["pressure_mutates_live_state"])
        self.assertFalse(
            authority["pressure_mutates_relationship_state"]
        )
        self.assertFalse(authority["pressure_mutates_master_wall"])
        self.assertFalse(authority["pressure_mutates_gates"])
        self.assertFalse(authority["pressure_mutates_consent"])
        self.assertFalse(
            authority["pressure_can_override_selection_gate"]
        )
        self.assertFalse(
            authority["pressure_can_override_enactment_gate"]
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
            "different Hydraulic Pressure replay",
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
            item["pressure_payload_sha256"],
            CANONICAL_PRESSURE_PAYLOAD_SHA256,
        )

    def test_persisted_pressure_payload_tamper_fails_verification(self):
        item = self.execute()
        altered = copy.deepcopy(item["pressure_payload"])
        altered["daily_replay"][0]["R_pressure"] = 999
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE hydraulic_pressure_receipts
                SET pressure_payload_json=?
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
            "pressure_payload_sha256_mismatch",
            check["errors"],
        )
        self.assertIn(
            "canonical_pressure_payload_mismatch",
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
                UPDATE hydraulic_pressure_receipts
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
            "pressure_can_burst_selection_gate"
        ] = True
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE hydraulic_pressure_receipts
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
            "pressure_can_burst_selection_gate_execution_contract_invalid",
            check["errors"],
        )

    def test_cap210_through_cap213_remain_out_of_scope(self):
        item = self.execute()
        metadata = item["metadata"]
        self.assertFalse(metadata["cap_210_diameter_claimed_here"])
        self.assertFalse(metadata["cap_211_strength_claimed_here"])
        self.assertFalse(
            metadata["cap_212_qualified_flow_claimed_here"]
        )
        self.assertFalse(
            metadata["cap_213_uncertainty_envelope_claimed_here"]
        )

    def test_cap209_is_not_automatically_materialized_by_parent_simulation(self):
        item = self.execute()
        self.assertFalse(
            item["metadata"]["automatic_parent_simulation_materialization"]
        )

    def test_gap016_repeated_sandbox_replay_does_not_promote(self):
        from services.migrations.msc_learning_thor_source_inventory import (
            load_source_inventory_lock,
        )

        sizes = {
            row["path"]: int(row["size_bytes"])
            for row in load_source_inventory_lock()["records"]
        }
        self.assertEqual(
            sizes["/Learning Thor/Sandbox/Learning_Thor_Hydraulic_1000_Sandbox_Replay_2026-09-20.md"],
            4502,
        )
        receipts = []
        for index in range(3):
            before = self.store.state(self.relation_id)
            item = self.execute(request_id="gap016-" + str(index))
            after = self.store.state(self.relation_id)
            self.assertEqual(item["source_status"], "HISTORICAL / EXPERIMENTAL / READ-ONLY")
            self.assertEqual(item["output_source_tier"], "TIER3 / MODEL-DERIVED")
            self.assertTrue(item["historical_replay_only"])
            self.assertFalse(item["profile_promoted"])
            self.assertFalse(item["authority"]["pressure_promotes_profile"])
            self.assertFalse(item["live_pressure_recomputed"])
            for key in ("formal_states", "process_states", "active_gates"):
                self.assertEqual(before[key], after[key])
            receipts.append(item["receipt_id"])
        self.assertEqual(len(set(receipts)), 3)
        for receipt in receipts:
            self.assertTrue(self.engine.verify_receipt(receipt)["ok"])

    def test_gap016_canonical_status_relabel_is_not_valid_promotion(self):
        item = self.execute()
        payload = copy.deepcopy(item["pressure_payload"])
        payload["source_status"] = "CANONICAL"
        with self.store.connect() as con:
            con.execute(
                "UPDATE hydraulic_pressure_receipts SET pressure_payload_json=? WHERE receipt_id=?",
                (json.dumps(payload, sort_keys=True), item["receipt_id"]),
            )
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("source_status_mismatch", verification["errors"])

    def test_relation_is_required(self):
        with self.assertRaisesRegex(ValueError, "relation_id is required"):
            self.execute(relation_id="")

    def test_request_id_is_required(self):
        with self.assertRaisesRegex(ValueError, "request_id is required"):
            self.execute(request_id="")


if __name__ == "__main__":
    unittest.main()
