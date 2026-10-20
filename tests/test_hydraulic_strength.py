import copy
import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_hydraulic_strength import (
    CANONICAL_STRENGTH_PAYLOAD_SHA256,
    ERROR,
    LEGACY_DAILY_STRENGTH,
    LEGACY_UPPER_BAND_STRENGTH,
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
    HydraulicStrengthEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class HydraulicStrengthEngineTests(unittest.TestCase):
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
        self.engine = HydraulicStrengthEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def execute(self, **overrides):
        values = {
            "relation_id": self.relation_id,
            "request_id": "hyd-strength-1",
            "source_ref": SOURCE_REF,
            "note": "Recovered Hydraulic 1000 strength replay.",
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.run(**values)

    def test_receipt_identifies_cap211(self):
        item = self.execute()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["output_source_tier"], OUTPUT_SOURCE_TIER)
        self.assertEqual(item["metadata"]["source_capability"], "CAP-211")
        self.assertEqual(item["metadata"]["audit_unit"], "LT-AUDIT-MIG-211")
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
            item["strength_payload"]["sensor_definition"],
            SENSOR_DEFINITION,
        )
        self.assertTrue(
            item["strength_payload"][
                "strength_can_increase_while_center_holds"
            ]
        )

    def test_scale_is_zero_to_one_thousand(self):
        item = self.execute()
        self.assertEqual(
            item["strength_payload"]["scale"],
            {"minimum": SCALE_MIN, "maximum": SCALE_MAX},
        )

    def test_working_uncertainty_is_plus_minus_eighty(self):
        item = self.execute()
        calibration = item["strength_payload"]["working_calibration"]
        self.assertEqual(
            calibration["approximate_plus_minus"],
            UNCERTAINTY_PLUS_MINUS,
        )
        self.assertEqual(item["uncertainty_plus_minus"], 80)

    def test_daily_replay_contains_exactly_twenty_five_rows(self):
        item = self.execute()
        self.assertEqual(
            len(item["strength_payload"]["daily_replay"]),
            25,
        )

    def test_daily_replay_dates_match_source_horizon(self):
        item = self.execute()
        rows = item["strength_payload"]["daily_replay"]
        self.assertEqual(rows[0]["date"], "2026-08-27")
        self.assertEqual(rows[-1]["date"], "2026-09-20")
        self.assertEqual(item["replay_start_date"], "2026-08-27")
        self.assertEqual(item["replay_end_date"], "2026-09-20")

    def test_daily_strength_series_matches_recovered_source_exactly(self):
        item = self.execute()
        actual = [
            (
                row["date"],
                row["R_strength"],
                row["S_strength"],
            )
            for row in item["strength_payload"]["daily_replay"]
        ]
        self.assertEqual(actual, list(LEGACY_DAILY_STRENGTH))

    def test_recovered_r_strength_endpoints_match_source(self):
        item = self.execute()
        self.assertEqual(item["r_start_strength"], 423)
        self.assertEqual(item["r_end_strength"], 750)

    def test_recovered_s_strength_endpoints_match_source(self):
        item = self.execute()
        self.assertEqual(item["s_start_strength"], 400)
        self.assertEqual(item["s_end_strength"], 701)

    def test_upper_band_strength_series_matches_source_exactly(self):
        item = self.execute()
        actual = [
            (row["domain"], row["strength"])
            for row in item["strength_payload"]["upper_band_replay"]
        ]
        self.assertEqual(
            actual,
            list(LEGACY_UPPER_BAND_STRENGTH),
        )

    def test_all_strength_values_stay_inside_source_scale(self):
        item = self.execute()
        for row in item["strength_payload"]["daily_replay"]:
            self.assertGreaterEqual(row["R_strength"], 0)
            self.assertLessEqual(row["R_strength"], 1000)
            self.assertGreaterEqual(row["S_strength"], 0)
            self.assertLessEqual(row["S_strength"], 1000)
        for row in item["strength_payload"]["upper_band_replay"]:
            self.assertGreaterEqual(row["strength"], 0)
            self.assertLessEqual(row["strength"], 1000)

    def test_strength_is_historical_read_only_output(self):
        item = self.execute()
        payload = item["strength_payload"]
        self.assertTrue(payload["historical_lane"])
        self.assertTrue(payload["read_only"])
        self.assertTrue(item["historical_replay_only"])
        self.assertFalse(item["live_strength_recomputed"])

    def test_missing_formula_is_preserved_not_invented(self):
        item = self.execute()
        self.assertEqual(
            item["strength_payload"]["coefficient_status"],
            "PROVISIONAL_NOT_RECOVERED",
        )
        self.assertEqual(
            item["strength_payload"]["live_recomputation_status"],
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
            self.execute(source_ref="unknown strength source")

    def test_master_and_live_wall_remain_unchanged(self):
        item = self.execute()
        payload = item["strength_payload"]
        self.assertTrue(payload["master_wall_authoritative"])
        self.assertFalse(payload["master_wall_mutated"])
        self.assertFalse(payload["live_wall_mutated"])

    def test_selection_and_enactment_gates_remain_separate(self):
        item = self.execute()
        payload = item["strength_payload"]
        self.assertTrue(
            payload["selection_enactment_gates_separate"]
        )
        self.assertFalse(
            payload["strength_can_burst_selection_gate"]
        )

    def test_model_output_is_not_source_evidence(self):
        item = self.execute()
        self.assertFalse(
            item["strength_payload"]["model_output_is_source_evidence"]
        )
        self.assertFalse(
            item["authority"]["strength_output_is_source_evidence"]
        )

    def test_authority_firewall_is_explicit(self):
        item = self.execute()
        authority = item["authority"]
        self.assertFalse(authority["strength_mutates_live_state"])
        self.assertFalse(
            authority["strength_mutates_relationship_state"]
        )
        self.assertFalse(authority["strength_mutates_master_wall"])
        self.assertFalse(authority["strength_mutates_gates"])
        self.assertFalse(authority["strength_mutates_consent"])
        self.assertFalse(
            authority["strength_can_override_selection_gate"]
        )
        self.assertFalse(
            authority["strength_can_override_enactment_gate"]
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
            "different Hydraulic Strength replay",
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
            item["strength_payload_sha256"],
            CANONICAL_STRENGTH_PAYLOAD_SHA256,
        )

    def test_persisted_strength_payload_tamper_fails_verification(self):
        item = self.execute()
        altered = copy.deepcopy(item["strength_payload"])
        altered["daily_replay"][0]["R_strength"] = 999
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE hydraulic_strength_receipts
                SET strength_payload_json=?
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
            "strength_payload_sha256_mismatch",
            check["errors"],
        )
        self.assertIn(
            "canonical_strength_payload_mismatch",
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
                UPDATE hydraulic_strength_receipts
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
            "strength_can_burst_selection_gate"
        ] = True
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE hydraulic_strength_receipts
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
            "strength_can_burst_selection_gate_execution_contract_invalid",
            check["errors"],
        )

    def test_cap209_cap210_cap212_cap213_remain_out_of_scope(self):
        item = self.execute()
        metadata = item["metadata"]
        self.assertFalse(metadata["cap_209_pressure_claimed_here"])
        self.assertFalse(metadata["cap_210_diameter_claimed_here"])
        self.assertFalse(
            metadata["cap_212_qualified_flow_claimed_here"]
        )
        self.assertFalse(
            metadata["cap_213_uncertainty_envelope_claimed_here"]
        )

    def test_cap211_is_not_automatically_materialized_by_parent_simulation(self):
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



    def test_daily_strength_matches_independent_recovered_source_fixture(self):
        # Independent values transcribed from the source replay, not from engine constants.
        expected = [
            ("2026-08-27", 423, 400),
            ("2026-08-28", 423, 400),
            ("2026-08-29", 423, 400),
            ("2026-08-30", 433, 405),
            ("2026-08-31", 445, 413),
            ("2026-09-01", 444, 416),
            ("2026-09-02", 444, 416),
            ("2026-09-03", 444, 416),
            ("2026-09-04", 449, 421),
            ("2026-09-05", 449, 421),
            ("2026-09-06", 449, 421),
            ("2026-09-07", 468, 433),
            ("2026-09-08", 509, 473),
            ("2026-09-09", 509, 473),
            ("2026-09-10", 509, 473),
            ("2026-09-11", 509, 473),
            ("2026-09-12", 548, 505),
            ("2026-09-13", 554, 509),
            ("2026-09-14", 622, 577),
            ("2026-09-15", 655, 608),
            ("2026-09-16", 655, 608),
            ("2026-09-17", 695, 645),
            ("2026-09-18", 709, 658),
            ("2026-09-19", 718, 668),
            ("2026-09-20", 750, 701),
        ]
        item = self.execute()
        actual = [
            (row["date"], row["R_strength"], row["S_strength"])
            for row in item["strength_payload"]["daily_replay"]
        ]
        self.assertEqual(actual, expected)

    def test_upper_band_strength_proxies_match_independent_source_fixture(self):
        item = self.execute()
        self.assertTrue(item["strength_payload"]["upper_band_strength_is_proxy"])
        actual = [
            (row["domain"], row["strength"])
            for row in item["strength_payload"]["upper_band_replay"]
        ]
        self.assertEqual(actual, [
            ("DC", 524),
            ("REL", 374),
            ("GI", 418),
            ("CH", 274),
        ])

    def test_source_strength_replay_is_not_forced_monotone(self):
        item = self.execute()
        rows = item["strength_payload"]["daily_replay"]
        august_31 = next(x for x in rows if x["date"] == "2026-08-31")
        september_1 = next(x for x in rows if x["date"] == "2026-09-01")
        self.assertEqual((august_31["R_strength"], september_1["R_strength"]), (445, 444))


if __name__ == "__main__":
    unittest.main()
