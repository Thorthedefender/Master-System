"""CAP-237 evidence/provenance inspector source and guard regression fixtures."""
import json
import unittest
from pathlib import Path
from services.relational.msc_evidence_provenance_inspector import (
    SCHEMA, SOURCE_FIELDS, EVENT_PROVENANCE_FIELDS, INSPECTION_OBLIGATIONS,
    MAX_ROWS, SAMPLE_LIMIT, build_evidence_provenance_inspector,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class EvidenceProvenanceInspectorTests(unittest.TestCase):
    def state(self, **overrides):
        payload = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        payload.update(overrides)
        return payload

    def inspect(self, **fields):
        return build_evidence_provenance_inspector(
            relation_id="relation-1", relational_state=self.state(**fields))

    def test_capability_and_five_native_lanes(self):
        report = self.inspect()
        self.assertEqual(report["schema"], SCHEMA)
        self.assertEqual(report["source_capability"], "CAP-237")
        self.assertEqual(report["audit_unit"], "LT-AUDIT-MIG-237")
        self.assertEqual(report["slot_count"], 5)
        self.assertEqual([(x["field_id"], x["source_lane"]) for x in report["slots"]],
                         list(SOURCE_FIELDS))

    def test_unbound_has_no_source_access(self):
        r = build_evidence_provenance_inspector()
        self.assertEqual(r["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertEqual(r["status"], "NO_OP")
        self.assertEqual(r["slot_status_counts"]["NO_OP"], 5)
        self.assertEqual(r["event_samples"], [])

    def test_missing_inventory_unknown_not_negative_evidence(self):
        r = self.inspect()
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertEqual(r["slot_status_counts"]["UNKNOWN"], 5)
        self.assertTrue(all(x["present_count"] is None for x in r["event_field_audit"]))

    def test_empty_source_is_not_proof_of_no_evidence(self):
        r = self.inspect(**{k: [] for k, _ in SOURCE_FIELDS})
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertEqual(r["slot_status_counts"]["NO_OP"], 5)
        self.assertFalse(r["bounded_inventories_complete"])

    def test_source_rows_partial_only(self):
        r = self.inspect(events=[{"relation_id": "relation-1"}])
        self.assertEqual(r["status"], "PARTIAL")
        self.assertEqual(r["slots"][0]["record_count"], 1)
        self.assertFalse(r["native_evidence_authenticity_verified"])

    def test_eight_event_presence_fields(self):
        r = self.inspect(events=[{"relation_id": "relation-1",
                                  "source_kind": "packet", "event_time": "2026-01-01"}])
        self.assertEqual(r["event_provenance_field_count"], len(EVENT_PROVENANCE_FIELDS))
        presence = {x["field_id"]: x for x in r["event_field_audit"]}
        self.assertEqual(presence["source_kind"]["present_count"], 1)
        self.assertEqual(presence["source_ref"]["missing_count"], 1)
        self.assertFalse(presence["event_time"]["verified"])

    def test_empty_string_and_whitespace_are_missing(self):
        r = self.inspect(events=[{"relation_id": "relation-1", "source_ref": "  "}])
        self.assertEqual(r["event_field_audit"][1]["present_count"], 0)
        self.assertIn("source_ref", r["event_samples"][0]["missing_fields"])

    def test_declared_fields_never_verify_authenticity(self):
        event = {"relation_id": "relation-1",
                 **{name: "claimed-valid" for name in EVENT_PROVENANCE_FIELDS}}
        r = self.inspect(events=[event])
        self.assertEqual(r["event_samples"][0]["missing_fields"], [])
        self.assertFalse(r["event_samples"][0]["provenance_verified"])
        self.assertFalse(r["source_identity_authenticated"])
        self.assertFalse(r["raw_text_hash_rechecked"])
        self.assertFalse(r["bitemporal_cutoff_verified"])

    def test_samples_have_no_identifiers_or_source_values(self):
        secret = "SECRET-PRIVATE-SOURCE-ANCHOR"
        r = self.inspect(events=[{
            "relation_id": "relation-1", "source_ref": secret,
            "event_id": "PRIVATE-EVENT-ID", "raw_text": "PERSONAL-DATA"}])
        self.assertNotIn(secret, str(r))
        self.assertNotIn("PRIVATE-EVENT-ID", str(r))
        self.assertNotIn("PERSONAL-DATA", str(r))
        self.assertEqual(r["event_samples"][0]["ordinal"], 1)

    def test_sample_limit_is_bounded(self):
        r = self.inspect(events=[{"relation_id": "relation-1"}] * 30)
        self.assertEqual(len(r["event_samples"]), SAMPLE_LIMIT)
        self.assertEqual(r["slots"][0]["record_count"], 30)

    def test_text_payload_claim_does_not_verify_sha(self):
        r = self.inspect(text_payloads=[{
            "relation_id": "relation-1", "raw_text": "sensitive",
            "raw_text_hash_verified": True}])
        self.assertFalse(r["raw_text_hash_rechecked"])
        self.assertFalse(r["source_reference_promoted_to_evidence"])
        self.assertNotIn("sensitive", str(r))

    def test_correction_list_is_not_verified_lineage(self):
        r = self.inspect(user_corrections=[{
            "relation_id": "relation-1", "owner_validated": True}],
            text_correction_sequences=[{"relation_id": "relation-1"}])
        self.assertFalse(r["correction_lineage_verified"])
        self.assertFalse(r["owner_authority_verified"])

    def test_audit_rows_do_not_prove_append_only_chain(self):
        r = self.inspect(audit=[{"relation_id": "relation-1", "verified": True}])
        self.assertFalse(r["audit_chain_verified"])
        self.assertFalse(r["full_run_passed"])

    def test_nine_obligations_remain_unverified(self):
        r = self.inspect(events=[{"relation_id": "relation-1"}])
        self.assertEqual(r["inspection_obligation_count"], len(INSPECTION_OBLIGATIONS))
        self.assertTrue(all(x["status"] == "UNKNOWN" and x["verified"] is False
                            and x["value"] is None for x in r["inspection_obligations"]))

    def test_invalid_shapes_and_overlimit_fail_closed(self):
        for name, _ in SOURCE_FIELDS:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.inspect(**{name: "malformed"})
            with self.subTest(name=name+"-limit"), self.assertRaises(ValueError):
                self.inspect(**{name: [{"relation_id": "relation-1"}] * (MAX_ROWS + 1)})

    def test_cross_relation_and_scope_guards(self):
        for name, _ in SOURCE_FIELDS:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.inspect(**{name: [{"relation_id": "relation-2"}]})
            with self.subTest(name=name+"-missing"), self.assertRaises(ValueError):
                self.inspect(**{name: [{}]})
        with self.assertRaises(ValueError):
            self.inspect(ok=False)
        with self.assertRaises(ValueError):
            self.inspect(relations=[{"relation_id": "relation-1"},
                                    {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_evidence_provenance_inspector(relation_id="x"*301)

    def test_input_objects_not_mutated(self):
        rows = [{"relation_id": "relation-1", "metadata": {"private": 1}}]
        before = repr(rows)
        self.inspect(events=rows)
        self.assertEqual(repr(rows), before)

    def test_canonical_dashboard_stays_28_sections(self):
        r = build_canonical_dashboard(relation_id="relation-1",
                                      relational_state=self.state())
        self.assertEqual(r["section_count"], 28)
        self.assertEqual(len(r["sections"]), 28)
        self.assertEqual(r["evidence_provenance_inspector"]["schema"], SCHEMA)

    def test_accessible_ui_and_route_contract(self):
        js = Path("apps/master-system/web/assets/relational.js").read_text()
        html = Path("apps/master-system/web/routes/master/relational/index.html").read_text()
        doc = json.loads(Path("apps/master-system/route-contracts/relational-route.json").read_text())
        spec = doc["runtime"]["evidence_provenance_inspector_cap237"]
        self.assertIn("renderEvidenceProvenance()", js)
        self.assertIn('id="evidence-provenance-fields"', html)
        self.assertIn('id="evidence-provenance-status" role="status"', html)
        self.assertEqual(spec["source_capability"], "CAP-237")
        self.assertFalse(spec["native_integrity_verified"])
        self.assertFalse(spec["mutation_or_engine_run"])
        self.assertEqual(spec["canonical_section_count_unchanged"], 28)


if __name__ == "__main__":
    unittest.main()
