import tempfile
import unittest
from pathlib import Path

from services.system.msc_master_architecture_acceptance import acceptance_report, evidence_matrix
from services.system.msc_master_capabilities import REGISTRY
from services.system.msc_master_ownership import ENTRYPOINTS


class ArchitectureAcceptanceTests(unittest.TestCase):
    def test_every_active_catalog_item_has_mapping_or_gap(self):
        root=Path(__file__).resolve().parents[1]
        for profile in ENTRYPOINTS:
            report=acceptance_report(profile,root)
            expected={d.capability_id for d in REGISTRY.by_id.values()
                      if d.lifecycle=="active" and d.minimum_layer<=ENTRYPOINTS.index(profile)}
            self.assertEqual({r["capability_id"] for r in report["items"]},expected)
            for row in report["items"]:
                if row["candidate_invocation_owner"] is None:
                    self.assertIn("invocation_owner_unresolved",row["gaps"])
                self.assertFalse(row["wire_contract_tested"])
                self.assertEqual(row["status"],"release_blocked")
            self.assertFalse(report["architecture_accepted"])
            self.assertFalse(report["grants_authority"])

    def test_missing_sources_are_not_accepted(self):
        with tempfile.TemporaryDirectory() as root:
            report=acceptance_report("server_runtime",root)
            self.assertEqual(report["with_candidate_owner"],0)
            self.assertGreater(report["source_gap_count"],0)
            self.assertFalse(report["host_acceptance_verified"])

    def test_conflicting_candidate_owners_hold(self):
        refs=[{"route":"/api/health","mapping_status":"reviewed_reference_domain_only",
               "invocation_owner_candidate":owner} for owner in ("server","other")]
        rows=evidence_matrix("server",(refs,[],[],[]))
        row=next(r for r in rows if r["capability_id"]=="master.health")
        self.assertIsNone(row["candidate_invocation_owner"])
        self.assertIn("invocation_owner_unresolved",row["gaps"])
        self.assertIn("prerequisite_owner_missing",row["gaps"])
