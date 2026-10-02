import tempfile
import unittest
from pathlib import Path

from services.relational.msc_love_observed_known_shadow import (
    AUTHORITY_LAWS,
    EPISTEMIC_TIERS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    LoveObservedKnownShadowEngine,
    SCHEMA,
)
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class LoveObservedKnownShadowEngineTests(unittest.TestCase):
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
        self.engine = LoveObservedKnownShadowEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def coord(node, value, observability, *, key="value", confidence=0.8):
        return {
            "node_key": node,
            "coordinate_key": key,
            "value": value,
            "live_value": value,
            "confidence": confidence,
            "observability": observability,
            "source_type": "explicit",
            "status": "active",
            "metadata": {"fixture": "love-epistemic"},
        }

    def snapshot(
        self,
        suffix,
        coordinates=None,
        *,
        relation_id=None,
        architecture="MSC-MUAC-0.3_R6",
        kind="live",
        immutable=False,
    ):
        return self.store.create_snapshot(
            relation_id=relation_id or self.relation_id,
            snapshot_kind=kind,
            as_of_time="2026-09-20T12:38:00-05:00",
            coordinates=coordinates or [],
            measurement_architecture=architecture,
            immutable=immutable,
            note="Love epistemic fixture " + suffix,
        )

    @staticmethod
    def evidence(
        evidence_id,
        tier,
        *,
        statement="",
        source_ref="fixture",
        source_type="explicit",
        counterpart_generated=False,
        metadata=None,
    ):
        return {
            "evidence_id": evidence_id,
            "epistemic_tier": tier,
            "statement": statement,
            "source_ref": source_ref,
            "source_type": source_type,
            "counterpart_generated": counterpart_generated,
            "event_time": "2026-09-20T12:30:00-05:00",
            "available_to_engine_at": "2026-09-20T12:31:00-05:00",
            "metadata": metadata or {"fixture": True},
        }

    def test_exact_known_observed_shadow_unknown_separation_is_preserved(self):
        snap = self.snapshot("all-tiers")
        records = [
            self.evidence("love-known", "known", statement="explicit source claim"),
            self.evidence("love-observed", "observed", statement="observed care"),
            self.evidence("love-shadow", "shadow", statement="shadow hypothesis"),
            self.evidence("love-unknown", "unknown", statement="unresolved"),
        ]
        before = self.store.state(self.relation_id)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snap["snapshot_id"],
            love_evidence=records,
        )
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "LOVE_EPISTEMIC_SEPARATION_RESOLVED",
        )
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertEqual(result["tier_counts"], {
            "known": 1,
            "observed": 1,
            "shadow": 1,
            "unknown": 1,
        })
        self.assertEqual(
            result["tier_records"]["known"][0]["evidence_id"],
            "love-known",
        )
        self.assertEqual(
            result["tier_records"]["observed"][0]["evidence_id"],
            "love-observed",
        )
        self.assertEqual(
            result["tier_records"]["shadow"][0]["evidence_id"],
            "love-shadow",
        )
        self.assertEqual(
            result["tier_records"]["unknown"][0]["evidence_id"],
            "love-unknown",
        )
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_empty_love_evidence_fails_closed_to_unknown(self):
        snap = self.snapshot("empty")
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snap["snapshot_id"],
            love_evidence=[],
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_LOVE_RELEVANT_EVIDENCE",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(sum(result["tier_counts"].values()), 0)

    def test_unknown_only_evidence_remains_unresolved(self):
        snap = self.snapshot("unknown-only")
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snap["snapshot_id"],
            love_evidence=[
                self.evidence("love-unknown", "unknown"),
            ],
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_LOVE_EPISTEMIC_TIER_UNRESOLVED",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(result["tier_counts"]["unknown"], 1)
        self.assertEqual(result["tier_counts"]["known"], 0)

    def test_high_confidence_shadow_is_not_promoted_to_observed_or_known(self):
        snap = self.snapshot("shadow")
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snap["snapshot_id"],
            love_evidence=[
                self.evidence(
                    "shadow-high-confidence",
                    "shadow",
                    metadata={"confidence": 0.999, "repeat_count": 50},
                ),
            ],
        )
        self.assertEqual(result["tier_counts"]["shadow"], 1)
        self.assertEqual(result["tier_counts"]["observed"], 0)
        self.assertEqual(result["tier_counts"]["known"], 0)
        self.assertFalse(
            result["source_manifest"]["projection"][
                "confidence_based_promotion_applied"
            ]
        )

    def test_repeated_observed_evidence_does_not_become_known(self):
        snap = self.snapshot("observed-repeat")
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snap["snapshot_id"],
            love_evidence=[
                self.evidence("observed-a", "observed"),
                self.evidence("observed-b", "observed"),
                self.evidence("observed-c", "observed"),
            ],
        )
        self.assertEqual(result["tier_counts"]["observed"], 3)
        self.assertEqual(result["tier_counts"]["known"], 0)
        self.assertFalse(
            result["source_manifest"]["projection"][
                "repetition_based_promotion_applied"
            ]
        )
        self.assertFalse(result["metadata"]["observed_is_treated_as_known"])

    def test_generic_snapshot_observability_does_not_manufacture_love_evidence(self):
        snap = self.snapshot(
            "generic-known",
            [
                self.coord("C", 95, "known"),
                self.coord("Aff", 92, "observed"),
            ],
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snap["snapshot_id"],
            love_evidence=[],
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_LOVE_RELEVANT_EVIDENCE",
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "generic_snapshot_observability_used_as_love_evidence"
            ]
        )
        self.assertEqual(result["tier_counts"]["known"], 0)
        self.assertEqual(result["tier_counts"]["observed"], 0)

    def test_exact_duplicate_evidence_id_is_deduplicated(self):
        snap = self.snapshot("evidence-dedupe")
        item = self.evidence("same-id", "observed")
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snap["snapshot_id"],
            love_evidence=[item, dict(item)],
        )
        self.assertEqual(result["tier_counts"]["observed"], 1)
        self.assertEqual(len(result["tier_records"]["observed"]), 1)

    def test_conflicting_duplicate_evidence_id_fails_closed(self):
        snap = self.snapshot("conflict")
        with self.assertRaisesRegex(ValueError, "conflicting duplicate evidence_id"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                snapshot_id=snap["snapshot_id"],
                love_evidence=[
                    self.evidence("same-id", "observed"),
                    self.evidence("same-id", "known"),
                ],
            )

    def test_invalid_epistemic_tier_is_rejected(self):
        snap = self.snapshot("bad-tier")
        with self.assertRaisesRegex(ValueError, "epistemic_tier"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                snapshot_id=snap["snapshot_id"],
                love_evidence=[
                    self.evidence("bad", "certain"),
                ],
            )

    def test_context_snapshot_cannot_cross_relation(self):
        other = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="Other",
        )
        snap = self.snapshot(
            "foreign",
            relation_id=other["relation_id"],
        )
        with self.assertRaisesRegex(ValueError, "snapshot does not belong"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                snapshot_id=snap["snapshot_id"],
                love_evidence=[],
            )

    def test_equivalent_evidence_set_deduplicates_after_verification(self):
        snap = self.snapshot("request-dedupe")
        a = self.evidence("a", "shadow")
        b = self.evidence("b", "observed")
        first = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snap["snapshot_id"],
            love_evidence=[a, b],
        )
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snap["snapshot_id"],
            love_evidence=[b, a],
        )
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        snap = self.snapshot("tamper")
        kwargs = {
            "relation_id": self.relation_id,
            "snapshot_id": snap["snapshot_id"],
            "love_evidence": [
                self.evidence("known", "known"),
                self.evidence("shadow", "shadow"),
            ],
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE love_observed_known_shadow_evaluations
                SET tier_counts_json='{"known":99,"observed":0,"shadow":0,"unknown":0}'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("tier_counts_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.engine.evaluate(**kwargs)

    def test_later_evidence_creates_new_receipt_and_preserves_prior_receipt(self):
        snap = self.snapshot("history")
        first = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snap["snapshot_id"],
            love_evidence=[
                self.evidence("shadow-a", "shadow"),
            ],
        )
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snap["snapshot_id"],
            love_evidence=[
                self.evidence("shadow-a", "shadow"),
                self.evidence("observed-b", "observed"),
            ],
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["tier_counts"]["shadow"], 1)
        self.assertEqual(second["tier_counts"]["observed"], 1)
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_authority_metadata_and_native_error_identity_are_stable(self):
        self.assertIn(PRIMARY_AUTHORITY_LAW, AUTHORITY_LAWS)
        self.assertEqual(
            EPISTEMIC_TIERS,
            ("known", "observed", "shadow", "unknown"),
        )
        snap = self.snapshot("metadata")
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snap["snapshot_id"],
            love_evidence=[self.evidence("known-a", "known")],
        )
        self.assertFalse(result["metadata"]["single_packet_establishes_love"])
        self.assertFalse(result["metadata"]["known_love_implies_reciprocity"])
        self.assertFalse(result["metadata"]["known_love_implies_exclusivity"])
        self.assertFalse(result["metadata"]["love_tier_implies_formal_selection"])
        self.assertFalse(result["metadata"]["love_tier_implies_consent"])
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                snapshot_id="",
                love_evidence=[],
            )


if __name__ == "__main__":
    unittest.main()
