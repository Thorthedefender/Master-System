import unittest

from services.relational.msc_declaration_revision_fixture import declaration_revision_fixture
from services.relational.msc_interaction_decoder import decode_packet, decode_interaction_observation
from services.ingest.msc_source_tier import (
    DECLARATION_REVISION_FIXTURE_ERROR, declaration_revision_fixture_provenance,
    require_offline_ui_telemetry,
)


class DeclarationRevisionFixtureTests(unittest.TestCase):
    def test_later_statement_is_separate(self):
        result = declaration_revision_fixture({"fixture_id": "unresolved_then_explicit_later"})
        self.assertEqual(result["earlier_classification"], "no_cause_unresolved")
        self.assertEqual(result["later_declaration"], "explicit_deferred_yes")
        self.assertEqual(result["earlier_classification_after"], "no_cause_unresolved")
        self.assertTrue(result["later_declaration_separate"])

    def test_later_statement_never_overrides_refusal(self):
        result = declaration_revision_fixture({"fixture_id": "refusal_then_new_statement"})
        self.assertEqual(result["earlier_classification_after"], "no_unwilling")
        self.assertFalse(result["refusal_overridden"])
        self.assertFalse(result["retrospective_consent_inferred"])

    def test_missing_later_statement_stays_unknown(self):
        result = declaration_revision_fixture({"fixture_id": "unresolved_without_statement"})
        self.assertEqual(result["later_declaration"], "unknown")
        self.assertEqual(result["earlier_classification_after"], "no_cause_unresolved")

    def test_later_refusal_preserved_separately(self):
        result = declaration_revision_fixture({"fixture_id": "deferment_then_refusal"})
        self.assertEqual(result["later_declaration"], "no_unwilling")
        self.assertEqual(result["earlier_classification_after"], "explicit_deferred_yes")

    def test_no_behavior_or_identity_inputs(self):
        for field in ("later_reinitiated", "modality_substituted", "delay", "text",
                      "person_id", "history", "source_ref", "observed_at"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                declaration_revision_fixture({"fixture_id": "refusal_then_new_statement",
                                              field: True})
        for value in ({}, None, [], {"fixture_id": "unknown"}, {"fixture_id": True}):
            with self.assertRaises(ValueError):
                declaration_revision_fixture(value)

    def test_no_mutation_or_authority(self):
        result = declaration_revision_fixture({"fixture_id": "refusal_then_new_statement"})
        self.assertTrue(result["synthetic_only"])
        for key in ("historical_source_mutated", "historical_classification_rewritten",
                    "refusal_overridden", "retrospective_consent_inferred",
                    "underlying_willingness_inferred", "permission_to_proceed",
                    "permission_to_retry", "real_observation", "identity_bound",
                    "source_authenticity_verified", "source_tier_promoted",
                    "live_runtime_eligible", "eligible_for_relational_evidence",
                    "moves_relational_state", "moves_wall_state",
                    "moves_gate_state", "moves_calibration_state"):
            self.assertFalse(result[key])

    def test_explicit_fixture_provenance_blocked(self):
        self.assertTrue(declaration_revision_fixture_provenance("declaration_revision_fixture"))
        self.assertTrue(declaration_revision_fixture_provenance(provenance={
            "metadata": {"schema": "MSC-DECLARATION-REVISION-FIXTURE-1.0"}}))
        self.assertFalse(declaration_revision_fixture_provenance(provenance={
            "text": "declaration revision fixture"}))
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, DECLARATION_REVISION_FIXTURE_ERROR):
                fn({"declaration_revision_fixture": {}})
        with self.assertRaisesRegex(ValueError, DECLARATION_REVISION_FIXTURE_ERROR):
            require_offline_ui_telemetry(provenance={"coverage": {
                "declaration_revision_fixture": {}}})


if __name__ == "__main__":
    unittest.main()
