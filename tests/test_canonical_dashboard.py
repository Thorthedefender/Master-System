"""CAP-214 canonical Learning Thor dashboard source contract and UI fixtures."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.relational.msc_canonical_dashboard import (
    SCHEMA, SOURCE_PATH, SOURCE_SCHEMA, ERROR, SECTION_REGISTRY,
    HEAD_FIELDS, WRITEBACK_FIELDS, _source_contract, build_canonical_dashboard,
)


class CanonicalDashboardTests(unittest.TestCase):
    def sample(self, **overrides):
        state = {
            "ok": True,
            "relations": [{"relation_id": "relation-1"}],
            "events": [{"event_id": "observed-1", "relation_id": "relation-1"}],
            "active_gates": [{"gate_key": "source-confirmed-boundary"}],
            "snapshots": [],
        }
        state.update(overrides)
        return state

    def test_exact_28_source_section_ids_and_order(self):
        source = _source_contract()
        self.assertEqual(source["schema"], SOURCE_SCHEMA)
        self.assertEqual(len(source["required_sections"]), 28)
        self.assertEqual(
            [entry[0] for entry in SECTION_REGISTRY],
            source["required_sections"],
        )
        self.assertEqual(len(set(source["required_sections"])), 28)
        self.assertEqual(source["field_contract"]["silent_omission"], "FAIL_GE2_DASH_CONTRACT_015")

    def test_unbound_dashboard_returns_all_no_op_sections(self):
        d = build_canonical_dashboard()
        self.assertEqual(d["schema"], SCHEMA)
        self.assertEqual(d["section_count"], 28)
        self.assertEqual(d["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertEqual(d["section_status_counts"]["NO_OP"], 28)
        self.assertFalse(d["contract_audit"]["full_run_passed"])
        self.assertEqual(d["authority"]["dashboard_creates_source_evidence"], False)

    def test_relation_with_partial_state_does_not_infer_absent_domains(self):
        d = build_canonical_dashboard(relation_id="relation-1", relational_state=self.sample())
        sections = {item["section_id"]: item for item in d["sections"]}
        self.assertEqual(sections["DATA_HORIZONS"]["status"], "PARTIAL")
        self.assertEqual(sections["BOUNDARY_AND_GATES"]["status"], "PARTIAL")
        self.assertEqual(sections["CURRENT_HEADS"]["status"], "UNKNOWN")
        self.assertEqual(sections["FINAL_RUN_RECEIPT"]["status"], "UNKNOWN")
        self.assertFalse(d["contract_audit"]["domain_parity_verified"])
        self.assertFalse(d["contract_audit"]["field_by_field_completeness"])

    def test_source_presence_does_not_count_as_validated_full_run(self):
        d = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.sample(
                current_heads={"simulator_head": "frozen-head"},
                writeback_verification={"writeback_receipt_id": "known-receipt"},
            ),
        )
        byid = {x["section_id"]: x for x in d["sections"]}
        heads = {x["field_id"]: x for x in byid["CURRENT_HEADS"]["field_audit"]}
        writebacks = {x["field_id"]: x for x in byid["WRITEBACK_VERIFICATION"]["field_audit"]}
        self.assertEqual(len(heads), 8)
        self.assertEqual(len(writebacks), 9)
        self.assertEqual(heads["simulator_head"]["status"], "PARTIAL")
        self.assertEqual(heads["formal_eod_head"]["status"], "UNKNOWN")
        self.assertEqual(writebacks["writeback_receipt_id"]["status"], "PARTIAL")
        self.assertFalse(d["contract_audit"]["full_run_passed"])

    def test_false_and_zero_values_are_not_treated_as_missing(self):
        d = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.sample(current_heads={"simulator_head": 0, "action_calibration_head": False}),
        )
        fields = {x["field_id"]:x for x in next(
            s for s in d["sections"] if s["section_id"] == "CURRENT_HEADS"
        )["field_audit"]}
        self.assertTrue(fields["simulator_head"]["source_present"])
        self.assertIsNone(fields["simulator_head"]["value"])
        self.assertEqual(fields["simulator_head"]["status"], "PARTIAL")
        self.assertTrue(fields["action_calibration_head"]["source_present"])
        self.assertIsNone(fields["action_calibration_head"]["value"])
        self.assertEqual(fields["action_calibration_head"]["status"], "PARTIAL")

    def test_provenance_events_require_explicit_matching_relation(self):
        for row in ({"event_id": "unbound"}, {"event_id": "cross", "relation_id": "other"}):
            with self.subTest(row=row), self.assertRaises(ValueError):
                build_canonical_dashboard(
                    relation_id="relation-1", relational_state=self.sample(events=[row])
                )

    def test_no_relational_state_without_explicit_relation_scope(self):
        with self.assertRaisesRegex(ValueError, "verified matching relation-scoped state"):
            build_canonical_dashboard(relational_state=self.sample())

    def test_cross_relation_scope_rejected(self):
        with self.assertRaisesRegex(ValueError, "verified matching relation-scoped state"):
            build_canonical_dashboard(relation_id="relation-2", relational_state=self.sample())

    def test_multi_relation_state_rejected(self):
        other = [{"relation_id": "relation-1"}, {"relation_id": "relation-2"}]
        with self.assertRaises(ValueError):
            build_canonical_dashboard(relation_id="relation-1", relational_state=self.sample(relations=other))

    def test_unverified_state_rejected(self):
        with self.assertRaises(ValueError):
            build_canonical_dashboard(relation_id="relation-1", relational_state=self.sample(ok=False))

    def test_oversized_relation_scope_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid relation scope"):
            build_canonical_dashboard(relation_id="x"*301)

    def test_source_contract_missing_section_fails_closed(self):
        source = json.loads(SOURCE_PATH.read_text(encoding="utf-8"))
        source["required_sections"].pop(10)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "corrupt-schema.json"
            path.write_text(json.dumps(source), encoding="utf-8")
            with patch("services.relational.msc_canonical_dashboard.SOURCE_PATH", path):
                with self.assertRaisesRegex(RuntimeError, "source section order"):
                    build_canonical_dashboard()

    def test_source_contract_field_drift_fails_closed(self):
        source = json.loads(SOURCE_PATH.read_text(encoding="utf-8"))
        source["writeback_fields"].pop()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "corrupt-fields.json"
            path.write_text(json.dumps(source), encoding="utf-8")
            with patch("services.relational.msc_canonical_dashboard.SOURCE_PATH", path):
                with self.assertRaisesRegex(RuntimeError, "source field contract drift"):
                    build_canonical_dashboard()

    def test_28_sections_show_explicit_field_audit(self):
        d = build_canonical_dashboard(relation_id="relation-1", relational_state=self.sample())
        self.assertTrue(d["field_by_field_audit"]["performed"])
        for ordinal, item in enumerate(d["sections"], 1):
            self.assertEqual(item["ordinal"], ordinal)
            self.assertTrue(item["field_audit"])
            self.assertTrue(item["requires_domain_parity_validation"])
            self.assertFalse(item["mutates_authoritative_state"])
            self.assertFalse(item["model_output_is_evidence"])

    def test_dashboard_never_runs_writeback_or_mutates_any_authority(self):
        d = build_canonical_dashboard(relation_id="relation-1", relational_state=self.sample())
        self.assertTrue(all(not enabled for k, enabled in d["authority"].items()
                            if k != "output_source_tier"))
        self.assertFalse(d["contract_audit"]["full_run_passed"])
        self.assertFalse(d["contract_audit"]["prose_only_substitution_allowed"])

    def test_client_and_server_expose_readonly_surface(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        server = (root / "server_runtime.py").read_text(encoding="utf-8")
        self.assertIn('id="canonical-sections"', html)
        self.assertIn('id="canonical-search"', html)
        self.assertIn('id="canonical-filter"', html)
        self.assertIn("function renderCanonical()", js)
        self.assertIn("'/api/relational/dashboard/canonical'", js)
        self.assertEqual(server.count('if parsed.path == "/api/relational/dashboard/canonical":'), 1)
        self.assertNotIn('if route == "/api/relational/dashboard/canonical":', server)


if __name__ == "__main__":
    unittest.main()
