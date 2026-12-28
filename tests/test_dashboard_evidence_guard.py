"""CAP-249: declared presentation feedback must fail before evidence writes."""
import tempfile
import unittest
from pathlib import Path

from services.ingest.msc_dashboard_evidence_guard import dashboard_provenance
from services.ingest.msc_source_tier import assign_source_tier, authoritative_source_tier
from services.migrations.msc_learning_thor_interaction import (
    interaction_candidate_from_raw_screenshot, materialize_learning_thor_interaction_candidate,
    CANDIDATE_SCHEMA, REPLAY_SCHEMA,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class DashboardGuardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = RelationalCalibrationStore(Path(tmp.name) / "guard.db")
        self.rid = self.store.create_relation(person_a_id="a", person_b_id="b",
                                               label="guard")["relation_id"]

    def event(self, **kw):
        args = dict(relation_id=self.rid, source_kind="manual", source_ref="source-1",
                    source_revision_id="rev", evidence_unit_id="unit",
                    event_time="2026-09-17T12:00:00+00:00",
                    available_to_engine_at="2026-09-17T12:00:00+00:00",
                    source_tier="tier1", modality="text", summary="Observed original")
        return self.store.record_event(**{**args, **kw})

    def count(self, table):
        with self.store.connect() as con:
            return con.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]

    def test_named_output_at_all_tiers(self):
        for tier in ("tier1", "tier2", "tier3"):
            for eligible in (True, False):
                with self.subTest(tier=tier, eligible=eligible):
                    with self.assertRaisesRegex(ValueError, "249"):
                        self.event(source_kind="DashboardOutput", source_tier=tier,
                                   runtime_eligible=eligible)
        self.assertEqual(self.count("evidence_events"), 0)

    def test_ref_alias(self):
        with self.assertRaisesRegex(ValueError, "249"):
            self.event(source_ref="msc://dashboard/receipt-1")

    def test_nested_schema(self):
        with self.assertRaisesRegex(ValueError, "249"):
            self.event(metadata={"origin": {"schema": "MSC-RELATIONAL-CANONICAL-DASHBOARD-1.0"}})

    def test_deny_before_dedupe(self):
        self.event()
        with self.assertRaisesRegex(ValueError, "249"):
            self.event(metadata={"is_dashboard_output": True})
        self.assertEqual(self.count("evidence_events"), 1)

    def test_raw_claim_does_not_upgrade(self):
        result = assign_source_tier(declared_source_tier="tier1",
                    artifact_class="RAW_SCREENSHOT", raw_source=True,
                    trusted_manifest=True, source_kind="dashboard_output")
        self.assertEqual(authoritative_source_tier(result), "tier3")
        self.assertTrue(result["dashboard_evidence_prohibited"])

    def test_direct_source_unchanged(self):
        result = assign_source_tier(declared_source_tier="RAW_SOURCE",
                    artifact_class="RAW_SCREENSHOT", raw_source=True)
        self.assertEqual(authoritative_source_tier(result), "tier1")

    def test_supplied_assignment_cannot_upgrade(self):
        result = assign_source_tier(declared_source_tier="tier1",
                    artifact_class="RAW_SCREENSHOT", raw_source=True)
        result["content_origin"] = "dashboard_export"
        self.assertEqual(authoritative_source_tier(result), "tier3")

    def test_message_mention_not_provenance(self):
        event = self.event(summary="We discussed a dashboard.",
                           metadata={"note": "dashboard output", "message": "dashboard"})
        self.store.record_text_evidence(relation_id=self.rid, event_id=event["event_id"],
                                        raw_text="A dashboard was mentioned.",
                                        content_origin="direct_message")
        self.assertEqual(self.count("evidence_text_payloads"), 1)

    def test_dashboard_text_cannot_attach(self):
        event = self.event()
        with self.assertRaisesRegex(ValueError, "249"):
            self.store.record_text_evidence(relation_id=self.rid, event_id=event["event_id"],
                 raw_text="rendered report", content_origin="dashboard_output")
        self.assertEqual(self.count("evidence_text_payloads"), 0)

    def test_episode_cannot_mint_anchor(self):
        with self.assertRaisesRegex(ValueError, "249"):
            self.store.record_evidence_episode(relation_id=self.rid, episode_id="ep",
                source_kind="dashboard", source_ref="ref", source_revision_id="rev",
                longitudinal_anchor_id="anchor", member_count=1, grouping_basis="report")
        self.assertEqual(self.count("evidence_episodes"), 0)

    def test_action_feedback_rejected(self):
        event = self.event()
        with self.assertRaisesRegex(ValueError, "249"):
            self.store.record_action_observation(relation_id=self.rid,
                event_id=event["event_id"], domain="R", observed_or_received="observed",
                confidence=0.5, metadata={"source_kind": "dashboard_output"})
        self.assertEqual(self.count("action_observations"), 0)

    def test_context_feedback_rejected(self):
        with self.assertRaisesRegex(ValueError, "249"):
            self.store.add_context(relation_id=self.rid, context_key="x", value=1,
                source_tier="tier3", confidence=0.5, source_kind="dashboard", source_ref="ref")
        self.assertEqual(self.count("context_records"), 0)

    def test_candidate_rejects_labeled_dashboard_screenshot(self):
        self.assertIsNone(interaction_candidate_from_raw_screenshot({
            "artifact_class": "RAW_SCREENSHOT", "raw_source": True,
            "content_origin": "dashboard_export",
            "canonical_interaction_decode": [{"group_id": "g"}]}))

    def test_materializer_rejects_before_store_writes(self):
        result = materialize_learning_thor_interaction_candidate({
            "status": "approved", "relative_path": "exports/dashboard.png",
            "payload": {"schema": REPLAY_SCHEMA, "interaction_candidate": {
                "schema": CANDIDATE_SCHEMA, "status": "candidate_ready"}}},
            migration_store=None, relational_store=None, actor="owner")
        self.assertEqual(result["status"], "rejected_dashboard_evidence")
        self.assertFalse(result["materialized"])

    def test_renderer_marker(self):
        item = build_canonical_dashboard()
        self.assertEqual(item["source_kind"], "dashboard_output")
        self.assertTrue(dashboard_provenance(provenance=item))
        self.assertFalse(item["authority"]["dashboard_creates_source_evidence"])

    def test_renderer_does_not_insert_events(self):
        before = self.count("evidence_events")
        build_canonical_dashboard()
        self.assertEqual(self.count("evidence_events"), before)


if __name__ == "__main__":
    unittest.main()
