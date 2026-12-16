import tempfile
import unittest
from pathlib import Path

from services.relational.msc_local_global_escalation import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    LocalGlobalEscalationEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class LocalGlobalEscalationEngineTests(unittest.TestCase):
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
        self.engine = LocalGlobalEscalationEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def local(
        value,
        *,
        lane_key="AffLocalEscalation",
        observed_at="2026-09-23T16:18:00-05:00",
        metadata=None,
    ):
        return {
            "lane_key": lane_key,
            "local_escalation": value,
            "source_ref": "fixture:local",
            "source_tier": "tier1",
            "source_identity": "source:local",
            "observed_at": observed_at,
            "metadata": metadata or {},
        }

    @staticmethod
    def global_(
        value,
        *,
        wall_key="RC_GlobalEscalation",
        observed_at="2026-09-23T16:18:00-05:00",
        metadata=None,
    ):
        return {
            "wall_key": wall_key,
            "global_escalation": value,
            "source_ref": "fixture:global",
            "source_tier": "tier1",
            "source_identity": "source:global",
            "observed_at": observed_at,
            "metadata": metadata or {},
        }

    def evaluate(self, local_value, global_value, *, horizon="current"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            horizon_kind=horizon,
            local_lane_state=self.local(local_value),
            global_wall_state=self.global_(global_value),
        )

    def test_blocking_source_parity_local_yes_global_zero(self):
        before = self.store.state(self.relation_id)
        result = self.evaluate("YES", 0)
        after = self.store.state(self.relation_id)
        self.assertEqual(result["schema"], SCHEMA)
        self.assertTrue(result["local_escalation"])
        self.assertFalse(result["global_escalation"])
        self.assertEqual(
            result["result_state"],
            "LOCAL_ESCALATION_WITHOUT_GLOBAL_PROMOTION",
        )
        self.assertEqual(
            result["metadata"]["recovered_rule"],
            "AffLocalEscalation may be YES while RC_GlobalEscalation=0",
        )
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_local_and_global_escalation_can_both_be_explicit(self):
        result = self.evaluate(True, True)
        self.assertEqual(result["result_state"], "LOCAL_AND_GLOBAL_ESCALATION")
        self.assertTrue(result["local_escalation"])
        self.assertTrue(result["global_escalation"])

    def test_global_escalation_can_exist_without_local_lane(self):
        result = self.evaluate(False, True)
        self.assertEqual(
            result["result_state"],
            "GLOBAL_ESCALATION_WITHOUT_LOCAL_LANE",
        )

    def test_no_escalation_state_is_explicit(self):
        result = self.evaluate(False, False)
        self.assertEqual(result["result_state"], "NO_LOCAL_OR_GLOBAL_ESCALATION")

    def test_local_does_not_infer_global(self):
        result = self.evaluate("YES", "NO")
        self.assertFalse(
            result["source_manifest"]["projection"][
                "local_escalation_infers_global_escalation"
            ]
        )

    def test_global_does_not_infer_local(self):
        result = self.evaluate("NO", "YES")
        self.assertFalse(
            result["source_manifest"]["projection"][
                "global_escalation_infers_local_escalation"
            ]
        )

    def test_positive_band_gap_metadata_does_not_promote_global(self):
        local = self.local(
            "YES",
            metadata={"band_gap": 3, "band_gap_positive": True},
        )
        global_state = self.global_(0)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            horizon_kind="current",
            local_lane_state=local,
            global_wall_state=global_state,
        )
        self.assertFalse(result["global_escalation"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "positive_band_gap_infers_global_escalation"
            ]
        )

    def test_frontier_height_does_not_promote_global(self):
        local = self.local(
            "YES",
            metadata={"frontier_height": "R6"},
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            horizon_kind="current",
            local_lane_state=local,
            global_wall_state=self.global_(0),
        )
        self.assertFalse(result["global_escalation"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "frontier_height_infers_global_escalation"
            ]
        )

    def test_selection_does_not_promote_global(self):
        local = self.local(
            "YES",
            metadata={
                "behavioral_selection": 0.9,
                "formal_selection": "SELECTED",
            },
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            horizon_kind="current",
            local_lane_state=local,
            global_wall_state=self.global_(0),
        )
        self.assertFalse(result["global_escalation"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "selection_infers_global_escalation"
            ]
        )

    def test_enactment_does_not_promote_global(self):
        local = self.local(
            "YES",
            metadata={"E_R_Thor": "PRESENT", "E_REL": "PRESENT"},
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            horizon_kind="current",
            local_lane_state=local,
            global_wall_state=self.global_(0),
        )
        self.assertFalse(result["global_escalation"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "enactment_infers_global_escalation"
            ]
        )

    def test_consent_does_not_promote_global(self):
        local = self.local("YES", metadata={"consent": "OPEN"})
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            horizon_kind="current",
            local_lane_state=local,
            global_wall_state=self.global_(0),
        )
        self.assertFalse(result["global_escalation"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "consent_infers_global_escalation"
            ]
        )

    def test_yes_no_and_one_zero_normalize_equivalently(self):
        first = self.evaluate("YES", "NO")
        second = self.evaluate(1, 0)
        self.assertEqual(first["local_escalation"], second["local_escalation"])
        self.assertEqual(first["global_escalation"], second["global_escalation"])
        self.assertEqual(first["result_state"], second["result_state"])

    def test_source_native_values_are_preserved(self):
        result = self.evaluate("YES", 0)
        self.assertEqual(
            result["local_lane_state"]["local_escalation"],
            "YES",
        )
        self.assertEqual(
            result["global_wall_state"]["global_escalation"],
            0,
        )

    def test_invalid_local_escalation_rejects(self):
        with self.assertRaisesRegex(ValueError, "local_escalation"):
            self.evaluate("MAYBE", 0)

    def test_invalid_global_escalation_rejects(self):
        with self.assertRaisesRegex(ValueError, "global_escalation"):
            self.evaluate("YES", 2)

    def test_missing_local_source_identity_rejects(self):
        local = self.local("YES")
        local["source_identity"] = ""
        with self.assertRaisesRegex(
            ValueError,
            "source_ref, source_tier, and source_identity are required",
        ):
            self.engine.evaluate(
                relation_id=self.relation_id,
                horizon_kind="current",
                local_lane_state=local,
                global_wall_state=self.global_(0),
            )

    def test_current_and_historical_receipts_are_separate(self):
        current = self.evaluate("YES", 0, horizon="current")
        historical = self.evaluate("YES", 0, horizon="historical")
        self.assertNotEqual(current["evaluation_id"], historical["evaluation_id"])
        self.assertFalse(
            current["source_manifest"]["projection"][
                "historical_state_promoted_to_current"
            ]
        )

    def test_equivalent_request_deduplicates(self):
        first = self.evaluate("YES", 0)
        second = self.evaluate("YES", 0)
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_source_change_creates_new_receipt_preserving_prior(self):
        first = self.evaluate("YES", 0)
        changed_global = self.global_(1)
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            horizon_kind="current",
            local_lane_state=self.local("YES"),
            global_wall_state=changed_global,
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(
            first["result_state"],
            "LOCAL_ESCALATION_WITHOUT_GLOBAL_PROMOTION",
        )
        self.assertEqual(second["result_state"], "LOCAL_AND_GLOBAL_ESCALATION")
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        kwargs = {
            "relation_id": self.relation_id,
            "horizon_kind": "current",
            "local_lane_state": self.local("YES"),
            "global_wall_state": self.global_(0),
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE local_global_escalation_evaluations
                SET global_escalation=1
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("global_escalation_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_authority_scope_and_native_error_identity_are_stable(self):
        self.assertEqual(PRIMARY_AUTHORITY_LAW, "AUTH-036")
        self.assertIn("AUTH-027", AUTHORITY_LAWS)
        self.assertIn("AUTH-040", AUTHORITY_LAWS)
        result = self.evaluate("YES", 0)
        self.assertFalse(
            result["metadata"][
                "transaction_155_high_state_settlement_implemented_here"
            ]
        )
        self.assertFalse(
            result["metadata"]["transaction_167_center_hold_implemented_here"]
        )
        self.assertFalse(result["local_lane_mutated"])
        self.assertFalse(result["global_wall_mutated"])
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                horizon_kind="current",
                local_lane_state=self.local("YES"),
                global_wall_state=self.global_(0),
            )


if __name__ == "__main__":
    unittest.main()
