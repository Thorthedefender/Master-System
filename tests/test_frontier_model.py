import tempfile
import unittest
from pathlib import Path

from services.relational.msc_frontier_model import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    FrontierModelEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class FrontierModelEngineTests(unittest.TestCase):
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
        self.engine = FrontierModelEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def record(
        record_id,
        rung,
        *,
        lane="receive",
        horizon="current",
        support_state="CONFIRMED",
        current_supported=True,
        formally_installed=False,
        inspectable_only=False,
        historically_demonstrated=False,
        observed_at=None,
        source_ref=None,
        source_tier="tier1",
        metadata=None,
    ):
        return {
            "record_id": record_id,
            "domain_key": rung[0],
            "frontier_lane": lane,
            "rung": rung,
            "horizon_kind": horizon,
            "support_state": support_state,
            "current_supported": current_supported,
            "formally_installed": formally_installed,
            "inspectable_only": inspectable_only,
            "historically_demonstrated": historically_demonstrated,
            "observed_at": observed_at or "2026-09-29T15:09:00-05:00",
            "source_ref": source_ref or ("fixture:" + record_id),
            "source_tier": source_tier,
            "metadata": metadata or {},
        }

    def evaluate(self, records, *, domain="R", lane="receive"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            domain_key=domain,
            frontier_lane=lane,
            frontier_records=records,
        )

    def test_current_supported_max_is_highest_explicit_same_lane_rung(self):
        records = [
            self.record("r4", "R4", support_state="DEMONSTRATED CURRENTLY"),
            self.record(
                "r7",
                "R7",
                support_state="CONFIRMED",
                observed_at="2026-09-29T15:09:00-05:00",
            ),
        ]
        before = self.store.state(self.relation_id)
        result = self.evaluate(records)
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["current_supported_max"], "R7")
        self.assertEqual(result["selected_record_id"], "r7")
        self.assertEqual(result["result_state"], "FRONTIER_MODEL_RESOLVED")
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_historical_r10_does_not_raise_current_r_frontier(self):
        records = [
            self.record("current-r4", "R4"),
            self.record(
                "historical-r10",
                "R10",
                horizon="historical",
                support_state="HISTORICALLY DEMONSTRATED",
                current_supported=False,
                historically_demonstrated=True,
                observed_at="2025-11-16T12:00:00-06:00",
            ),
        ]
        result = self.evaluate(records)

        self.assertEqual(result["current_supported_max"], "R4")
        self.assertEqual(result["historical_demonstrated_max"], "R10")
        self.assertFalse(
            result["source_manifest"]["projection"][
                "historical_max_eligible_for_current_frontier"
            ]
        )

    def test_inspectable_r8_does_not_promote_confirmed_r7_receive(self):
        records = [
            self.record("r7", "R7", support_state="CONFIRMED"),
            self.record(
                "r8-adjacent",
                "R8",
                support_state="INSPECTABLE / ADJACENT / NOT FORMALLY INSTALLED",
                current_supported=False,
                inspectable_only=True,
            ),
        ]
        result = self.evaluate(records)

        self.assertEqual(result["current_supported_max"], "R7")
        self.assertEqual(result["current_inspectable_max"], "R8")
        self.assertFalse(
            result["source_manifest"]["projection"][
                "inspectable_only_eligible_for_current_frontier"
            ]
        )

    def test_topic_receive_r9_does_not_raise_receive_lane(self):
        records = [
            self.record("r7-receive", "R7", lane="receive"),
            self.record(
                "r9-topic",
                "R9",
                lane="dc_choice_topic_receive",
                support_state="CONFIRMED / OPEN",
            ),
        ]
        receive = self.evaluate(records, lane="receive")
        topic = self.evaluate(records, lane="dc_choice_topic_receive")

        self.assertEqual(receive["current_supported_max"], "R7")
        self.assertEqual(topic["current_supported_max"], "R9")
        self.assertFalse(
            receive["source_manifest"]["projection"][
                "cross_lane_record_eligible_for_current_frontier"
            ]
        )

    def test_receive_r7_does_not_create_expressive_high_r_frontier(self):
        records = [
            self.record("r7-receive", "R7", lane="receive"),
            self.record(
                "r2-expressive",
                "R2",
                lane="expressive_self_generated",
                support_state="DEMONSTRATED CURRENTLY",
            ),
        ]
        receive = self.evaluate(records, lane="receive")
        expressive = self.evaluate(
            records,
            lane="expressive_self_generated",
        )

        self.assertEqual(receive["current_supported_max"], "R7")
        self.assertEqual(expressive["current_supported_max"], "R2")
        self.assertFalse(
            receive["source_manifest"]["projection"][
                "receive_implies_expressive_initiation"
            ]
        )

    def test_receive_frontier_does_not_create_same_code_reciprocity(self):
        records = [self.record("r7-receive", "R7", lane="receive")]
        result = self.evaluate(records, lane="same_code_reciprocity")

        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_CURRENT_SUPPORTED_FRONTIER",
        )
        self.assertIsNone(result["current_supported_max"])

    def test_s_receive_and_s_expressive_remain_distinct(self):
        records = [
            self.record(
                "s2-receive",
                "S2",
                lane="receive",
                support_state="OBSERVED / CURRENT CLEAN ANCHOR",
            ),
        ]
        receive = self.evaluate(records, domain="S", lane="receive")
        expressive = self.evaluate(
            records,
            domain="S",
            lane="expressive_self_generated",
        )

        self.assertEqual(receive["current_supported_max"], "S2")
        self.assertEqual(
            expressive["result_state"],
            "UNKNOWN_NO_CURRENT_SUPPORTED_FRONTIER",
        )

    def test_empty_records_is_explicit_unknown(self):
        result = self.evaluate([])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_CURRENT_SUPPORTED_FRONTIER",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")

    def test_cross_domain_records_do_not_enter_target_frontier(self):
        records = [
            self.record("r4", "R4"),
            self.record("s5", "S5"),
        ]
        r_result = self.evaluate(records, domain="R")
        s_result = self.evaluate(records, domain="S")

        self.assertEqual(r_result["current_supported_max"], "R4")
        self.assertEqual(s_result["current_supported_max"], "S5")

    def test_exact_duplicate_record_id_deduplicates(self):
        item = self.record("dup", "R4")
        result = self.evaluate([item, dict(item)])

        self.assertEqual(len(result["frontier_records"]), 1)
        self.assertEqual(result["current_supported_max"], "R4")

    def test_conflicting_duplicate_record_id_rejects(self):
        first = self.record("dup-conflict", "R4")
        second = dict(first)
        second["rung"] = "R5"
        with self.assertRaisesRegex(ValueError, "conflicting duplicate record_id"):
            self.evaluate([first, second])

    def test_rung_domain_must_match_record_domain(self):
        bad = self.record("bad-domain", "R4")
        bad["domain_key"] = "S"
        with self.assertRaisesRegex(ValueError, "rung domain must match"):
            self.evaluate([bad])

    def test_inspectable_only_cannot_be_marked_current_supported(self):
        bad = self.record(
            "bad-inspectable",
            "R8",
            current_supported=True,
            inspectable_only=True,
        )
        with self.assertRaisesRegex(
            ValueError,
            "inspectable_only cannot be current_supported",
        ):
            self.evaluate([bad])

    def test_historical_demonstrated_requires_historical_horizon(self):
        bad = self.record(
            "bad-history",
            "R10",
            historically_demonstrated=True,
        )
        with self.assertRaisesRegex(
            ValueError,
            "historically_demonstrated record must use historical horizon",
        ):
            self.evaluate([bad])

    def test_reordered_request_deduplicates_deterministically(self):
        early = self.record(
            "early",
            "R4",
            observed_at="2026-09-12T12:00:00-05:00",
        )
        later = self.record(
            "later",
            "R7",
            observed_at="2026-09-29T15:09:00-05:00",
        )
        first = self.evaluate([later, early])
        second = self.evaluate([early, later])

        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["current_supported_max"], "R7")

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        records = [self.record("tamper", "R7")]
        kwargs = {
            "relation_id": self.relation_id,
            "domain_key": "R",
            "frontier_lane": "receive",
            "frontier_records": records,
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE frontier_model_evaluations
                SET current_supported_max_json='"R10"'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("current_supported_max_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.engine.evaluate(**kwargs)

    def test_later_supported_frontier_creates_new_receipt_preserving_prior(self):
        first_record = self.record(
            "r4",
            "R4",
            observed_at="2026-09-12T12:00:00-05:00",
        )
        first = self.evaluate([first_record])
        later_record = self.record(
            "r7",
            "R7",
            observed_at="2026-09-29T15:09:00-05:00",
        )
        second = self.evaluate([first_record, later_record])

        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["current_supported_max"], "R4")
        self.assertEqual(second["current_supported_max"], "R7")
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_authority_and_native_error_identity_are_stable(self):
        self.assertEqual(PRIMARY_AUTHORITY_LAW, "AUTH-010")
        self.assertIn("AUTH-002", AUTHORITY_LAWS)
        self.assertIn("AUTH-009", AUTHORITY_LAWS)\n        self.assertIn("AUTH-019", AUTHORITY_LAWS)\n        self.assertIn("AUTH-032", AUTHORITY_LAWS)
        result = self.evaluate([self.record("authority", "R7")])
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["consent_frontier_inferred"])
        self.assertFalse(projection["formal_selection_inferred"])
        self.assertFalse(projection["enactment_inferred"])
        self.assertFalse(projection["relationship_title_inferred"])
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                domain_key="",
                frontier_lane="",
                frontier_records=[],
            )


if __name__ == "__main__":
    unittest.main()
