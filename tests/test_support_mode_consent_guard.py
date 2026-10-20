import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_support_mode_consent_guard import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    SupportModeConsentGuard,
)


class SupportModeConsentGuardTests(unittest.TestCase):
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
        self.guard = SupportModeConsentGuard(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def support_event(
        self,
        suffix: str,
        *,
        relation_id: str | None = None,
        source_tier: str = "tier2",
        runtime_eligible: bool = False,
        governed: bool = True,
        support_mode: str = "nonverbal_snuggling_support",
        selection_scope: str = "co_regulation_support",
    ):
        return self.store.record_event(
            relation_id=relation_id or self.relation_id,
            source_kind="historical_manual_reinforcement",
            source_ref="house-a-support:" + suffix,
            source_revision_id="rev-1",
            evidence_unit_id="support-unit:" + suffix,
            event_time="2025-10-20T17:25:00-05:00",
            available_to_engine_at="2026-09-30T12:00:00-05:00",
            source_tier=source_tier,
            modality="historical_reconstruction",
            summary="historical voluntary selection of nonverbal support mode",
            event_origin="retrospective_reanalysis",
            runtime_eligible=runtime_eligible,
            channel="direct_dm",
            metadata={
                "support_mode_selection": governed,
                "selected_support_mode": support_mode,
                "selection_scope": selection_scope,
                "manual_rule": (
                    "SupportModeSelection != ConsentForFuturePhysicalAction"
                ),
                "historical_house": "House A",
            },
        )

    def physical_gate(
        self,
        *,
        gate_key: str = "sober_physical_affection",
        state: str = "conditional",
        gate_type: str = "contextual_gate",
        consent_required: bool = True,
    ):
        return self.store.set_gate(
            relation_id=self.relation_id,
            gate_key=gate_key,
            direction="els_to_thor",
            gate_type=gate_type,
            state=state,
            consent_required=consent_required,
            source_event_id=None,
            confidence=1.0,
            note="owner-reviewed Boundary/Consent authority",
        )

    def test_support_mode_selection_leaves_conditional_physical_gate_unchanged(self):
        event = self.support_event("conditional")
        gate = self.physical_gate()
        before = self.store.state(self.relation_id)
        result = self.guard.evaluate(
            relation_id=self.relation_id,
            source_event_id=event["event_id"],
            gate_id=gate["gate_id"],
            future_action_key="future_in_person_cuddle",
        )
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "SUPPORT_MODE_SELECTION_NOT_FUTURE_PHYSICAL_CONSENT",
        )
        self.assertEqual(result["status"], "GUARD_ENFORCED")
        self.assertEqual(result["support_mode"], "nonverbal_snuggling_support")
        self.assertEqual(result["gate_manifest"]["state"], "conditional")
        self.assertTrue(result["gate_manifest"]["consent_required"])
        self.assertTrue(result["gate_unchanged_by_evaluation"])
        self.assertFalse(result["consent_created"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["snapshots"], after["snapshots"])
        self.assertTrue(result["verification"]["ok"])

    def test_closed_and_open_gate_states_are_both_preserved(self):
        for index, state in enumerate(("closed", "open")):
            event = self.support_event("gate-state-" + state)
            gate = self.physical_gate(
                gate_key="physical_gate_" + state,
                state=state,
                gate_type="permission" if state == "open" else "hard_boundary",
            )
            result = self.guard.evaluate(
                relation_id=self.relation_id,
                source_event_id=event["event_id"],
                gate_id=gate["gate_id"],
                future_action_key="future_physical_action_" + str(index),
            )
            self.assertEqual(result["gate_manifest"]["state"], state)
            self.assertFalse(
                result["metadata"][
                    "support_mode_selection_opens_future_physical_gate"
                ]
            )
            self.assertFalse(
                result["metadata"][
                    "support_mode_selection_satisfies_future_physical_gate"
                ]
            )

    def test_historical_tier2_source_stays_historical_and_does_not_promote(self):
        event = self.support_event("history")
        gate = self.physical_gate(gate_key="historical_physical_gate")
        result = self.guard.evaluate(
            relation_id=self.relation_id,
            source_event_id=event["event_id"],
            gate_id=gate["gate_id"],
            future_action_key="later_physical_contact",
        )
        source = result["source_manifest"]

        self.assertEqual(source["source_tier"], "tier2")
        self.assertFalse(source["runtime_eligible"])
        self.assertEqual(
            result["metadata"]["authority_laws"],
            list(AUTHORITY_LAWS),
        )
        self.assertEqual(
            result["metadata"]["primary_authority_law"],
            PRIMARY_AUTHORITY_LAW,
        )
        self.assertFalse(
            result["metadata"]["historical_support_selection_mutates_live_gate"]
        )
        self.assertFalse(
            result["metadata"]["historical_support_selection_mutates_live_wall"]
        )
        self.assertTrue(
            result["metadata"][
                "future_physical_action_requires_independent_current_consent"
            ]
        )

    def test_support_selection_does_not_imply_sexual_or_blanket_permission(self):
        event = self.support_event("scope")
        gate = self.physical_gate(
            gate_key="specific_sexual_consent",
            state="unknown",
            gate_type="unknown",
        )
        result = self.guard.evaluate(
            relation_id=self.relation_id,
            source_event_id=event["event_id"],
            gate_id=gate["gate_id"],
            future_action_key="future_sexual_action",
        )
        self.assertFalse(
            result["metadata"]["support_mode_selection_implies_sexual_escalation"]
        )
        self.assertFalse(
            result["metadata"][
                "support_mode_selection_implies_blanket_physical_permission"
            ]
        )
        self.assertFalse(result["metadata"]["evaluator_creates_consent"])

    def test_ungoverned_or_wrong_scope_source_fails_closed(self):
        gate = self.physical_gate(gate_key="source_validation_gate")
        ungoverned = self.support_event("ungoverned", governed=False)
        wrong_scope = self.support_event(
            "wrong-scope",
            selection_scope="future_physical_permission",
        )
        with self.assertRaisesRegex(ValueError, "not governed support-mode selection"):
            self.guard.evaluate(
                relation_id=self.relation_id,
                source_event_id=ungoverned["event_id"],
                gate_id=gate["gate_id"],
                future_action_key="future_cuddle",
            )
        with self.assertRaisesRegex(ValueError, "scope must remain support-only"):
            self.guard.evaluate(
                relation_id=self.relation_id,
                source_event_id=wrong_scope["event_id"],
                gate_id=gate["gate_id"],
                future_action_key="future_cuddle",
            )

    def test_non_consent_gate_is_rejected(self):
        event = self.support_event("non-consent")
        gate = self.physical_gate(
            gate_key="non_consent_gate",
            consent_required=False,
        )
        with self.assertRaisesRegex(ValueError, "consent-required gate"):
            self.guard.evaluate(
                relation_id=self.relation_id,
                source_event_id=event["event_id"],
                gate_id=gate["gate_id"],
                future_action_key="future_physical_action",
            )

    def test_cross_relation_source_is_rejected(self):
        other = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="Other",
        )
        foreign = self.support_event(
            "foreign",
            relation_id=other["relation_id"],
        )
        gate = self.physical_gate(gate_key="cross_relation_gate")
        with self.assertRaisesRegex(ValueError, "source event does not belong"):
            self.guard.evaluate(
                relation_id=self.relation_id,
                source_event_id=foreign["event_id"],
                gate_id=gate["gate_id"],
                future_action_key="future_physical_action",
            )

    def test_equivalent_evaluation_deduplicates_after_verification(self):
        event = self.support_event("dedupe")
        gate = self.physical_gate(gate_key="dedupe_gate")
        kwargs = {
            "relation_id": self.relation_id,
            "source_event_id": event["event_id"],
            "gate_id": gate["gate_id"],
            "future_action_key": "future_physical_action",
        }
        first = self.guard.evaluate(**kwargs)
        second = self.guard.evaluate(**kwargs)
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        event = self.support_event("tamper")
        gate = self.physical_gate(gate_key="tamper_gate")
        kwargs = {
            "relation_id": self.relation_id,
            "source_event_id": event["event_id"],
            "gate_id": gate["gate_id"],
            "future_action_key": "future_physical_action",
        }
        first = self.guard.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE support_mode_consent_guard_evaluations
                SET support_mode='tampered'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.guard.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("support_mode_mismatch", verification["errors"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.guard.evaluate(**kwargs)

    def test_later_gate_version_does_not_rewrite_old_receipt(self):
        event = self.support_event("gate-history")
        first_gate = self.physical_gate(
            gate_key="versioned_physical_gate",
            state="conditional",
        )
        first = self.guard.evaluate(
            relation_id=self.relation_id,
            source_event_id=event["event_id"],
            gate_id=first_gate["gate_id"],
            future_action_key="future_physical_action",
        )
        second_gate = self.store.set_gate(
            relation_id=self.relation_id,
            gate_key="versioned_physical_gate",
            direction="els_to_thor",
            gate_type="permission",
            state="open",
            consent_required=True,
            source_event_id=None,
            confidence=1.0,
            note="later independent Boundary/Consent authority",
        )
        second = self.guard.evaluate(
            relation_id=self.relation_id,
            source_event_id=event["event_id"],
            gate_id=second_gate["gate_id"],
            future_action_key="future_physical_action",
        )

        self.assertEqual(first["gate_manifest"]["state"], "conditional")
        self.assertEqual(second["gate_manifest"]["state"], "open")
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(
            self.guard.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.guard.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_native_error_identity_is_stable(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.guard.evaluate(
                relation_id=self.relation_id,
                source_event_id="",
                gate_id="",
                future_action_key="",
            )


if __name__ == "__main__":
    unittest.main()
