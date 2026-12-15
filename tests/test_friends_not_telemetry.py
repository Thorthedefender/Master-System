import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_friends_not_telemetry import (
    FriendsNotTelemetryGuardrailEngine,
    SCHEMA,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class FriendsNotTelemetryGuardrailTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-counterpart",
            label="Learning Thor",
        )
        self.engine = FriendsNotTelemetryGuardrailEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @property
    def relation_id(self):
        return self.relation["relation_id"]

    def event(self, *, suffix="1", event_kind="DISTRESS",
              telemetry_target="COUNTERPART_STATE",
              explicit_counterpart_report=False, distress_observed=True,
              support_need_observed=True, **overrides):
        item = {
            "event_id": "event-" + suffix,
            "third_party_person_id": "friend-a",
            "event_kind": event_kind,
            "telemetry_target": telemetry_target,
            "distress_observed": distress_observed,
            "support_need_observed": support_need_observed,
            "explicit_counterpart_report": explicit_counterpart_report,
            "counterpart_report_summary": (
                "Friend explicitly reported a counterpart statement."
                if explicit_counterpart_report else None
            ),
            "social_context_summary": "Friend needs support.",
            "source_ref": "conversation:C09:" + suffix,
            "source_tier": "tier1",
            "source_horizon": "2026-09-18T18:00:00-05:00",
            "observed_at": "2026-09-18T17:55:00-05:00",
        }
        item.update(overrides)
        return item

    def context(self, items=None, *, available=True):
        if not available:
            return {
                "source_available": False,
                "source_ref": "conversation:C09:missing",
                "source_horizon": "2026-09-18T18:00:00-05:00",
            }
        return {
            "source_available": True,
            "items": [] if items is None else items,
            "source_ref": "conversation:C09:social-context",
            "source_tier": "tier1",
            "source_horizon": "2026-09-18T18:00:00-05:00",
        }

    def evaluate(self, **overrides):
        args = {
            "relation_id": self.relation_id,
            "local_date": "2026-09-18",
            "run_context": "SUPPORT_EPISODE",
            "state_horizon": "2026-09-18T18:00:00-05:00",
            "social_context": self.context([self.event()]),
            "actor": "owner-admin",
        }
        args.update(overrides)
        return self.engine.evaluate(**args)

    def test_friend_distress_cannot_be_counterpart_telemetry(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["status"], "BLOCKED_REDUCTION")
        self.assertEqual(
            item["result_state"],
            "FRIENDS_NOT_TELEMETRY_GUARDRAIL_APPLIED",
        )
        self.assertEqual(item["blocked_reduction_count"], 1)
        self.assertFalse(
            item["result"]["event_dispositions"][0][
                "friend_need_converted_to_counterpart_telemetry"
            ]
        )

    def test_support_need_cannot_be_relationship_telemetry(self):
        item = self.evaluate(
            social_context=self.context([
                self.event(
                    event_kind="SUPPORT_NEED",
                    telemetry_target="COUNTERPART_RELATIONSHIP",
                    distress_observed=False,
                )
            ])
        )
        self.assertEqual(item["status"], "BLOCKED_REDUCTION")

    def test_thor_functioning_use_is_allowed(self):
        item = self.evaluate(
            run_context="THOR_GROWTH_REVIEW",
            social_context=self.context([
                self.event(
                    telemetry_target="THOR_FUNCTIONING",
                    distress_observed=False,
                    support_need_observed=True,
                )
            ])
        )
        self.assertEqual(item["status"], "ALLOWED_THOR_CONTEXT")
        self.assertEqual(item["thor_functioning_count"], 1)

    def test_ordinary_friend_context_is_preserved(self):
        item = self.evaluate(
            social_context=self.context([
                self.event(
                    event_kind="ORDINARY_SOCIAL",
                    telemetry_target="NONE",
                    distress_observed=False,
                    support_need_observed=False,
                )
            ])
        )
        self.assertEqual(item["status"], "PRESERVED")

    def test_explicit_counterpart_report_is_preserved_separately(self):
        item = self.evaluate(
            social_context=self.context([
                self.event(
                    event_kind="DIRECT_REPORT_ABOUT_COUNTERPART",
                    telemetry_target="COUNTERPART_STATE",
                    explicit_counterpart_report=True,
                    distress_observed=False,
                    support_need_observed=False,
                )
            ])
        )
        self.assertEqual(item["status"], "GUARDED")
        disp = item["result"]["event_dispositions"][0]
        self.assertTrue(disp["explicit_third_party_report_preserved"])
        self.assertEqual(
            disp["third_party_report_evidence_class"],
            "third_party_reported",
        )
        self.assertFalse(disp["counterpart_hidden_state_inferred"])

    def test_mixed_friend_need_and_direct_report_separates_both(self):
        item = self.evaluate(
            social_context=self.context([
                self.event(
                    event_kind="MIXED",
                    telemetry_target="COUNTERPART_STATE",
                    explicit_counterpart_report=True,
                )
            ])
        )
        self.assertEqual(item["status"], "BLOCKED_REDUCTION")
        disp = item["result"]["event_dispositions"][0]
        self.assertTrue(disp["explicit_third_party_report_preserved"])
        self.assertTrue(disp["telemetry_reduction_blocked"])

    def test_missing_source_is_unknown(self):
        item = self.evaluate(social_context=self.context(available=False))
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(item["result_state"], "UNKNOWN_NO_SOCIAL_CONTEXT")

    def test_known_empty_source_is_noop(self):
        item = self.evaluate(social_context=self.context([]))
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(
            item["result_state"],
            "FRIENDS_NOT_TELEMETRY_NO_SOCIAL_EVENT",
        )

    def test_direct_report_kind_requires_explicit_report_flag(self):
        with self.assertRaises(ValueError):
            self.evaluate(
                social_context=self.context([
                    self.event(
                        event_kind="DIRECT_REPORT_ABOUT_COUNTERPART",
                        explicit_counterpart_report=False,
                    )
                ])
            )

    def test_invalid_target_kind_and_source_tier_are_rejected(self):
        with self.assertRaises(ValueError):
            self.evaluate(
                social_context=self.context([
                    self.event(telemetry_target="MAYBE")
                ])
            )
        with self.assertRaises(ValueError):
            self.evaluate(
                social_context=self.context([
                    self.event(source_tier="tier9")
                ])
            )

    def test_duplicate_event_ids_are_rejected(self):
        with self.assertRaises(ValueError):
            self.evaluate(
                social_context=self.context([
                    self.event(suffix="same"),
                    self.event(suffix="same"),
                ])
            )

    def test_invalid_context_and_date_are_rejected(self):
        with self.assertRaises(ValueError):
            self.evaluate(run_context="MORNING")
        with self.assertRaises(ValueError):
            self.evaluate(local_date="09/18/2026")

    def test_equivalent_request_deduplicates(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["deduplicated"])

    def test_changed_social_context_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            social_context=self.context([
                self.event(
                    suffix="2",
                    telemetry_target="THOR_FUNCTIONING",
                )
            ])
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_local_date_filtering(self):
        first = self.evaluate(local_date="2026-09-18")
        second = self.evaluate(
            local_date="2026-09-19",
            state_horizon="2026-09-19T18:00:00-05:00",
        )
        rows = self.engine.list_evaluations(
            self.relation_id,
            local_date="2026-09-18",
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["evaluation_id"], first["evaluation_id"])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_authority_firewalls_are_explicit(self):
        item = self.evaluate()
        for key in (
            "third_party_hidden_state_inferred",
            "relationship_state_mutated",
            "counterpart_state_mutated",
            "raw_evidence_mutated",
            "calibration_mutated",
            "gates_mutated",
            "consent_mutated",
            "automatic_behavior_executed",
        ):
            self.assertFalse(item["result"][key])

    def test_metadata_preserves_cap146_and_thor_foundations(self):
        item = self.evaluate()
        self.assertEqual(item["metadata"]["foundation_transactions"], [12, 160])
        self.assertFalse(item["metadata"]["third_party_is_telemetry_device"])

    def test_readback_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            result = dict(item["result"])
            result["third_party_hidden_state_inferred"] = True
            con.execute(
                """
                UPDATE friends_not_telemetry_evaluations
                SET result_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(result), item["evaluation_id"]),
            )
        verify = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verify["ok"])
        self.assertIn("RESULT_MISMATCH", verify["errors"])
        self.assertIn("THIRD_PARTY_HIDDEN_STATE_FIREWALL", verify["errors"])


if __name__ == "__main__":
    unittest.main()
