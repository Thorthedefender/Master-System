"""PR33 transaction 224: CAP-215 Morning Operating Brief parity/authority fixtures."""
import unittest
from pathlib import Path

from services.relational.msc_morning_operating_brief import (
    BRIEF_SLOTS, SCHEMA, build_morning_operating_brief,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class MorningOperatingBriefTests(unittest.TestCase):
    def state(self, **changes):
        state = {
            "ok": True,
            "relations": [{"relation_id": "one"}],
            "events": [{"event_id": "e1", "relation_id": "one", "source_tier": "TIER1"}],
            "active_gates": [{"gate_key": "consent", "state": "closed"}],
        }
        state.update(changes)
        return state

    def slots(self, result):
        return {slot["field_id"]: slot for slot in result["slots"]}

    def test_fixed_unique_source_slots(self):
        self.assertEqual(len(BRIEF_SLOTS), 15)
        self.assertEqual(len({x[0] for x in BRIEF_SLOTS}), 15)

    def test_unbound_catalog_is_no_op_without_cross_relation_reads(self):
        brief = build_morning_operating_brief()
        self.assertEqual(brief["schema"], SCHEMA)
        self.assertEqual(brief["status"], "NO_OP")
        self.assertEqual(brief["slot_status_counts"]["NO_OP"], 15)
        self.assertIsNone(brief["relation_id"])
        self.assertIsNone(brief["narrative"])

    def test_bounded_relation_preserves_partial_and_unknown(self):
        brief = build_morning_operating_brief(relation_id="one", relational_state=self.state())
        slots = self.slots(brief)
        self.assertEqual(brief["status"], "PARTIAL")
        self.assertEqual(slots["observable_evidence"]["status"], "PARTIAL")
        self.assertEqual(slots["boundary_and_gates"]["status"], "PARTIAL")
        self.assertEqual(slots["boot_status"]["status"], "UNKNOWN")
        self.assertEqual(slots["writeback_verification"]["status"], "UNKNOWN")
        self.assertFalse(brief["full_run_passed"])

    def test_empty_sources_are_explicit_bounded_no_op(self):
        brief = build_morning_operating_brief(relation_id="one", relational_state=self.state(events=[], active_gates=[]))
        slots = self.slots(brief)
        self.assertEqual(slots["observable_evidence"]["status"], "NO_OP")
        self.assertEqual(slots["observable_evidence"]["record_count"], 0)
        self.assertTrue(slots["observable_evidence"]["source_present"])
        self.assertEqual(slots["boundary_and_gates"]["status"], "NO_OP")
        self.assertEqual(brief["status"], "UNKNOWN")  # not a successful morning run

    def test_present_false_and_zero_are_not_missing(self):
        brief = build_morning_operating_brief(
            relation_id="one", relational_state=self.state(boot_status=False, system_health=0)
        )
        slots = self.slots(brief)
        self.assertEqual(slots["boot_status"]["status"], "PARTIAL")
        self.assertEqual(slots["system_health"]["status"], "PARTIAL")
        self.assertTrue(slots["boot_status"]["source_present"])

    def test_missing_and_explicit_null_are_unknown(self):
        brief = build_morning_operating_brief(relation_id="one", relational_state=self.state(current_heads=None))
        self.assertEqual(self.slots(brief)["current_heads"]["status"], "UNKNOWN")

    def test_no_raw_source_text_or_counterpart_content_exposed(self):
        sentinel = "private secret unavailable to brief"
        brief = build_morning_operating_brief(
            relation_id="one", relational_state=self.state(events=[{"summary": sentinel}])
        )
        self.assertNotIn(sentinel, repr(brief))
        self.assertTrue(all(slot["value"] is None for slot in brief["slots"]))

    def test_unverified_source_report_does_not_claim_parity(self):
        brief = build_morning_operating_brief(
            relation_id="one", relational_state=self.state(morning_operating_brief={"status": "PASS"})
        )
        self.assertTrue(brief["source_morning_brief_found"])
        self.assertFalse(brief["source_morning_brief_validated"])
        self.assertFalse(brief["domain_parity_verified"])
        self.assertFalse(brief["full_run_passed"])
        self.assertIsNone(brief["report_date"])

    def test_no_relation_scope_for_supplied_state(self):
        with self.assertRaisesRegex(ValueError, "verified single-relation"):
            build_morning_operating_brief(relational_state=self.state())

    def test_cross_relation_scope_rejected(self):
        with self.assertRaises(ValueError):
            build_morning_operating_brief(relation_id="two", relational_state=self.state())

    def test_multiple_relation_scope_rejected(self):
        with self.assertRaises(ValueError):
            build_morning_operating_brief(
                relation_id="one", relational_state=self.state(
                    relations=[{"relation_id": "one"}, {"relation_id": "two"}]
                )
            )

    def test_unverified_state_rejected(self):
        with self.assertRaises(ValueError):
            build_morning_operating_brief(relation_id="one", relational_state=self.state(ok=False))

    def test_oversized_relation_scope_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid relation scope"):
            build_morning_operating_brief(relation_id="x" * 301)

    def test_read_only_authority_invariants(self):
        brief = build_morning_operating_brief(relation_id="one", relational_state=self.state())
        authority = brief["authority"]
        self.assertTrue(authority["read_only"])
        self.assertFalse(any(v for k, v in authority.items() if k not in ("output_tier", "read_only")))
        self.assertEqual(authority["output_tier"], "TIER3 / MODEL-DERIVED")

    def test_canonical_dashboard_embeds_full_audit_in_section_25(self):
        dashboard = build_canonical_dashboard(relation_id="one", relational_state=self.state())
        item = next(section for section in dashboard["sections"] if section["section_id"] == "MORNING_OPERATING_BRIEF")
        self.assertEqual(item["ordinal"], 25)
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(len(item["field_audit"]), 15)
        self.assertEqual(item["panel_output"]["source_capability"], "CAP-215")
        self.assertFalse(dashboard["contract_audit"]["full_run_passed"])

    def test_native_ui_and_contract_integrated_without_post_action(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        route = (root / "apps/master-system/route-contracts/relational-route.json").read_text(encoding="utf-8")
        runtime = (root / "services/relational/msc_relational_runtime.py").read_text(encoding="utf-8")
        self.assertIn('id="morning-brief-fields"', html)
        self.assertIn('id="morning-brief-status"', html)
        self.assertIn("function renderMorningBrief()", js)
        self.assertIn("renderMorningBrief();", js)
        self.assertIn('"morning_operating_brief_cap215"', route)
        self.assertIn('elif stage == "RENDER_MORNING_OPERATING_BRIEF":', runtime)
        self.assertIn('"source_morning_run_verified": False', runtime)
        self.assertIn('status = "PARTIAL"', runtime)
        self.assertNotIn("post('/api/relational/dashboard/morning", js)


if __name__ == "__main__":
    unittest.main()
