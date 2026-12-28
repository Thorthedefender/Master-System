import tempfile
import unittest
from pathlib import Path
from services.system.msc_master_coverage import audit_sources, coverage_report, source_refs, constant_route_refs


class OperationalCoverageTests(unittest.TestCase):
    def test_new_reference_within_known_domain_is_gap(self):
        sources={"server.py":'if path=="/api/master/status": pass\nif path=="/api/master/new-operation": pass'}
        rows,gaps,registry,stores=audit_sources("server",sources,{"server.py":["/api/master/status"]})
        by={r["route"]:r for r in rows}
        self.assertEqual(by["/api/master/status"]["mapping_status"],"reviewed_reference_domain_only")
        self.assertEqual(by["/api/master/new-operation"]["mapping_status"],"unmapped")
        self.assertIn("unmapped_route_reference",{g["reason"] for g in gaps})
        self.assertFalse(by["/api/master/status"]["recovery_verified"])

    def test_unknown_domain_and_missing_baseline_are_gaps(self):
        rows,gaps,_,_=audit_sources("server",{"server.py":'if path=="/api/unknown/new": pass'},
                                    {"server.py":["/api/unknown/new"]})
        self.assertTrue(any(g.get("route")=="/api/unknown/new" for g in gaps))
        rows,gaps,_,_=audit_sources("server_runtime",{}, {})
        self.assertEqual(len([g for g in gaps if g["reason"]=="source_or_review_baseline_unavailable"]),4)

    def test_catalog_and_store_ownership_crosscheck(self):
        rows,gaps,registry,stores=audit_sources("server",{"server.py":'if path=="/api/health": pass'},
                                              {"server.py":["/api/health"]})
        self.assertEqual([r["store"] for r in stores],["master.db"])
        self.assertTrue(next(r for r in registry if r["route"]=="/api/health")["source_reference_found"])
        self.assertTrue(any(g["reason"]=="catalog_route_reference_missing" for g in gaps))

    def test_actual_repository_report_bounded_and_honest(self):
        root=Path(__file__).resolve().parents[1]
        report=coverage_report("server_runtime",root,"limit=5")
        self.assertEqual(len(report["route_references"]),5)
        self.assertEqual(len(report["store_owners"]),25)
        self.assertGreater(report["reference_count"],100)
        self.assertFalse(report["complete_project_coverage"])
        self.assertFalse(report["live_invocation_verified"])
        self.assertTrue(report["dynamic_dispatch_unverified"])

    def test_invalid_queries_and_missing_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            for query in ("limit=0","limit=101","offset=-1","limit=1&limit=2","path=private"):
                with self.assertRaises(ValueError):
                    coverage_report("server",tmp,query)
            self.assertEqual(coverage_report("server",tmp)["status"],"gaps_detected")

    def test_imported_route_must_have_path_comparison(self):
        self.assertEqual(constant_route_refs("from fake import CONTRACT_PATH"),set())
        self.assertEqual(constant_route_refs("if u.path == CONTRACT_PATH: pass"),{"/api/master/runtime-contract"})
        _,gaps,_,_=audit_sources("server",{"server.py":"from fake import CONTRACT_PATH"},{"server.py":[]})
        self.assertTrue(any(g.get("route")=="/api/master/runtime-contract" and g["reason"]=="reviewed_reference_missing" for g in gaps))
