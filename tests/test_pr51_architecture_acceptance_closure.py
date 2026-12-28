"""Read-only static architecture evidence reconciliation, no runtime startup."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from services.system.msc_master_architecture_acceptance import acceptance_report, evidence_matrix
from services.system.msc_master_capabilities import REGISTRY
from services.system.msc_master_ownership import ENTRYPOINTS

HEALTH = "master.health"
ROUTE = "/api/health"

def fixture():
    refs = [{"route": ROUTE, "source": "server.py",
             "mapping_status": "reviewed_reference_domain_only",
             "invocation_owner_candidate": "server"}]
    catalog = [{"capability_id": HEALTH, "route": ROUTE, "method": "GET",
                "lifecycle": "active", "source_reference_found": True,
                "invocation_verified": False}]
    stores = [{"store":"master.db", "invocation_owner":"server"}]
    return refs, [], catalog, stores

def health(coverage):
    return next(r for r in evidence_matrix("server", coverage) if r["capability_id"] == HEALTH)


class ArchitectureReconciliationTests(unittest.TestCase):
    def test_missing_catalog_crosscheck_is_a_hold(self):
        matched = health(fixture())
        self.assertEqual(matched["candidate_invocation_owner"], "server")
        self.assertEqual(matched["declared_store_owners"][0]["owner"], "server")
        refs,gaps,_,stores = fixture()
        row = health((refs,gaps,[],stores))
        self.assertIsNone(row["candidate_invocation_owner"])
        self.assertIn("catalog_crosscheck_missing_or_conflicting",row["gaps"])

    def test_duplicate_or_mismatching_catalog_rows_are_not_evidence(self):
        refs,gaps,catalog,stores = fixture()
        for altered in (catalog+catalog, [{**catalog[0],"method":"POST"}],
                        [{**catalog[0],"source_reference_found":False}]):
            with self.subTest(altered=altered):
                row=health((refs,gaps,altered,stores))
                self.assertIsNone(row["candidate_invocation_owner"])
                self.assertIn("catalog_crosscheck_missing_or_conflicting",row["gaps"])

    def test_missing_wrong_or_duplicate_prerequisite_owner_held(self):
        refs,gaps,catalog,stores = fixture()
        for altered in ([], [{"store":"master.db","invocation_owner":"fixture-private-unknown"}],
                        stores+stores, stores+[{"store":"master.db","invocation_owner":"server_runtime"}]):
            with self.subTest(altered=altered):
                row=health((refs,gaps,catalog,altered))
                self.assertIsNone(row["declared_store_owners"][0]["owner"])
                self.assertIn("prerequisite_owner_missing",row["gaps"])
                self.assertNotIn("fixture-private-unknown",json.dumps(row))

    def test_unreviewed_or_invalid_source_reference_does_not_assign_owner(self):
        refs,gaps,catalog,stores=fixture()
        for altered in (refs+[{**refs[0],"mapping_status":"unmapped","invocation_owner_candidate":None}],
                        [{**refs[0],"source":"fixture-private-source"}],
                        [{**refs[0],"invocation_owner_candidate":"fixture-private-owner"}]):
            with self.subTest(altered=altered):
                row=health((altered,gaps,catalog,stores))
                self.assertIsNone(row["candidate_invocation_owner"])
                self.assertIsNone(row["candidate_recovery_owner"])
                self.assertIn("invocation_owner_unresolved",row["gaps"])
                self.assertNotIn("fixture-private",json.dumps(row))

    def test_all_gap_reasons_counted_despite_sample_cap(self):
        refs,_,catalog,stores=fixture()
        gaps=[{"reason":"unmapped_route_reference"}]*70+[{"reason":"reviewed_reference_missing"}]*3
        with patch("services.system.msc_master_architecture_acceptance.collect_coverage",
                   return_value=(refs,gaps,catalog,stores)):
            report=acceptance_report("server", Path("."))
        self.assertEqual(report["source_gap_count"],73)
        self.assertEqual(report["source_gap_reason_counts"],
                         {"reviewed_reference_missing":3,"unmapped_route_reference":70})
        self.assertEqual(len(report["source_gap_sample"]),50)
        self.assertTrue(report["source_gap_sample_truncated"])

    def test_actual_report_has_exact_active_set_and_no_operational_claim(self):
        root=Path(__file__).resolve().parents[1]
        for profile in ENTRYPOINTS:
            report=acceptance_report(profile,root)
            expected={d.capability_id for d in REGISTRY.by_id.values()
                      if d.lifecycle=="active" and d.minimum_layer<=ENTRYPOINTS.index(profile)}
            self.assertEqual({r["capability_id"] for r in report["items"]},expected)
            self.assertEqual(report["active_catalog_count"],len(expected))
            self.assertEqual(report["source_reference_scope"],"lexical_reference_not_method_invocation")
            for row in report["items"]:
                self.assertTrue(row["gaps"])
                self.assertFalse(row["native_invocation_verified"])
                self.assertFalse(row["wire_contract_tested"])
                self.assertFalse(row["recovery_verified"])
                self.assertFalse(row["route_method_verified"])
            self.assertFalse(report["architecture_accepted"])
            self.assertFalse(report["grants_authority"])
