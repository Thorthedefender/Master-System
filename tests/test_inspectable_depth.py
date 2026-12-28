import tempfile
import unittest
from pathlib import Path

from services.relational.msc_inspectable_depth import (
    AUTHORITY_LAWS,
    DEPTH_CLASS_ORDER,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    InspectableDepthEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class InspectableDepthEngineTests(unittest.TestCase):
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
        self.engine = InspectableDepthEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def event(
        event_id,
        *,
        domain="GI",
        horizon="current",
        depth_class=None,
        inspectable_depth=None,
        telemetry_present=True,
        observed_at=None,
        source_ref=None,
        source_tier="tier1",
        source_identity=None,
        metadata=None,
    ):
        item = {
            "event_id": event_id,
            "domain_key": domain,
            "horizon_kind": horizon,
            "source_ref": source_ref or ("fixture:" + event_id),
            "source_tier": source_tier,
            "source_identity": source_identity or ("source:" + event_id),
            "telemetry_present": telemetry_present,
            "observed_at": observed_at or "2026-09-17T16:18:00-05:00",
            "metadata": metadata or {},
        }
        if depth_class is not None:
            item["depth_class"] = depth_class
        if inspectable_depth is not None:
            item["inspectable_depth"] = inspectable_depth
        return item

    def evaluate(self, events, *, domain="GI", horizon="current"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            domain_key=domain,
            horizon_kind=horizon,
            domain_events=events,
        )

    def test_trace_diagnostic_is_deeper_than_live_and_floor(self):
        events = [
            self.event(
                "floor",
                depth_class="FLOOR",
                inspectable_depth="durable-baseline",
                observed_at="2026-09-17T10:00:00-05:00",
            ),
            self.event(
                "live",
                depth_class="LIVE_FLOW",
                inspectable_depth="current-live",
                observed_at="2026-09-17T11:00:00-05:00",
            ),
            self.event(
                "trace",
                depth_class="TRACE_DIAGNOSTIC",
                inspectable_depth="GI / Europe / relocation feasibility",
                observed_at="2026-09-17T12:00:00-05:00",
            ),
        ]
        before = self.store.state(self.relation_id)
        result = self.evaluate(events)
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["depth_class"], "TRACE_DIAGNOSTIC")
        self.assertEqual(
            result["inspectable_depth"],
            "GI / Europe / relocation feasibility",
        )
        self.assertEqual(result["result_state"], "INSPECTABLE_DEPTH_RESOLVED")
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_deep_telemetry_does_not_infer_selection_or_enactment(self):
        result = self.evaluate(
            [
                self.event(
                    "deep",
                    depth_class="TRACE_DIAGNOSTIC",
                    inspectable_depth={
                        "domain": "CH-adjacent",
                        "reach": "deep future integration telemetry",
                    },
                )
            ]
        )
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["selection_inferred_from_depth"])
        self.assertFalse(projection["enactment_inferred_from_depth"])
        self.assertFalse(projection["formal_selection_inferred_from_depth"])
        self.assertFalse(projection["consent_inferred_from_depth"])

    def test_high_information_volume_does_not_infer_positive_state(self):
        result = self.evaluate(
            [
                self.event(
                    "high-volume",
                    depth_class="TRACE_DIAGNOSTIC",
                    inspectable_depth="deep constraint/corrective telemetry",
                    metadata={
                        "information_volume": "HIGH",
                        "valence": "MIXED / NEGATIVE",
                    },
                )
            ]
        )
        projection = result["source_manifest"]["projection"]
        self.assertFalse(
            projection["positive_state_inferred_from_information_volume"]
        )
        self.assertFalse(projection["state_valence_inferred_from_depth"])

    def test_action_frontier_is_not_inferred_from_diagnostic_depth(self):
        result = self.evaluate(
            [
                self.event(
                    "diagnostic",
                    depth_class="TRACE_DIAGNOSTIC",
                    inspectable_depth="R-adjacent diagnostic reach",
                )
            ],
            domain="R",
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "action_frontier_inferred_from_depth"
            ]
        )
        self.assertFalse(
            result["source_manifest"]["projection"]["frontier_rewritten"]
        )

    def test_current_and_historical_depth_are_separate(self):
        events = [
            self.event(
                "historical",
                horizon="historical",
                depth_class="TRACE_DIAGNOSTIC",
                inspectable_depth="historical-deep",
                observed_at="2025-10-20T17:02:00-05:00",
            ),
            self.event(
                "current",
                horizon="current",
                depth_class="LIVE_FLOW",
                inspectable_depth="current-live",
                observed_at="2026-09-17T16:18:00-05:00",
            ),
        ]
        current = self.evaluate(events, horizon="current")
        historical = self.evaluate(events, horizon="historical")

        self.assertEqual(current["depth_class"], "LIVE_FLOW")
        self.assertEqual(current["inspectable_depth"], "current-live")
        self.assertEqual(historical["depth_class"], "TRACE_DIAGNOSTIC")
        self.assertEqual(historical["inspectable_depth"], "historical-deep")
        self.assertFalse(
            current["source_manifest"]["projection"][
                "historical_depth_promoted_to_current"
            ]
        )

    def test_empty_events_is_unknown(self):
        result = self.evaluate([])
        self.assertEqual(result["result_state"], "UNKNOWN_NO_DOMAIN_EVENTS")
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(result["inspectable_depth"])

    def test_telemetry_without_explicit_depth_is_unknown_not_shallow(self):
        result = self.evaluate(
            [
                self.event(
                    "traffic-no-depth",
                    telemetry_present=True,
                    metadata={"uncalibrated_traffic": True},
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_INSPECTABLE_DEPTH",
        )
        self.assertEqual(
            result["source_manifest"]["projection"]["telemetry_event_count"],
            1,
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "missing_event_interpreted_as_shallow"
            ]
        )

    def test_cross_domain_events_do_not_enter_target_depth(self):
        events = [
            self.event(
                "gi",
                domain="GI",
                depth_class="TRACE_DIAGNOSTIC",
                inspectable_depth="GI-deep",
            ),
            self.event(
                "ch",
                domain="CH",
                depth_class="LIVE_FLOW",
                inspectable_depth="CH-live",
            ),
        ]
        gi = self.evaluate(events, domain="GI")
        ch = self.evaluate(events, domain="CH")

        self.assertEqual(gi["depth_class"], "TRACE_DIAGNOSTIC")
        self.assertEqual(gi["inspectable_depth"], "GI-deep")
        self.assertEqual(ch["depth_class"], "LIVE_FLOW")
        self.assertEqual(ch["inspectable_depth"], "CH-live")

    def test_invalid_depth_class_rejects(self):
        bad = self.event(
            "bad-depth",
            depth_class="DEEPER_THAN_DEEP",
            inspectable_depth="x",
        )
        with self.assertRaisesRegex(ValueError, "depth_class must be"):
            self.evaluate([bad])

    def test_depth_class_requires_explicit_depth_value(self):
        bad = self.event(
            "class-no-value",
            depth_class="TRACE_DIAGNOSTIC",
        )
        with self.assertRaisesRegex(ValueError, "requires explicit inspectable_depth"):
            self.evaluate([bad])

    def test_depth_value_requires_explicit_depth_class(self):
        bad = self.event(
            "value-no-class",
            inspectable_depth="GI-deep",
        )
        with self.assertRaisesRegex(ValueError, "requires explicit depth_class"):
            self.evaluate([bad])

    def test_same_class_uses_latest_explicit_source_event(self):
        early = self.event(
            "early",
            depth_class="TRACE_DIAGNOSTIC",
            inspectable_depth="GI-adjacent",
            observed_at="2026-09-17T10:00:00-05:00",
        )
        later = self.event(
            "later",
            depth_class="TRACE_DIAGNOSTIC",
            inspectable_depth="GI / DC-adjacent / CH-adjacent",
            observed_at="2026-09-17T16:18:00-05:00",
        )
        result = self.evaluate([later, early])

        self.assertEqual(result["selected_event_id"], "later")
        self.assertEqual(
            result["inspectable_depth"],
            "GI / DC-adjacent / CH-adjacent",
        )

    def test_later_shallower_event_does_not_erase_deeper_inspectable_reach(self):
        deep = self.event(
            "deep",
            depth_class="TRACE_DIAGNOSTIC",
            inspectable_depth="GI-deep",
            observed_at="2026-09-17T10:00:00-05:00",
        )
        later_live = self.event(
            "later-live",
            depth_class="LIVE_FLOW",
            inspectable_depth="ordinary-live",
            observed_at="2026-09-17T18:00:00-05:00",
        )
        result = self.evaluate([deep, later_live])

        self.assertEqual(result["depth_class"], "TRACE_DIAGNOSTIC")
        self.assertEqual(result["selected_event_id"], "deep")

    def test_event_count_does_not_infer_depth(self):
        events = [
            self.event("a", metadata={"volume": "HIGH"}),
            self.event("b", metadata={"volume": "HIGH"}),
            self.event("c", metadata={"volume": "HIGH"}),
        ]
        result = self.evaluate(events)

        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_INSPECTABLE_DEPTH",
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "telemetry_count_inferred_as_depth"
            ]
        )

    def test_vapor_density_does_not_infer_depth(self):
        result = self.evaluate(
            [
                self.event(
                    "vapor",
                    metadata={
                        "vapor_density": "SATURATED_DIAGNOSTIC",
                        "vapor_presence": "STRONG YES",
                    },
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_INSPECTABLE_DEPTH",
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "vapor_density_inferred_as_depth"
            ]
        )

    def test_exact_duplicate_event_id_deduplicates(self):
        item = self.event(
            "dup",
            depth_class="LIVE_FLOW",
            inspectable_depth="live",
        )
        result = self.evaluate([item, dict(item)])

        self.assertEqual(len(result["domain_events"]), 1)
        self.assertEqual(result["target_event_count"], 1)

    def test_conflicting_duplicate_event_id_rejects(self):
        first = self.event(
            "dup-conflict",
            depth_class="LIVE_FLOW",
            inspectable_depth="live",
        )
        second = dict(first)
        second["inspectable_depth"] = "different"
        with self.assertRaisesRegex(ValueError, "conflicting duplicate event_id"):
            self.evaluate([first, second])

    def test_reordered_request_deduplicates_deterministically(self):
        shallow = self.event(
            "a",
            depth_class="LIVE_FLOW",
            inspectable_depth="live",
            observed_at="2026-09-17T10:00:00-05:00",
        )
        deep = self.event(
            "b",
            depth_class="TRACE_DIAGNOSTIC",
            inspectable_depth="deep",
            observed_at="2026-09-17T11:00:00-05:00",
        )
        first = self.evaluate([deep, shallow])
        second = self.evaluate([shallow, deep])

        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["selected_event_id"], "b")

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        events = [
            self.event(
                "tamper",
                depth_class="TRACE_DIAGNOSTIC",
                inspectable_depth="deep",
            )
        ]
        kwargs = {
            "relation_id": self.relation_id,
            "domain_key": "GI",
            "horizon_kind": "current",
            "domain_events": events,
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE inspectable_depth_evaluations
                SET depth_class='FLOOR'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("depth_class_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.engine.evaluate(**kwargs)

    def test_later_deeper_event_creates_new_receipt_preserving_prior(self):
        live = self.event(
            "live",
            depth_class="LIVE_FLOW",
            inspectable_depth="live",
            observed_at="2026-09-17T10:00:00-05:00",
        )
        first = self.evaluate([live])
        deep = self.event(
            "deep",
            depth_class="TRACE_DIAGNOSTIC",
            inspectable_depth="deep",
            observed_at="2026-09-17T16:18:00-05:00",
        )
        second = self.evaluate([live, deep])

        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["depth_class"], "LIVE_FLOW")
        self.assertEqual(second["depth_class"], "TRACE_DIAGNOSTIC")
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_authority_and_native_error_identity_are_stable(self):
        self.assertEqual(PRIMARY_AUTHORITY_LAW, "AUTH-006")
        self.assertEqual(
            DEPTH_CLASS_ORDER,
            {"FLOOR": 0, "LIVE_FLOW": 1, "TRACE_DIAGNOSTIC": 2},
        )
        self.assertIn("AUTH-009", AUTHORITY_LAWS)
        self.assertIn("AUTH-024", AUTHORITY_LAWS)
        self.assertIn("AUTH-025", AUTHORITY_LAWS)
        result = self.evaluate(
            [
                self.event(
                    "authority",
                    depth_class="TRACE_DIAGNOSTIC",
                    inspectable_depth="deep",
                )
            ]
        )
        self.assertFalse(
            result["metadata"]["diagnostic_depth_equals_consent"]
        )
        self.assertFalse(
            result["metadata"]["diagnostic_depth_equals_action_frontier"]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_selection"]
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                domain_key="",
                horizon_kind="current",
                domain_events=[],
            )


if __name__ == "__main__":
    unittest.main()
