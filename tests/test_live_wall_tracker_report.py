"""CAP-230 Live Wall Tracker / REP-017 source-bounded report regression."""
import unittest
from pathlib import Path

from services.relational.msc_live_wall_tracker_report import (
    SCHEMA, SOURCE_FIELDS, REPORT_OBLIGATIONS, build_live_wall_tracker_report,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class LiveWallTrackerReportTests(unittest.TestCase):
    def state(self, **overrides):
        data = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        data.update(overrides)
        return data

    def report(self, **overrides):
        return build_live_wall_tracker_report(
            relation_id="relation-1", relational_state=self.state(**overrides),
        )

    def test_report_identity_and_source_slots(self):
        x = self.report()
        self.assertEqual(x["schema"], SCHEMA)
        self.assertEqual(x["source_capability"], "CAP-230")
        self.assertEqual(x["audit_unit"], "LT-AUDIT-MIG-230")
        self.assertEqual(x["report_id"], "REP-017")
        self.assertEqual([s["field_id"] for s in x["slots"]], list(SOURCE_FIELDS))
        self.assertEqual(x["slot_count"], 5)

    def test_all_six_required_report_obligations_explicitly_unknown(self):
        x = self.report(relationship_wall={"status": "LIVE"})
        self.assertEqual([s["field_id"] for s in x["report_obligations"]], list(REPORT_OBLIGATIONS))
        self.assertEqual(x["report_obligation_count"], 6)
        self.assertTrue(all(s["status"] == "UNKNOWN" for s in x["report_obligations"]))
        self.assertTrue(all(s["verified"] is False for s in x["report_obligations"]))

    def test_unbound_catalog_no_op_and_no_source_data(self):
        x = build_live_wall_tracker_report()
        self.assertEqual(x["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertEqual(x["status"], "NO_OP")
        self.assertEqual(x["slot_status_counts"]["NO_OP"], 5)
        self.assertFalse(x["full_run_passed"])

    def test_missing_sources_are_unknown_not_an_empty_live_wall(self):
        x = self.report()
        self.assertEqual(x["status"], "UNKNOWN")
        self.assertEqual(x["slot_status_counts"]["UNKNOWN"], 5)
        self.assertFalse(x["live_wall_currentness_verified"])

    def test_empty_sources_are_no_op_slots_without_completed_report(self):
        x = self.report(relationship_wall={}, snapshots=[], events=[],
                        data_horizons={}, current_heads={})
        self.assertEqual(x["status"], "UNKNOWN")
        self.assertEqual(x["slot_status_counts"]["NO_OP"], 5)
        self.assertFalse(x["actual_packet_horizon_verified"])

    def test_scoped_inventory_is_only_partial_availability(self):
        x = self.report(relationship_wall={"as_of": "claimed"},
                        snapshots=[{"relation_id": "relation-1"}],
                        events=[{"relation_id": "relation-1"}])
        self.assertEqual(x["status"], "PARTIAL")
        self.assertEqual(x["slot_status_counts"]["PARTIAL"], 3)
        self.assertFalse(x["chronology_verified"])
        self.assertFalse(x["decoder_verified"])
        self.assertFalse(x["delta_or_hold_verified"])
        self.assertFalse(x["confidence_verified"])

    def test_missing_event_relation_identifier_follows_verified_envelope(self):
        x = self.report(events=[{"event_id": "source-event"}])
        self.assertEqual(x["slots"][2]["record_count"], 1)
        self.assertFalse(x["packet_inventory_complete"])

    def test_event_count_is_not_exact_horizon_or_packet_chronology(self):
        x = self.report(events=[{"relation_id": "relation-1"} for _ in range(3)])
        slot = x["slots"][2]
        self.assertEqual(slot["record_count"], 3)
        self.assertEqual(slot["record_count_kind"], "INVENTORY_ROWS")
        self.assertFalse(x["actual_packet_horizon_verified"])

    def test_head_presence_does_not_certify_live_wall_currentness(self):
        x = self.report(current_heads={"current_live_wall_head": "claimed"})
        self.assertEqual(x["slots"][4]["status"], "PARTIAL")
        self.assertFalse(x["live_vs_formal_separation_verified"])
        self.assertFalse(x["live_wall_currentness_verified"])

    def test_no_historical_snapshot_promoted_to_live(self):
        x = self.report(snapshots=[{"relation_id": "relation-1", "kind": "FORMAL_EOD"}])
        self.assertFalse(x["live_wall_currentness_verified"])
        self.assertFalse(x["live_vs_formal_separation_verified"])
        self.assertFalse(x["authority"]["mutates_formal_or_historical_wall"])

    def test_sensitive_values_and_ids_are_redacted(self):
        private = "sensitive-packet-payload"
        x = self.report(events=[{"relation_id": "relation-1", "body": private}],
                        relationship_wall={"raw": private})
        self.assertNotIn(private, str(x))
        self.assertTrue(all(s["value"] is None for s in x["slots"]))
        self.assertTrue(all(s["promoted_to_evidence"] is False for s in x["slots"]))

    def test_rejects_invalid_source_types(self):
        for field, bad in (("relationship_wall", []), ("snapshots", {}),
                           ("events", "packet"), ("data_horizons", []),
                           ("current_heads", 1)):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "invalid source type"):
                self.report(**{field: bad})

    def test_rejects_mixed_relations_and_unscoped_snapshots(self):
        for field, value in (
            ("relationship_wall", {"relation_id": "relation-2"}),
            ("snapshots", [{"relation_id": "relation-2"}]),
            ("snapshots", [{}]),
            ("events", [{"relation_id": "relation-2"}]),
            ("data_horizons", {"relation_id": "relation-2"}),
            ("current_heads", {"relation_id": "relation-2"}),
        ):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "cross-relation"):
                self.report(**{field: value})

    def test_rejects_malformed_event_records(self):
        with self.assertRaises(ValueError):
            self.report(events=["bare packet"])

    def test_single_verified_relation_required(self):
        with self.assertRaises(ValueError):
            self.report(ok=False)
        with self.assertRaises(ValueError):
            self.report(relations=[{"relation_id": "relation-1"}, {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_live_wall_tracker_report(relation_id="relation-2", relational_state=self.state())
        with self.assertRaises(ValueError):
            build_live_wall_tracker_report(relation_id="relation-1", relational_state="invalid")
        with self.assertRaises(ValueError):
            build_live_wall_tracker_report(relation_id="x" * 301)

    def test_source_not_mutated_and_no_engine_invocation(self):
        events = [{"relation_id": "relation-1", "payload": "opaque"}]
        before = repr(events)
        x = self.report(events=events)
        self.assertEqual(repr(events), before)
        self.assertTrue(x["authority"]["read_only"])
        self.assertFalse(x["authority"]["runs_ingest_decode_replay_or_calibration"])
        self.assertFalse(x["authority"]["creates_persisted_report_or_receipt"])
        self.assertFalse(x["authority"]["mutates_evidence_or_source_lineage"])

    def test_canonical_dashboard_attaches_report_outside_28_sections(self):
        private = "hidden-source-wall-data"
        d = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.state(relationship_wall={"raw": private})
        )
        rep = d["live_wall_tracker_report"]
        self.assertEqual(len(d["sections"]), 28)
        self.assertEqual(rep["status"], "PARTIAL")
        self.assertEqual(rep["report_id"], "REP-017")
        self.assertNotIn(private, str(rep))
        self.assertFalse(d["contract_audit"]["full_run_passed"])

    def test_frontend_uses_scoped_readonly_report_and_fail_closed(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for id in ("live-wall-tracker-report", "live-wall-tracker-heading",
                   "live-wall-tracker-status", "live-wall-tracker-fields", "live-wall-tracker-audit"):
            self.assertIn('id="' + id + '"', html)
        for token in ("function renderLiveWallTracker()", "contract?.live_wall_tracker_report",
                      "report.actual_packet_horizon_verified!==false",
                      "report.live_wall_currentness_verified!==false", "slot.value===null",
                      "renderLiveWallTracker();"):
            self.assertIn(token, js)


if __name__ == "__main__":
    unittest.main()
