import tempfile
import unittest
from pathlib import Path

from services.relational.msc_ordinary_life_integration import (
    ALLOWED_DOMAINS,
    AUTHORITY_LAWS,
    ERROR,
    SCHEMA,
    OrdinaryLifeIntegrationEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class OrdinaryLifeIntegrationEngineTests(unittest.TestCase):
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
        self.engine = OrdinaryLifeIntegrationEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def packet(
        self,
        suffix: str,
        *,
        domain_key="work",
        continuity=True,
        observed_at="2026-09-25T18:00:00Z",
        source_ref=None,
        source_tier="tier2",
        source_identity="C04/EOD",
    ):
        return {
            "packet_id": "ordinary-" + suffix,
            "domain_key": domain_key,
            "continuity_observed": continuity,
            "source_ref": source_ref or "C04/EOD:" + suffix,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "observed_at": observed_at,
        }

    def evaluate(self, packets=None, **overrides):
        payload = {
            "relation_id": self.relation_id,
            "horizon_kind": "CURRENT",
            "ordinary_life_packets": packets or [self.packet("work")],
        }
        payload.update(overrides)
        return self.engine.evaluate(**payload)

    def test_work_home_health_family_continuity_is_integration_evidence(self):
        packets = [
            self.packet("work", domain_key="work"),
            self.packet("home", domain_key="home"),
            self.packet("health", domain_key="health"),
            self.packet("family", domain_key="family"),
        ]
        result = self.evaluate(packets)
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "ORDINARY_LIFE_CONTINUITY_INTEGRATION_EVIDENCE",
        )
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertTrue(result["integration_evidence_eligible"])
        self.assertEqual(result["continuity_packet_count"], 4)
        self.assertEqual(
            result["domain_keys"],
            ["family", "health", "home", "work"],
        )
        self.assertTrue(result["verification"]["ok"])

    def test_money_and_schedule_are_source_supported_domains(self):
        result = self.evaluate(
            [
                self.packet("money", domain_key="money"),
                self.packet("schedule", domain_key="schedule"),
            ]
        )
        self.assertTrue(result["integration_evidence_eligible"])
        self.assertEqual(result["domain_keys"], ["money", "schedule"])

    def test_no_continuity_signal_is_not_negative_relationship_evidence(self):
        result = self.evaluate(
            [self.packet("work-no", continuity=False)]
        )
        self.assertEqual(
            result["result_state"],
            "ORDINARY_LIFE_PACKET_NO_CONTINUITY_SIGNAL",
        )
        self.assertFalse(result["integration_evidence_eligible"])
        self.assertEqual(result["continuity_packet_count"], 0)
        self.assertFalse(
            result["metadata"][
                "missing_continuity_is_negative_relationship_evidence"
            ]
        )

    def test_each_canonical_ordinary_life_domain_is_accepted(self):
        for domain in sorted(ALLOWED_DOMAINS):
            result = self.evaluate(
                [self.packet("domain-" + domain, domain_key=domain)]
            )
            self.assertEqual(result["domain_keys"], [domain])
            self.assertTrue(result["integration_evidence_eligible"])

    def test_home_life_and_schedules_aliases_normalize_with_source_native_preserved(self):
        result = self.evaluate(
            [
                self.packet("home-life", domain_key="home-life"),
                self.packet("schedules", domain_key="schedules"),
            ]
        )
        self.assertEqual(result["domain_keys"], ["home", "schedule"])
        by_id = {
            packet["packet_id"]: packet
            for packet in result["source_manifest"]
        }
        self.assertEqual(
            by_id["ordinary-home-life"]["domain_key_source_native"],
            "home-life",
        )
        self.assertEqual(
            by_id["ordinary-schedules"]["domain_key_source_native"],
            "schedules",
        )

    def test_unsupported_domain_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "domain_key must be one of"):
            self.evaluate(
                [self.packet("romance", domain_key="romance")]
            )

    def test_missing_packet_provenance_is_rejected(self):
        packet = self.packet("missing-provenance")
        packet["source_ref"] = ""
        with self.assertRaisesRegex(ValueError, "each packet requires"):
            self.evaluate([packet])

    def test_invalid_continuity_state_is_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(
                [self.packet("invalid", continuity="MAYBE")]
            )

    def test_empty_packet_array_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "non-empty array"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                horizon_kind="CURRENT",
                ordinary_life_packets=[],
            )

    def test_duplicate_packet_ids_are_rejected(self):
        first = self.packet("duplicate", domain_key="work")
        second = self.packet("duplicate", domain_key="health")
        with self.assertRaisesRegex(ValueError, "packet_id values must be unique"):
            self.evaluate([first, second])

    def test_explicit_boolean_forms_normalize_and_preserve_source_native(self):
        result = self.evaluate(
            [
                self.packet("yes", continuity="YES"),
                self.packet("one", continuity=1, domain_key="health"),
            ]
        )
        by_id = {
            packet["packet_id"]: packet
            for packet in result["source_manifest"]
        }
        self.assertTrue(by_id["ordinary-yes"]["continuity_observed"])
        self.assertEqual(
            by_id["ordinary-yes"]["continuity_observed_source_native"],
            "YES",
        )
        self.assertTrue(by_id["ordinary-one"]["continuity_observed"])
        self.assertEqual(
            by_id["ordinary-one"]["continuity_observed_source_native"],
            1,
        )

    def test_equivalent_evaluation_deduplicates_after_verification(self):
        packets = [self.packet("dedupe")]
        first = self.evaluate(packets)
        second = self.evaluate(packets)
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_changed_source_creates_new_receipt(self):
        first = self.evaluate([self.packet("source-change")])
        changed = self.packet(
            "source-change",
            source_ref="C04/EOD:source-change:corrected",
        )
        second = self.evaluate([changed])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_later_packet_set_creates_new_receipt_and_preserves_old(self):
        first_packet = self.packet("history-a", domain_key="work")
        first = self.evaluate([first_packet])
        second_packet = self.packet("history-b", domain_key="health")
        second = self.evaluate([first_packet, second_packet])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["packet_count"], 1)
        self.assertEqual(second["packet_count"], 2)
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_current_and_historical_horizons_are_separate(self):
        packets = [self.packet("horizon")]
        current = self.evaluate(packets, horizon_kind="CURRENT")
        historical = self.evaluate(packets, horizon_kind="HISTORICAL")
        self.assertNotEqual(current["evaluation_id"], historical["evaluation_id"])
        self.assertEqual(current["horizon_kind"], "CURRENT")
        self.assertEqual(historical["horizon_kind"], "HISTORICAL")
        self.assertFalse(
            historical["metadata"]["historical_signal_can_self_promote_current"]
        )

    def test_tamper_detection_blocks_deduplicated_readback(self):
        packets = [self.packet("tamper")]
        first = self.evaluate(packets)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE ordinary_life_integration_evaluations
                SET continuity_packet_count=9
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("continuity_packet_count_mismatch", verification["errors"])
        self.assertIn("source_manifest_sha256_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.evaluate(packets)

    def test_evaluation_does_not_mutate_relational_state(self):
        before = self.store.state(self.relation_id)
        self.evaluate(
            [
                self.packet("work-mutation", domain_key="work"),
                self.packet("family-mutation", domain_key="family"),
            ]
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])

    def test_romance_and_numeric_wall_inflation_firewalls_are_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["continuity_strengthens_romance_automatically"])
        self.assertFalse(metadata["integration_evidence_is_numeric_wall_delta"])
        self.assertFalse(
            metadata["integration_evidence_moves_r_or_s_automatically"]
        )
        self.assertFalse(metadata["evaluation_mutates_r_wall"])
        self.assertFalse(metadata["evaluation_mutates_s_wall"])
        self.assertEqual(metadata["authority_laws"], AUTHORITY_LAWS)

    def test_selection_enactment_consent_and_calibration_firewalls_are_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["integration_evidence_is_behavioral_selection"])
        self.assertFalse(metadata["integration_evidence_is_formal_selection"])
        self.assertFalse(metadata["integration_evidence_is_enactment"])
        self.assertFalse(metadata["integration_evidence_is_consent"])
        self.assertFalse(metadata["evaluation_mutates_behavioral_selection"])
        self.assertFalse(metadata["evaluation_mutates_formal_selection"])
        self.assertFalse(metadata["evaluation_mutates_enactment"])
        self.assertFalse(metadata["evaluation_mutates_gate_state"])
        self.assertFalse(metadata["evaluation_mutates_consent"])
        self.assertFalse(metadata["evaluation_mutates_calibration"])

    def test_future_family_child_and_social_circle_scopes_remain_separate(self):
        metadata = self.evaluate(
            [self.packet("family", domain_key="family")]
        )["metadata"]
        self.assertFalse(
            metadata["cap_142_targeted_family_child_bridge_implemented_here"]
        )
        self.assertFalse(
            metadata["cap_146_external_social_circle_integration_implemented_here"]
        )

    def test_list_filters_and_required_identity_validation(self):
        work = self.evaluate(
            [self.packet("list-work", domain_key="work")]
        )
        health = self.evaluate(
            [self.packet("list-health", domain_key="health")],
            horizon_kind="HISTORICAL",
        )
        current_work = self.engine.list_evaluations(
            self.relation_id,
            horizon_kind="CURRENT",
            domain_key="work",
        )
        historical_health = self.engine.list_evaluations(
            self.relation_id,
            horizon_kind="HISTORICAL",
            domain_key="health",
        )
        self.assertEqual(
            [row["evaluation_id"] for row in current_work],
            [work["evaluation_id"]],
        )
        self.assertEqual(
            [row["evaluation_id"] for row in historical_health],
            [health["evaluation_id"]],
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                horizon_kind="CURRENT",
                ordinary_life_packets=[self.packet("bad-relation")],
            )
        with self.assertRaisesRegex(ValueError, "CURRENT or HISTORICAL"):
            self.evaluate(horizon_kind="FUTURE")


if __name__ == "__main__":
    unittest.main()
