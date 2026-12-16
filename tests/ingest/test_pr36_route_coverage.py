import json
import sqlite3
import unittest
from services.ingest.msc_ingest_classifier import classify_artifact
from services.ingest.msc_ingest_route_contract import (
    ROUTING_DESTINATIONS, builtin_destination, validate_owner_route, route_trace,
)
from services.ingest.msc_ingest_extraction_coverage import extraction_coverage
from services.ingest.msc_ingest_backlog_profile import extraction_coverage_breakdown


class RouteCoverageTests(unittest.TestCase):
    def test_unknown_and_malformed_destinations_never_auto_stage(self):
        for route in ("nonsense/fixture", "../growth/fixture", "financial/fixture", "/growth/fixture"):
            result = classify_artifact("people/fixture/growth.json", hints={"destination": route})
            # A valid protected domain can also conflict with the observed domain.
            if route == "financial/fixture":
                self.assertEqual(result.routing_status, "unresolved_conflict")
                self.assertEqual(result.proposed_route, "review/routing-conflict")
            else:
                self.assertEqual(result.routing_status, "unresolved_unsupported_destination")
                self.assertEqual(result.proposed_route, "review/unsupported-destination")
            self.assertEqual(result.disposition, "REVIEW_REQUIRED")
            with self.assertRaises(ValueError):
                validate_owner_route(route)

    def test_every_builtin_destination_has_owner_contract(self):
        for name, contract in ROUTING_DESTINATIONS.items():
            self.assertTrue(contract["owner_decision_required_for_reroute"])
            self.assertFalse(contract["authoritative_write_permitted"])
            if name == "unclassified":
                route = "review/unclassified"
            elif name == "calibration":
                route = "calibration/candidates"
            elif contract.get("candidate"):
                route = name + "/candidates/fixture"
            else:
                route = name + "/fixture"
            self.assertEqual(builtin_destination(route), name)
            validate_owner_route(route)
        validate_owner_route("system/fixture", ["system/fixture"])
        with self.assertRaises(ValueError):
            validate_owner_route("system/fixture-other", ["system/fixture"])

    def test_trace_is_deterministic_and_redacted(self):
        result = classify_artifact("people/secretfixture/growth.json",
                                   sample_text="private fixture payload")
        trace = route_trace(result, observed=result.observed_domain_codes)
        self.assertEqual(trace, route_trace(result, observed=result.observed_domain_codes))
        self.assertNotIn("secretfixture", json.dumps(trace))
        self.assertNotIn("private fixture payload", json.dumps(trace))
        self.assertFalse(trace["authorization_granted"])
        receipt = result.receipt()
        self.assertEqual(json.loads(json.dumps(receipt)), receipt)

    def test_extraction_coverage_and_review_are_independent(self):
        cases = [
            ("a.json", "application/json", {"status": "parsed", "parser": "json"}, "structured_parsed"),
            ("a.csv", "text/csv", {"status": "profiled", "parser": "text-profile"}, "profile_only"),
            ("a.pdf", "application/pdf", {"status": "not_applicable"}, "unsupported"),
            ("a.json", "application/json", {"status": "parse_failed_profiled"}, "parse_failed"),
            ("a.json", "application/json", {"status": "deferred_too_large"}, "deferred"),
        ]
        with sqlite3.connect(":memory:") as conn:
            conn.execute("CREATE TABLE artifacts(status,disposition,metadata_json)")
            for path, mime, analysis, expected in cases:
                receipt = extraction_coverage(path, mime, analysis)
                self.assertEqual(receipt["coverage"], expected)
                self.assertFalse(receipt["review_decision_changed"])
                conn.execute("INSERT INTO artifacts VALUES(?,?,?)",
                             ("STAGED", "REVIEW_REQUIRED", json.dumps({"extraction_coverage": receipt})))
            conn.execute("INSERT INTO artifacts VALUES('STAGED','QUARANTINE','malformed')")
            result = extraction_coverage_breakdown(conn)
            self.assertEqual(sum(row["artifacts"] for row in result["counts"]), 6)
            self.assertIn("unknown_legacy", {row["coverage"] for row in result["counts"]})


if __name__ == "__main__":
    unittest.main()
