"""CAP-217 source-bounded Data Horizons fixtures; no authoritative date claims."""
import unittest
from pathlib import Path

from services.relational.msc_data_horizons_panel import (
    HORIZON_FIELDS, SCHEMA, build_data_horizons_panel,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class DataHorizonsPanelTests(unittest.TestCase):
    def state(self, **overrides):
        result = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        result.update(overrides)
        return result

    def panel(self, **overrides):
        return build_data_horizons_panel(
            relation_id="relation-1", relational_state=self.state(**overrides)
        )

    def test_exact_eight_source_locked_slots(self):
        item = self.panel()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["source_capability"], "CAP-217")
        self.assertEqual(item["slot_count"], 8)
        self.assertEqual([s["field_id"] for s in item["slots"]], list(HORIZON_FIELDS))
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slot_status_counts"]["UNKNOWN"], 8)

    def test_unbound_catalog_is_no_op_without_fake_dates(self):
        item = build_data_horizons_panel()
        self.assertIsNone(item["relation_id"])
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(item["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertEqual(item["slot_status_counts"]["NO_OP"], 8)
        self.assertFalse(any(s["source_present"] for s in item["slots"]))

    def test_event_inventory_is_not_event_ledger_horizon(self):
        item = self.panel(events=[{"event_id": "event-1", "relation_id": "relation-1"}])
        slots = {s["field_id"]: s for s in item["slots"]}
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(slots["observed_event_inventory"]["status"], "PARTIAL")
        self.assertEqual(slots["observed_event_inventory"]["record_count"], 1)
        self.assertEqual(slots["observed_event_inventory"]["source_key"], "events")
        self.assertEqual(slots["event_ledger_horizon"]["status"], "UNKNOWN")
        self.assertIsNone(slots["event_ledger_horizon"]["value"])

    def test_known_empty_inventory_is_no_op_without_horizon_claim(self):
        item = self.panel(events=[])
        inventory = item["slots"][-1]
        self.assertTrue(inventory["source_present"])
        self.assertEqual(inventory["status"], "NO_OP")
        self.assertEqual(inventory["record_count"], 0)
        self.assertEqual(item["status"], "UNKNOWN")

    def test_direct_source_horizon_availability_is_not_validation(self):
        item = self.panel(data_horizons={"event_ledger_horizon": "2026-09-15"})
        first = item["slots"][0]
        self.assertEqual(first["status"], "PARTIAL")
        self.assertEqual(first["source_key"], "data_horizons")
        self.assertIsNone(first["value"])
        self.assertFalse(item["domain_parity_verified"])
        self.assertFalse(item["full_run_passed"])

    def test_zero_false_and_empty_source_values_remain_distinct(self):
        item = self.panel(data_horizons={
            "timeline_index_horizon": 0, "temporal_learning_horizon": False,
            "event_register_horizon": {},
        })
        slots = {s["field_id"]: s for s in item["slots"]}
        for key in ("timeline_index_horizon", "temporal_learning_horizon"):
            self.assertTrue(slots[key]["source_present"])
            self.assertEqual(slots[key]["status"], "PARTIAL")
            self.assertIsNone(slots[key]["value"])
        self.assertEqual(slots["event_register_horizon"]["status"], "NO_OP")
        self.assertEqual(slots["event_register_horizon"]["record_count"], 0)

    def test_private_event_and_timestamp_payloads_are_not_returned(self):
        secret = "private-source-content-not-for-panel"
        item = self.panel(
            data_horizons={"current_heads_date": {"sensitive": secret}},
            events=[{"event_id": "event-2", "details": secret}],
        )
        self.assertNotIn(secret, str(item))
        self.assertEqual(item["slots"][6]["record_count"], 1)
        self.assertEqual(item["slots"][7]["record_count"], 1)
        for slot in item["slots"]:
            self.assertIsNone(slot["value"])
            self.assertFalse(slot["promoted_to_evidence"])
            self.assertFalse(slot["completeness_verified"])

    def test_cross_relation_and_invalid_state_fail_closed(self):
        with self.assertRaises(ValueError):
            build_data_horizons_panel(relation_id="relation-2", relational_state=self.state())
        with self.assertRaises(ValueError):
            self.panel(ok=False)
        with self.assertRaises(ValueError):
            build_data_horizons_panel(relation_id="x" * 301)

    def test_malformed_horizon_or_event_sources_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "must be an object"):
            self.panel(data_horizons="narrative-not-a-horizon")
        with self.assertRaisesRegex(ValueError, "bounded single-relation"):
            self.panel(events=[{"event_id": "event-3", "relation_id": "other"}])
        with self.assertRaisesRegex(ValueError, "bounded single-relation"):
            self.panel(events="not-a-list")

    def test_canonical_section_five_embeds_redacted_data_horizons(self):
        doc = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.state(events=[{"event_id": "test", "relation_id": "relation-1"}]),
        )
        section = doc["sections"][4]
        self.assertEqual(section["section_id"], "DATA_HORIZONS")
        self.assertEqual(section["ordinal"], 5)
        self.assertEqual(section["status"], section["panel_output"]["status"])
        self.assertEqual(section["field_audit"], section["panel_output"]["slots"])
        self.assertTrue(section["requires_domain_parity_validation"])

    def test_accessible_panel_and_strict_client_guards_exist(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for name in ("data-horizons-panel", "data-horizons-heading",
                     "data-horizons-status", "data-horizons-fields", "data-horizons-audit"):
            self.assertIn(f'id="{name}"', html)
        self.assertIn("function renderDataHorizons()", js)
        self.assertIn("panel.slots.every(validSlot)", js)
        self.assertIn("panel.full_run_passed!==false", js)
        self.assertIn("inventory is not a horizon", js)


if __name__ == "__main__":
    unittest.main()
