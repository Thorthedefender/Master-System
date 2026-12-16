import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_conversation_meter import (
    SCHEMA,
    ConversationMeterEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_relational_runtime import (
    RelationalRuntimeController,
)


class ConversationMeterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.store = RelationalCalibrationStore(root / "relational.sqlite3")
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-counterpart",
            label="Learning Thor",
            actor="owner-admin",
        )
        self.runtime = RelationalRuntimeController(self.store)
        self.engine = ConversationMeterEngine(self.store)
        self.local_date = "2026-09-18"

    def tearDown(self):
        self.temp.cleanup()

    @property
    def relation_id(self):
        return self.relation["relation_id"]

    def event(self, *, day=None, key="one", actor="person-thor"):
        day = day or self.local_date
        return self.store.record_event(
            relation_id=self.relation_id,
            source_kind="chat",
            source_ref=f"fixture:{day}:{key}",
            source_revision_id=f"rev-{day}-{key}",
            evidence_unit_id=f"unit-{day}-{key}",
            event_time=f"{day}T09:00:00-05:00",
            available_to_engine_at=f"{day}T09:00:05-05:00",
            source_tier="tier1",
            modality="text",
            summary=f"fixture {key}",
            channel="dm",
            actor_person_id=actor,
            target_person_id="person-counterpart",
            actor="owner-admin",
        )

    def register(self, *, through_sequence=0, day=None, status="OPEN"):
        day = day or self.local_date
        return self.runtime._load_or_create_event_register(
            self.relation_id,
            day,
            run_id=f"test-run-{day}",
            source_horizon_sequence=through_sequence,
            day_status=status,
        )

    def evaluate(self, **overrides):
        args = {
            "relation_id": self.relation_id,
            "local_date": self.local_date,
            "run_context": "MORNING",
            "state_horizon": f"{self.local_date}T09:00:05-05:00",
            "note": "CAP-179 fixture",
            "actor": "owner-admin",
        }
        args.update(overrides)
        return self.engine.evaluate_current_day(**args)

    def test_open_day_without_current_day_activity_renders_open_empty(self):
        self.register()
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["status"], "OPEN_EMPTY")
        self.assertEqual(
            item["result_state"],
            "CONVERSATION_METER_OPEN_EMPTY",
        )
        self.assertEqual(item["meter_state"], "EMPTY")
        self.assertEqual(item["traffic_event_count"], 0)
        self.assertEqual(item["action_observation_count"], 0)
        self.assertEqual(item["result"]["day_status"], "OPEN")

    def test_first_current_day_packet_updates_meter_from_today_only(self):
        event = self.event()
        register = self.register(
            through_sequence=event["ingest_sequence"]
        )
        item = self.evaluate(run_context="INTRADAY")
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(item["traffic_event_count"], 1)
        self.assertEqual(
            item["result"]["current_day_event_ids"],
            [event["event_id"]],
        )
        self.assertEqual(
            item["event_register"]["event_register_id"],
            register["event_register_id"],
        )

    def test_action_sensor_observation_activates_current_day_meter(self):
        event = self.event()
        self.register(through_sequence=event["ingest_sequence"])
        self.store.record_action_observation(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            domain="conversation",
            observed_or_received="observed",
            confidence=0.9,
            actor_person_id="person-thor",
            target_person_id="person-counterpart",
            response_occurred=True,
            response_mode="reply",
            reciprocity_level=2,
            initiator=True,
            sustain=True,
            reinitiation=False,
            escalation=False,
            source_action_key="meter-action-1",
            metadata={"conversation_affordance": "OPEN"},
            actor="owner-admin",
        )
        item = self.evaluate(run_context="INTRADAY")
        self.assertEqual(item["status"], "ACTIVE")
        self.assertEqual(
            item["result_state"],
            "CONVERSATION_METER_CURRENT_DAY_ACTIVE",
        )
        result = item["result"]
        self.assertEqual(result["traffic_event_count"], 1)
        self.assertEqual(result["action_observation_count"], 1)
        self.assertEqual(result["response_observation_count"], 1)
        self.assertEqual(result["response_occurred_count"], 1)
        self.assertEqual(result["reciprocity_observation_count"], 1)
        self.assertEqual(result["initiation_observation_count"], 1)
        self.assertEqual(result["initiated_action_count"], 1)
        self.assertEqual(result["sustain_observation_count"], 1)
        self.assertEqual(result["sustained_action_count"], 1)
        self.assertEqual(result["escalation_observation_count"], 1)
        self.assertEqual(result["escalated_action_count"], 0)
        self.assertEqual(result["affordance_observation_count"], 1)
        self.assertEqual(
            result["affordance_observations"][0]["value"],
            "OPEN",
        )

    def test_prior_day_event_never_backfills_today_meter(self):
        prior = self.event(day="2026-09-17", key="prior")
        today = self.event(day=self.local_date, key="today")
        self.register(through_sequence=today["ingest_sequence"])
        item = self.evaluate(run_context="INTRADAY")
        ids = item["result"]["current_day_event_ids"]
        self.assertIn(today["event_id"], ids)
        self.assertNotIn(prior["event_id"], ids)
        self.assertTrue(item["result"]["today_scoped"])
        self.assertFalse(
            item["result"]["prior_day_backfill_performed"]
        )

    def test_prior_day_action_never_enters_today_meter(self):
        prior = self.event(day="2026-09-17", key="prior-action")
        self.store.record_action_observation(
            relation_id=self.relation_id,
            event_id=prior["event_id"],
            domain="conversation",
            observed_or_received="observed",
            confidence=0.8,
            initiator=True,
            sustain=True,
            source_action_key="prior-action",
            actor="owner-admin",
        )
        today = self.event(day=self.local_date, key="today-no-action")
        self.register(through_sequence=today["ingest_sequence"])
        item = self.evaluate(run_context="INTRADAY")
        self.assertEqual(item["action_observation_count"], 0)
        self.assertEqual(item["status"], "PARTIAL")

    def test_closed_empty_day_is_explicit_no_op_not_missing(self):
        self.register(status="CLOSED")
        item = self.evaluate(run_context="STATUS")
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(
            item["result_state"],
            "CONVERSATION_METER_CLOSED_EMPTY",
        )
        self.assertEqual(item["meter_state"], "EMPTY")

    def test_missing_register_is_unknown_not_fabricated_empty(self):
        item = self.evaluate()
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_CURRENT_DAY_EVENT_REGISTER",
        )
        self.assertEqual(item["meter_state"], "UNKNOWN")

    def test_missing_observations_are_not_negative_evidence(self):
        event = self.event()
        self.register(through_sequence=event["ingest_sequence"])
        item = self.evaluate(run_context="INTRADAY")
        self.assertFalse(
            item["result"]["missing_observation_treated_as_negative"]
        )
        self.assertEqual(
            item["result"]["reciprocity_observation_count"],
            0,
        )
        self.assertEqual(item["result"]["sustain_observation_count"], 0)

    def test_affordance_is_only_reported_when_action_source_supplies_it(self):
        event = self.event()
        self.register(through_sequence=event["ingest_sequence"])
        self.store.record_action_observation(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            domain="conversation",
            observed_or_received="observed",
            confidence=0.9,
            source_action_key="no-affordance",
            metadata={},
            actor="owner-admin",
        )
        item = self.evaluate(run_context="INTRADAY")
        self.assertEqual(
            item["result"]["affordance_observation_count"],
            0,
        )
        self.assertEqual(item["result"]["affordance_observations"], [])

    def test_meter_preserves_authority_firewalls(self):
        self.register()
        item = self.evaluate()
        for key in (
            "dashboard_output_is_evidence",
            "relationship_wall_mutated",
            "calibration_mutated",
            "gates_mutated",
            "consent_mutated",
            "hidden_state_inferred",
        ):
            self.assertFalse(item[key])
        self.assertFalse(item["result"]["meter_promoted_to_evidence"])
        self.assertFalse(item["result"]["raw_evidence_mutated"])
        self.assertFalse(item["result"]["automatic_behavior_executed"])

    def test_identical_current_day_state_deduplicates(self):
        self.register()
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(
            first["evaluation_id"],
            second["evaluation_id"],
        )

    def test_state_change_produces_new_meter_receipt(self):
        self.register()
        first = self.evaluate()
        event = self.event(key="later")
        self.runtime._load_or_create_event_register(
            self.relation_id,
            self.local_date,
            run_id="test-run-refresh",
            source_horizon_sequence=event["ingest_sequence"],
            day_status="OPEN",
        )
        second = self.evaluate(run_context="INTRADAY")
        self.assertNotEqual(
            first["evaluation_id"],
            second["evaluation_id"],
        )
        self.assertEqual(second["traffic_event_count"], 1)

    def test_readback_verification_detects_tamper(self):
        self.register()
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE conversation_meter_evaluations
                SET result_state='TAMPERED'
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            item["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "result_state_mismatch",
            verification["errors"],
        )

    def test_list_and_latest_are_date_scoped(self):
        self.register()
        first = self.evaluate()
        other_date = "2026-09-19"
        self.register(day=other_date)
        second = self.evaluate(
            local_date=other_date,
            run_context="MORNING",
            state_horizon=f"{other_date}T08:00:00-05:00",
        )
        self.assertEqual(
            self.engine.latest_evaluation(
                self.relation_id,
                local_date=self.local_date,
            )["evaluation_id"],
            first["evaluation_id"],
        )
        self.assertEqual(
            self.engine.latest_evaluation(
                self.relation_id,
                local_date=other_date,
            )["evaluation_id"],
            second["evaluation_id"],
        )
        self.assertEqual(
            len(
                self.engine.list_evaluations(
                    self.relation_id,
                    local_date=self.local_date,
                )
            ),
            1,
        )

    def test_run_context_is_bounded(self):
        self.register()
        with self.assertRaisesRegex(ValueError, "run_context"):
            self.evaluate(run_context="EOD")

    def test_local_date_requires_iso_date(self):
        with self.assertRaisesRegex(ValueError, "local_date"):
            self.evaluate(local_date="09/18/2026")

    def test_corrupt_register_with_prior_day_packet_is_rejected(self):
        self.register()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT event_register_id
                FROM relational_current_day_event_registers
                WHERE relation_id=? AND local_date=?
                """,
                (self.relation_id, self.local_date),
            ).fetchone()
            con.execute(
                """
                UPDATE relational_current_day_event_registers
                SET packet_cursor_sequence=1,packet_index_json=?
                WHERE event_register_id=?
                """,
                (
                    json.dumps(
                        [
                            {
                                "event_id": "bad-prior",
                                "ingest_sequence": 1,
                                "event_time": "2026-09-17T23:59:00-05:00",
                                "available_to_engine_at":
                                    "2026-09-18T00:00:00-05:00",
                            }
                        ]
                    ),
                    row["event_register_id"],
                ),
            )
        with self.assertRaisesRegex(
            ValueError,
            "prior/future-day packet",
        ):
            self.evaluate()


if __name__ == "__main__":
    unittest.main()
