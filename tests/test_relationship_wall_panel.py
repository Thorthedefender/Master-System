"""CAP-221 Relationship Wall panel: bounded source and nonpromotion fixtures."""
import unittest
from pathlib import Path

from services.relational.msc_relationship_wall_panel import (
    SCHEMA, SOURCE_FIELDS, build_relationship_wall_panel,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class RelationshipWallPanelTests(unittest.TestCase):
    def state(self, **overrides):
        state = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        state.update(overrides)
        return state

    def panel(self, **overrides):
        return build_relationship_wall_panel(
            relation_id="relation-1", relational_state=self.state(**overrides)
        )

    def test_two_slots_and_source_contract(self):
        item = self.panel()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["source_capability"], "CAP-221")
        self.assertEqual(item["audit_unit"], "LT-AUDIT-MIG-221")
        self.assertEqual(item["slot_count"], 2)
        self.assertEqual(tuple(x["field_id"] for x in item["slots"]), SOURCE_FIELDS)

    def test_unbound_catalog_is_no_op_not_a_live_wall(self):
        item = build_relationship_wall_panel()
        self.assertEqual(item["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(item["slot_status_counts"]["NO_OP"], 2)
        self.assertFalse(item["relationship_wall_source_found"])

    def test_both_missing_sources_are_unknown(self):
        item = self.panel()
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slot_status_counts"]["UNKNOWN"], 2)
        self.assertTrue(all(s["source_key"] is None for s in item["slots"]))

    def test_explicit_empty_sources_are_no_op_not_verified(self):
        item = self.panel(relationship_wall={}, snapshots=[])
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slot_status_counts"]["NO_OP"], 2)
        self.assertTrue(all(s["record_count"] == 0 for s in item["slots"]))
        self.assertFalse(item["wall_values_verified"])

    def test_nonempty_wall_only_is_partial_and_snapshot_unknown(self):
        item = self.panel(relationship_wall={"R": {"private": "hidden"}})
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(item["slot_status_counts"]["PARTIAL"], 1)
        self.assertEqual(item["slot_status_counts"]["UNKNOWN"], 1)
        self.assertFalse(item["snapshot_inventory_source_found"])

    def test_relation_scoped_snapshot_inventory_is_partial_not_current(self):
        item = self.panel(snapshots=[{"relation_id": "relation-1", "state": "candidate"}])
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(item["slots"][0]["status"], "UNKNOWN")
        self.assertEqual(item["slots"][1]["record_count"], 1)
        self.assertFalse(item["snapshot_currentness_verified"])
        self.assertFalse(item["calibration_verified"])

    def test_source_values_never_leave_panel(self):
        secret = "sensitive wall source should never appear"
        item = self.panel(
            relationship_wall={"private": secret},
            snapshots=[{"relation_id": "relation-1", "private": secret}],
        )
        self.assertNotIn(secret, str(item))
        for slot in item["slots"]:
            self.assertIsNone(slot["value"])
            self.assertEqual(slot["source_tier"], "READ_ONLY_SOURCE_REFERENCE")
            self.assertEqual(slot["source_scope"], "VERIFIED_RELATION_BOUNDED_SNAPSHOT")
            self.assertFalse(slot["promoted_to_evidence"])
            self.assertFalse(slot["completeness_verified"])

    def test_malformed_wall_and_snapshot_shapes_fail_closed(self):
        for bad in ("wall", [], 4, True):
            with self.subTest(wall=bad), self.assertRaisesRegex(ValueError, "must be an object"):
                self.panel(relationship_wall=bad)
        for bad in ("snapshots", {}, 1, True):
            with self.subTest(snapshots=bad), self.assertRaisesRegex(ValueError, "must be a list"):
                self.panel(snapshots=bad)
        with self.assertRaisesRegex(ValueError, "snapshots must be scoped"):
            self.panel(snapshots=["not a snapshot"])

    def test_cross_relation_or_unscoped_snapshot_rejected(self):
        for snapshot in ({"relation_id": "relation-2"}, {"snapshot_id": "no relation"}):
            with self.subTest(snapshot=snapshot), self.assertRaisesRegex(ValueError, "snapshots must be scoped"):
                self.panel(snapshots=[snapshot])

    def test_wrong_relation_and_unverified_scope_rejected(self):
        with self.assertRaises(ValueError):
            build_relationship_wall_panel(
                relation_id="relation-2", relational_state=self.state()
            )
        with self.assertRaises(ValueError):
            self.panel(ok=False)
        with self.assertRaises(ValueError):
            self.panel(relations=[{"relation_id": "relation-1"}, {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_relationship_wall_panel(relation_id="x" * 301)

    def test_no_mutations_or_fabricated_r_s_measurements(self):
        source = {"s": "opaque", "r": {"tier": "not certified"}}
        before = repr(source)
        item = self.panel(relationship_wall=source)
        self.assertEqual(repr(source), before)
        self.assertFalse(item["r_s_band_parity_verified"])
        self.assertFalse(item["full_run_passed"])
        self.assertTrue(item["authority"]["read_only"])
        for flag, value in item["authority"].items():
            if flag not in ("read_only", "output_tier"):
                self.assertFalse(value)

    def test_canonical_section_eleven_embeds_redacted_slots(self):
        secret = "not-for-output"
        doc = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.state(
                relationship_wall={"private": secret},
                snapshots=[{"relation_id": "relation-1", "private": secret}],
            ),
        )
        section = doc["sections"][10]
        self.assertEqual(section["ordinal"], 11)
        self.assertEqual(section["section_id"], "RELATIONSHIP_WALL")
        self.assertEqual(section["status"], "PARTIAL")
        self.assertEqual(section["field_audit"], section["panel_output"]["slots"])
        self.assertNotIn(secret, str(section["panel_output"]))
        self.assertFalse(section["model_output_is_evidence"])

    def test_accessible_ui_source_authority_guards_exist(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for name in ("relationship-wall-panel", "relationship-wall-heading",
                     "relationship-wall-status", "relationship-wall-fields",
                     "relationship-wall-audit"):
            self.assertIn(f'id="{name}"', html)
        self.assertIn("function renderRelationshipWall()", js)
        self.assertIn("panel.wall_values_verified!==false", js)
        self.assertIn("panel.r_s_band_parity_verified!==false", js)
        self.assertIn("slot.value===null", js)
        self.assertIn("renderRelationshipWall();", js)


if __name__ == "__main__":
    unittest.main()
