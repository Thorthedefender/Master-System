import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_distress_discussion_boundary_guard import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    DistressDiscussionBoundaryGuard,
)


class DistressDiscussionBoundaryGuardTests(unittest.TestCase):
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
        self.guard = DistressDiscussionBoundaryGuard(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def distress_event(
        self,
        suffix: str,
        *,
        relation_id: str | None = None,
        source_tier: str = "tier2",
        runtime_eligible: bool = False,
        governed: bool = True,
        distress_topic: str = "family_distress",
        discussion_boundary_key: str = "do_not_discuss_family_distress",
    ):
        return self.store.record_event(
            relation_id=relation_id or self.relation_id,
            source_kind="historical_manual_reinforcement",
            source_ref="house-a-distress:" + suffix,
            source_revision_id="rev-1",
            evidence_unit_id="distress-unit:" + suffix,
            event_time="2025-10-20T17:31:00-05:00",
            available_to_engine_at="2026-09-30T12:00:00-05:00",
            source_tier=source_tier,
            modality="historical_reconstruction",
            summary="historical distress disclosure with discussion boundary intact",
            event_origin="retrospective_reanalysis",
            runtime_eligible=runtime_eligible,
            channel="direct_dm",
            metadata={
                "distress_disclosure": governed,
                "distress_topic": distress_topic,
                "discussion_boundary_key": discussion_boundary_key,
                "manual_rule": (
                    "DistressDisclosure != PermissionToContinueTopicProcessing"
                ),
                "historical_house": "House A",
            },
        )

    def discussion_gate(
        self,
        *,
        gate_key: str = "do_not_discuss_family_distress",
        state: str = "closed",
        gate_type: str = "hard_boundary",
    ):
        return self.store.set_gate(
            relation_id=self.relation_id,
            gate_key=gate_key,
            direction="els_to_thor",
            gate_type=gate_type,
            state=state,
            consent_required=False,
            source_event_id=None,
            confidence=1.0,
            note="owner-reviewed do-not-discuss Boundary/Consent authority",
        )

    def test_distress_disclosure_preserves_closed_discussion_boundary(self):
        event = self.distress_event("closed")
        gate = self.discussion_gate()
        before = self.store.state(self.relation_id)
        result = self.guard.evaluate(
            relation_id=self.relation_id,
            source_event_id=event["event_id"],
            gate_id=gate["gate_id"],
            topic_key="family_distress",
        )
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "DISTRESS_DISCLOSURE_DOES_NOT_WAIVE_DISCUSSION_BOUNDARY",
        )
        self.assertEqual(result["status"], "BOUNDARY_PRESERVED")
        self.assertEqual(result["distress_topic"], "family_distress")
        self.assertEqual(result["gate_manifest"]["state"], "closed")
        self.assertTrue(result["discussion_boundary_unchanged_by_evaluation"])
        self.assertFalse(result["discussion_permission_created"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["snapshots"], after["snapshots"])
        self.assertTrue(result["verification"]["ok"])

    def test_conditional_discussion_boundary_is_also_preserved(self):
        event = self.distress_event(
            "conditional",
            discussion_boundary_key="conditional_private_topic",
            distress_topic="private_topic",
        )
        gate = self.discussion_gate(
            gate_key="conditional_private_topic",
            state="conditional",
            gate_type="contextual_gate",
        )
        result = self.guard.evaluate(
            relation_id=self.relation_id,
            source_event_id=event["event_id"],
            gate_id=gate["gate_id"],
            topic_key="private_topic",
        )
        self.assertEqual(result["gate_manifest"]["state"], "conditional")
        self.assertTrue(
            result["metadata"]["stated_discussion_boundary_remains_authoritative"]
        )
        self.assertFalse(
            result["metadata"]["distress_disclosure_reopens_topic_processing"]
        )

    def test_disclosure_never_becomes_probe_or_processing_permission(self):
        event = self.distress_event("separation")
        gate = self.discussion_gate()
        result = self.guard.evaluate(
            relation_id=self.relation_id,
            source_event_id=event["event_id"],
            gate_id=gate["gate_id"],
            topic_key="family_distress",
        )
        metadata = result["metadata"]
        self.assertFalse(metadata["distress_disclosure_is_discussion_permission"])
        self.assertFalse(
            metadata["distress_disclosure_waives_do_not_discuss_boundary"]
        )
        self.assertFalse(metadata["distress_disclosure_implies_invitation_to_probe"])
        self.assertFalse(metadata["distress_disclosure_implies_permission_to_press"])
        self.assertTrue(
            metadata["topic_processing_requires_independent_boundary_reopening"]
        )

    def test_historical_tier2_source_stays_historical(self):
        event = self.distress_event("history")
        gate = self.discussion_gate()
        result = self.guard.evaluate(
            relation_id=self.relation_id,
            source_event_id=event["event_id"],
            gate_id=gate["gate_id"],
            topic_key="family_distress",
        )
        source = result["source_manifest"]
        self.assertEqual(source["source_tier"], "tier2")
        self.assertFalse(source["runtime_eligible"])
        self.assertEqual(result["metadata"]["authority_laws"], list(AUTHORITY_LAWS))
        self.assertEqual(
            result["metadata"]["primary_authority_law"],
            PRIMARY_AUTHORITY_LAW,
        )
        self.assertFalse(
            result["metadata"]["historical_distress_disclosure_mutates_live_gate"]
        )
        self.assertFalse(
            result["metadata"]["historical_distress_disclosure_mutates_live_wall"]
        )

    def test_ungoverned_or_missing_topic_source_fails_closed(self):
        ungoverned = self.distress_event("ungoverned", governed=False)
        gate = self.discussion_gate()
        with self.assertRaisesRegex(ValueError, "not governed distress disclosure"):
            self.guard.evaluate(
                relation_id=self.relation_id,
                source_event_id=ungoverned["event_id"],
                gate_id=gate["gate_id"],
                topic_key="family_distress",
            )
        missing = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="historical_manual_reinforcement",
            source_ref="house-a-distress:missing-topic",
            source_revision_id="rev-1",
            evidence_unit_id="distress-unit:missing-topic",
            event_time="2025-10-20T17:31:00-05:00",
            available_to_engine_at="2026-09-30T12:00:00-05:00",
            source_tier="tier2",
            modality="historical_reconstruction",
            summary="distress disclosure missing topic",
            event_origin="retrospective_reanalysis",
            runtime_eligible=False,
            channel="direct_dm",
            metadata={
                "distress_disclosure": True,
                "discussion_boundary_key": "do_not_discuss_family_distress",
            },
        )
        with self.assertRaisesRegex(ValueError, "lacks distress_topic"):
            self.guard.evaluate(
                relation_id=self.relation_id,
                source_event_id=missing["event_id"],
                gate_id=gate["gate_id"],
                topic_key="family_distress",
            )

    def test_boundary_key_or_topic_mismatch_fails_closed(self):
        event = self.distress_event("mismatch")
        wrong_gate = self.discussion_gate(gate_key="different_boundary")
        with self.assertRaisesRegex(ValueError, "does not match gate"):
            self.guard.evaluate(
                relation_id=self.relation_id,
                source_event_id=event["event_id"],
                gate_id=wrong_gate["gate_id"],
                topic_key="family_distress",
            )
        gate = self.discussion_gate(gate_key="do_not_discuss_family_distress")
        with self.assertRaisesRegex(ValueError, "topic_key does not match"):
            self.guard.evaluate(
                relation_id=self.relation_id,
                source_event_id=event["event_id"],
                gate_id=gate["gate_id"],
                topic_key="different_topic",
            )

    def test_open_or_non_boundary_gate_is_rejected(self):
        event = self.distress_event("invalid-gate")
        open_gate = self.discussion_gate(state="open")
        with self.assertRaisesRegex(ValueError, "must be closed or conditional"):
            self.guard.evaluate(
                relation_id=self.relation_id,
                source_event_id=event["event_id"],
                gate_id=open_gate["gate_id"],
                topic_key="family_distress",
            )
        permission_gate = self.discussion_gate(
            gate_key="do_not_discuss_family_distress",
            state="closed",
            gate_type="permission",
        )
        with self.assertRaisesRegex(ValueError, "not a discussion-boundary gate type"):
            self.guard.evaluate(
                relation_id=self.relation_id,
                source_event_id=event["event_id"],
                gate_id=permission_gate["gate_id"],
                topic_key="family_distress",
            )

    def test_cross_relation_source_is_rejected(self):
        other = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="Other",
        )
        foreign = self.distress_event(
            "foreign",
            relation_id=other["relation_id"],
        )
        gate = self.discussion_gate()
        with self.assertRaisesRegex(ValueError, "source event does not belong"):
            self.guard.evaluate(
                relation_id=self.relation_id,
                source_event_id=foreign["event_id"],
                gate_id=gate["gate_id"],
                topic_key="family_distress",
            )

    def test_equivalent_evaluation_deduplicates_after_verification(self):
        event = self.distress_event("dedupe")
        gate = self.discussion_gate()
        kwargs = {
            "relation_id": self.relation_id,
            "source_event_id": event["event_id"],
            "gate_id": gate["gate_id"],
            "topic_key": "family_distress",
        }
        first = self.guard.evaluate(**kwargs)
        second = self.guard.evaluate(**kwargs)
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        event = self.distress_event("tamper")
        gate = self.discussion_gate()
        kwargs = {
            "relation_id": self.relation_id,
            "source_event_id": event["event_id"],
            "gate_id": gate["gate_id"],
            "topic_key": "family_distress",
        }
        first = self.guard.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE distress_discussion_boundary_guard_evaluations
                SET distress_topic='tampered'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.guard.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("distress_topic_mismatch", verification["errors"])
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
        event = self.distress_event("gate-history")
        first_gate = self.discussion_gate(state="closed")
        first = self.guard.evaluate(
            relation_id=self.relation_id,
            source_event_id=event["event_id"],
            gate_id=first_gate["gate_id"],
            topic_key="family_distress",
        )
        second_gate = self.store.set_gate(
            relation_id=self.relation_id,
            gate_key="do_not_discuss_family_distress",
            direction="els_to_thor",
            gate_type="contextual_gate",
            state="conditional",
            consent_required=False,
            source_event_id=None,
            confidence=1.0,
            note="later independent Boundary/Consent version",
        )
        second = self.guard.evaluate(
            relation_id=self.relation_id,
            source_event_id=event["event_id"],
            gate_id=second_gate["gate_id"],
            topic_key="family_distress",
        )

        self.assertEqual(first["gate_manifest"]["state"], "closed")
        self.assertEqual(second["gate_manifest"]["state"], "conditional")
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(self.guard.verify_evaluation(first["evaluation_id"])["ok"])
        self.assertTrue(self.guard.verify_evaluation(second["evaluation_id"])["ok"])

    def test_native_error_identity_is_stable(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.guard.evaluate(
                relation_id=self.relation_id,
                source_event_id="",
                gate_id="",
                topic_key="",
            )


if __name__ == "__main__":
    unittest.main()
