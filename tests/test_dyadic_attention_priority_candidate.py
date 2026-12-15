import tempfile
import unittest
from pathlib import Path

from services.relational.msc_dyadic_attention_priority_candidate import (
    AUTHORITY_LAW,
    CONTEXT_KEY_PREFIX,
    ERROR,
    MIN_COMPETING_CHANNELS,
    SCHEMA,
    DyadicAttentionPriorityCandidateEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class DyadicAttentionPriorityCandidateEngineTests(unittest.TestCase):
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
        self.engine = DyadicAttentionPriorityCandidateEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def evidence(
        self,
        suffix: str,
        *,
        candidate_key: str = "interaction_priority_allocation",
        channels: int = 2,
        validated: bool = True,
        source_tier: str = "tier2",
        observation: str = (
            "active Thor↔Els lane continued while another social channel "
            "was also active"
        ),
    ):
        return self.store.add_context(
            relation_id=self.relation_id,
            context_key=CONTEXT_KEY_PREFIX + candidate_key,
            value={
                "validated_multi_chat_evidence": validated,
                "candidate_key": candidate_key,
                "allocation_observation": observation,
                "competing_channel_count": channels,
                "validation_basis": "owner-reviewed multi-chat context",
                "source_contract": "Daily Growth Tracker 2026-09-13",
                "current_hidden_state_fact": False,
                "suffix": suffix,
            },
            source_tier=source_tier,
            confidence=1.0,
            source_kind="learning_thor_multi_chat_candidate_context",
            source_ref="attention-candidate:" + suffix,
            status="active",
        )

    def test_missing_evidence_is_unknown_and_read_only(self):
        before = self.store.state(self.relation_id)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            candidate_key="interaction_priority_allocation",
        )
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_VALIDATED_MULTI_CHAT_EVIDENCE",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(result["evidence_count"], 0)
        self.assertEqual(result["competing_channel_max"], 0)
        self.assertEqual(result["candidate_context"], [])
        self.assertEqual(result["metadata"]["authority_laws"], [AUTHORITY_LAW])
        self.assertFalse(
            result["metadata"]["single_channel_activity_can_define_candidate"]
        )
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])

    def test_validated_multi_chat_evidence_yields_tier2_candidate_only(self):
        prior = self.evidence("one")
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            candidate_key="interaction_priority_allocation",
        )

        self.assertEqual(
            result["result_state"],
            "TIER2_DYADIC_ATTENTION_PRIORITY_CANDIDATE_CONTEXT",
        )
        self.assertEqual(result["status"], "EXPERIMENTAL_CANDIDATE_UNPROMOTED")
        self.assertEqual(result["evidence_count"], 1)
        self.assertEqual(result["competing_channel_max"], 2)
        self.assertEqual(result["context_ids"], [prior["context_id"]])
        self.assertEqual(result["candidate_context"][0]["source_tier"], "tier2")
        self.assertEqual(
            result["metadata"]["minimum_competing_channels"],
            MIN_COMPETING_CHANNELS,
        )
        self.assertTrue(result["metadata"]["candidate_remains_tier2_context"])
        self.assertFalse(
            result["metadata"]["candidate_is_current_hidden_state_fact"]
        )
        self.assertTrue(
            result["metadata"][
                "direct_timing_exposure_corroboration_required_for_promotion"
            ]
        )
        self.assertFalse(
            result["metadata"]["promotion_out_of_candidate_defined_here"]
        )
        self.assertFalse(
            result["metadata"]["candidate_can_independently_raise_r_or_s"]
        )
        self.assertFalse(result["metadata"]["candidate_can_prove_romance"])
        self.assertFalse(result["metadata"]["candidate_can_prove_exclusivity"])
        self.assertFalse(
            result["metadata"]["candidate_can_prove_partner_choice"]
        )
        self.assertFalse(result["metadata"]["candidate_can_prove_consent"])
        self.assertFalse(
            result["metadata"]["evaluation_mutates_relationship_state"]
        )
        self.assertFalse(result["metadata"]["evaluation_mutates_gate_state"])
        self.assertFalse(result["metadata"]["evaluation_mutates_consent"])
        self.assertTrue(result["verification"]["ok"])

    def test_single_channel_context_is_ineligible_and_cannot_be_selected(self):
        raw = self.evidence("single-channel", channels=1)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            candidate_key="interaction_priority_allocation",
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_VALIDATED_MULTI_CHAT_EVIDENCE",
        )

        with self.assertRaisesRegex(ValueError, "lacks competing channels"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                candidate_key="interaction_priority_allocation",
                context_ids=[raw["context_id"]],
            )

    def test_unvalidated_or_non_tier2_context_is_not_candidate_evidence(self):
        unvalidated = self.evidence("unvalidated", validated=False)
        direct = self.evidence("direct", source_tier="tier1")
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            candidate_key="interaction_priority_allocation",
        )
        self.assertEqual(result["evidence_count"], 0)

        for item in (unvalidated, direct):
            with self.assertRaisesRegex(ValueError, "non-tier2, unvalidated"):
                self.engine.evaluate(
                    relation_id=self.relation_id,
                    candidate_key="interaction_priority_allocation",
                    context_ids=[item["context_id"]],
                )

    def test_explicit_selection_cannot_cross_candidate_key(self):
        selected = self.evidence("selected")
        other = self.evidence(
            "other",
            candidate_key="another_candidate",
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            candidate_key="interaction_priority_allocation",
            context_ids=[selected["context_id"]],
        )
        self.assertEqual(result["context_ids"], [selected["context_id"]])

        with self.assertRaisesRegex(ValueError, "another relation/candidate key"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                candidate_key="interaction_priority_allocation",
                context_ids=[other["context_id"]],
            )

    def test_equivalent_evaluation_deduplicates_after_verification(self):
        prior = self.evidence("dedupe")
        kwargs = {
            "relation_id": self.relation_id,
            "candidate_key": "interaction_priority_allocation",
            "context_ids": [prior["context_id"]],
        }
        first = self.engine.evaluate(**kwargs)
        second = self.engine.evaluate(**kwargs)

        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        prior = self.evidence("tamper")
        kwargs = {
            "relation_id": self.relation_id,
            "candidate_key": "interaction_priority_allocation",
            "context_ids": [prior["context_id"]],
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE dyadic_attention_priority_evaluations
                SET competing_channel_max=9
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "competing_channel_max_mismatch",
            verification["errors"],
        )
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_later_candidate_context_creates_new_receipt_and_preserves_old(self):
        first_prior = self.evidence("history-a", channels=2)
        first = self.engine.evaluate(
            relation_id=self.relation_id,
            candidate_key="interaction_priority_allocation",
        )
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )

        second_prior = self.evidence(
            "history-b",
            channels=3,
            observation="Thor↔Els lane continued across three active channels",
        )
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            candidate_key="interaction_priority_allocation",
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["evidence_count"], 1)
        self.assertEqual(second["evidence_count"], 2)
        self.assertEqual(second["competing_channel_max"], 3)
        self.assertEqual(
            second["context_ids"],
            [first_prior["context_id"], second_prior["context_id"]],
        )
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_gap016_repeated_validated_candidate_use_does_not_promote(self):
        from services.migrations.msc_learning_thor_source_inventory import (
            load_source_inventory_lock,
        )

        lock = load_source_inventory_lock()
        sizes = {item["path"]: int(item["size_bytes"]) for item in lock["records"]}
        self.assertEqual(sizes["/Learning Thor/Daily Growth Tracker 2026-09-13.md"], 20685)
        receipts = []
        for index in range(3):
            self.evidence("gap016-" + str(index), channels=index + 2)
            before = self.store.state(self.relation_id)
            result = self.engine.evaluate(
                relation_id=self.relation_id,
                candidate_key="interaction_priority_allocation",
            )
            after = self.store.state(self.relation_id)
            self.assertEqual(result["evidence_count"], index + 1)
            self.assertEqual(result["status"], "EXPERIMENTAL_CANDIDATE_UNPROMOTED")
            self.assertTrue(result["metadata"]["candidate_remains_tier2_context"])
            self.assertTrue(result["metadata"]["direct_timing_exposure_corroboration_required_for_promotion"])
            self.assertFalse(result["metadata"]["promotion_out_of_candidate_defined_here"])
            self.assertFalse(result["metadata"]["candidate_is_current_hidden_state_fact"])
            for key in ("formal_states", "process_states", "active_gates"):
                self.assertEqual(before[key], after[key])
            receipts.append(result["evaluation_id"])
        self.assertEqual(len(set(receipts)), 3)
        for receipt in receipts:
            self.assertTrue(self.engine.verify_evaluation(receipt)["ok"])

    def test_native_error_identity_is_stable(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id=self.relation_id,
                candidate_key="",
            )


if __name__ == "__main__":
    unittest.main()
