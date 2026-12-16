import json
import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_uncertainty_preservation import (
    SCHEMA,
    UncertaintyPreservationStore,
)


class UncertaintyPreservationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = UncertaintyPreservationStore(
            Path(self.temp.name) / "decision-evidence.sqlite3"
        )

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def packet(
        *,
        source_id="source-1",
        scope="TARGET",
        direction="AMBIGUOUS",
        source_ref="conversation:C09:ambiguous",
        source_tier="tier1",
        observed_at="2026-09-18T20:00:00-05:00",
        summary="Evidence does not resolve the target direction.",
    ):
        return {
            "source_id": source_id,
            "evidence_scope": scope,
            "direction": direction,
            "claim_summary": summary,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "observed_at": observed_at,
        }

    @staticmethod
    def coverage(
        state="COMPLETE",
        *,
        available=True,
        gaps=None,
        source_ref="conversation:C14:coverage",
        source_horizon="2026-09-18T20:05:00-05:00",
    ):
        return {
            "source_available": available,
            "coverage_state": state,
            "known_gaps": gaps or [],
            "source_ref": source_ref,
            "source_horizon": source_horizon,
        }

    def evaluate(self, **overrides):
        args = {
            "subject_key": "counterpart-current-state",
            "target_scope": "COUNTERPART_STATE",
            "state_horizon": "2026-09-18T20:05:00-05:00",
            "source_packets": [self.packet()],
            "coverage": self.coverage(),
            "note": "CAP-186 fixture",
        }
        args.update(overrides)
        return self.store.evaluate(**args)

    def test_ambiguous_evidence_preserves_uncertainty(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(
            item["result_state"],
            "UNCERTAINTY_PRESERVED_AMBIGUOUS_EVIDENCE",
        )
        self.assertEqual(item["status"], "UNCERTAINTY_PRESERVED")
        self.assertEqual(item["result"]["directional_support"], "UNKNOWN")
        self.assertTrue(item["result"]["uncertainty_preserved"])

    def test_ambiguity_does_not_manufacture_hope_or_hopelessness(self):
        result = self.evaluate()["result"]
        self.assertFalse(result["manufactured_hope"])
        self.assertFalse(result["manufactured_hopelessness"])

    def test_partial_coverage_is_not_negative_evidence(self):
        item = self.evaluate(
            source_packets=[
                self.packet(direction="NEGATIVE")
            ],
            coverage=self.coverage(
                "PARTIAL",
                gaps=["Direct counterpart behavior is unsampled."],
            ),
        )
        self.assertEqual(
            item["result_state"],
            "UNCERTAINTY_PRESERVED_INCOMPLETE_COVERAGE",
        )
        self.assertEqual(item["result"]["directional_support"], "UNKNOWN")
        self.assertFalse(item["result"]["missing_treated_as_negative"])

    def test_censored_coverage_preserves_uncertainty(self):
        item = self.evaluate(
            source_packets=[self.packet(direction="POSITIVE")],
            coverage=self.coverage("CENSORED"),
        )
        self.assertEqual(
            item["result_state"],
            "UNCERTAINTY_PRESERVED_INCOMPLETE_COVERAGE",
        )

    def test_unsampled_coverage_preserves_uncertainty(self):
        item = self.evaluate(
            source_packets=[self.packet(direction="NEGATIVE")],
            coverage=self.coverage("UNSAMPLED"),
        )
        self.assertEqual(item["status"], "UNCERTAINTY_PRESERVED")

    def test_missing_source_is_unknown_not_negative(self):
        item = self.evaluate(
            source_packets=[],
            coverage=self.coverage(
                "UNKNOWN",
                available=False,
                source_ref=None,
                source_horizon=None,
            ),
        )
        self.assertEqual(
            item["result_state"],
            "UNCERTAINTY_PRESERVED_NO_SOURCE",
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")

    def test_known_complete_but_empty_packets_stays_unknown(self):
        item = self.evaluate(source_packets=[])
        self.assertEqual(
            item["result_state"],
            "UNCERTAINTY_PRESERVED_NO_SOURCE_PACKETS",
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")

    def test_thor_hope_does_not_move_counterpart_state_pat061(self):
        item = self.evaluate(
            source_packets=[
                self.packet(
                    scope="THOR_STATE",
                    direction="POSITIVE",
                    summary="Thor reports hope.",
                )
            ]
        )
        self.assertEqual(
            item["result_state"],
            "UNCERTAINTY_PRESERVED_SCOPE_MISMATCH",
        )
        self.assertEqual(item["thor_state_source_count"], 1)
        self.assertFalse(
            item["result"]["thor_state_promoted_to_counterpart_evidence"]
        )

    def test_thor_anxiety_does_not_become_negative_counterpart_state(self):
        item = self.evaluate(
            source_packets=[
                self.packet(
                    scope="THOR_STATE",
                    direction="NEGATIVE",
                    summary="Thor reports anxiety.",
                )
            ]
        )
        self.assertEqual(item["result"]["directional_support"], "UNKNOWN")

    def test_context_only_does_not_become_target_evidence(self):
        item = self.evaluate(
            source_packets=[
                self.packet(
                    scope="CONTEXT",
                    direction="POSITIVE",
                    summary="Context is favorable but not target evidence.",
                )
            ]
        )
        self.assertEqual(
            item["result_state"],
            "UNCERTAINTY_PRESERVED_SCOPE_MISMATCH",
        )
        self.assertEqual(item["contextual_source_count"], 1)
        self.assertFalse(item["result"]["context_promoted_to_target_evidence"])

    def test_target_positive_support_requires_complete_coverage(self):
        item = self.evaluate(
            source_packets=[self.packet(direction="POSITIVE")]
        )
        self.assertEqual(item["result_state"], "TARGET_SCOPED_POSITIVE_SUPPORT")
        self.assertEqual(item["status"], "DIRECTIONALLY_SUPPORTED")
        self.assertEqual(item["result"]["directional_support"], "POSITIVE")
        self.assertFalse(item["result"]["uncertainty_preserved"])

    def test_target_negative_support_requires_complete_coverage(self):
        item = self.evaluate(
            source_packets=[self.packet(direction="NEGATIVE")]
        )
        self.assertEqual(item["result_state"], "TARGET_SCOPED_NEGATIVE_SUPPORT")
        self.assertEqual(item["result"]["directional_support"], "NEGATIVE")

    def test_positive_and_negative_target_support_preserves_conflict(self):
        item = self.evaluate(
            source_packets=[
                self.packet(
                    source_id="positive",
                    direction="POSITIVE",
                    observed_at="2026-09-18T19:55:00-05:00",
                ),
                self.packet(
                    source_id="negative",
                    direction="NEGATIVE",
                    observed_at="2026-09-18T20:00:00-05:00",
                ),
            ]
        )
        self.assertEqual(
            item["result_state"],
            "UNCERTAINTY_PRESERVED_CONFLICTING_EVIDENCE",
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertGreaterEqual(item["conflict_count"], 1)

    def test_explicit_conflicting_packet_preserves_conflict(self):
        item = self.evaluate(
            source_packets=[self.packet(direction="CONFLICTING")]
        )
        self.assertEqual(
            item["result_state"],
            "UNCERTAINTY_PRESERVED_CONFLICTING_EVIDENCE",
        )

    def test_neutral_target_evidence_does_not_force_direction(self):
        item = self.evaluate(
            source_packets=[self.packet(direction="NEUTRAL")]
        )
        self.assertEqual(
            item["result_state"],
            "UNCERTAINTY_PRESERVED_NO_DIRECTIONAL_SUPPORT",
        )
        self.assertTrue(item["result"]["uncertainty_preserved"])

    def test_complete_coverage_cannot_be_unavailable(self):
        with self.assertRaises(ValueError):
            self.evaluate(
                coverage=self.coverage(
                    "COMPLETE",
                    available=False,
                    source_ref=None,
                    source_horizon=None,
                )
            )

    def test_invalid_scope_direction_and_tier_are_rejected(self):
        with self.assertRaises(ValueError):
            self.evaluate(source_packets=[self.packet(scope="MAYBE")])
        with self.assertRaises(ValueError):
            self.evaluate(source_packets=[self.packet(direction="MAYBE")])
        with self.assertRaises(ValueError):
            self.evaluate(source_packets=[self.packet(source_tier="tier9")])

    def test_conflicting_duplicate_source_id_is_rejected(self):
        first = self.packet(source_id="dup", direction="POSITIVE")
        second = self.packet(source_id="dup", direction="NEGATIVE")
        with self.assertRaises(ValueError):
            self.evaluate(source_packets=[first, second])

    def test_exact_duplicate_source_collapses_within_request(self):
        packet = self.packet(source_id="same", direction="POSITIVE")
        item = self.evaluate(source_packets=[packet, dict(packet)])
        self.assertEqual(item["source_count"], 1)

    def test_equivalent_evaluation_deduplicates(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["deduplicated"])
        self.assertTrue(second["verification"]["ok"])

    def test_changed_coverage_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            coverage=self.coverage(
                "PARTIAL",
                gaps=["Missing direct observation."],
            )
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_subject_and_target_filters(self):
        first = self.evaluate()
        self.evaluate(
            subject_key="decision-candidate-a",
            target_scope="DECISION_CANDIDATE",
        )
        rows = self.store.list_evaluations(
            subject_key="counterpart-current-state",
            target_scope="COUNTERPART_STATE",
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["evaluation_id"], first["evaluation_id"])

    def test_authority_firewalls_are_explicit(self):
        result = self.evaluate()["result"]
        for key in (
            "relationship_state_mutated",
            "counterpart_state_mutated",
            "raw_evidence_mutated",
            "calibration_mutated",
            "gates_mutated",
            "consent_mutated",
            "automatic_behavior_executed",
        ):
            self.assertFalse(result[key])

    def test_metadata_preserves_authority_laws(self):
        metadata = self.evaluate()["metadata"]
        self.assertIn("AUTH-015", metadata["source_evidence"])
        self.assertIn("AUTH-027", metadata["source_evidence"])
        self.assertIn("AUTH-038", metadata["source_evidence"])
        self.assertFalse(metadata["missing_becomes_negative"])

    def test_readback_tamper_is_detected(self):
        item = self.evaluate()
        with self.store._connect() as con:
            result = dict(item["result"])
            result["manufactured_hope"] = True
            con.execute(
                """
                UPDATE uncertainty_preservation_evaluations
                SET result_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(result), item["evaluation_id"]),
            )
        verification = self.store.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("RESULT_MISMATCH", verification["errors"])
        self.assertIn("MANUFACTURED_HOPE_FIREWALL", verification["errors"])


if __name__ == "__main__":
    unittest.main()
