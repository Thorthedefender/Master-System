import sqlite3
import unittest

from services.ingest.msc_ingest_backlog_profile import (
    confidence_category, confidence_distribution, format_category, gate_category,
    review_gate_breakdown, source_format_breakdown,
)


class BacklogProfileTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.addCleanup(self.c.close)
        self.c.execute("CREATE TABLE artifacts(id TEXT PRIMARY KEY,status,disposition,media_type,confidence,reason,domain)")
        self.c.execute("CREATE TABLE artifact_workflow(artifact_id TEXT PRIMARY KEY,work_state,last_error)")

    def add(self, key, media, score, reason="", domain="knowledge", lane="REVIEW_REQUIRED", status="STAGED"):
        self.c.execute("INSERT INTO artifacts VALUES(?,?,?,?,?,?,?)", (key,status,lane,media,score,reason,domain))

    def test_format_fixture_totals_and_redaction(self):
        for i, media in enumerate(("application/zip", "text/plain; charset=utf-8", "application/octet-stream", "application/json", "application/pdf", "image/png", "private/secret", None)):
            self.add(str(i), media, .5)
        self.add("retired", "application/zip", .5, status="APPROVED")
        counts = source_format_breakdown(self.c)["counts"]
        self.assertEqual({r["format"]:r["artifacts"] for r in counts}, {"archive":1,"text":1,"binary":1,"structured_text":1,"document":1,"image":1,"unknown":2})
        self.assertNotIn("private/secret", str(counts))
        self.assertEqual(format_category("application/x-tar"), "archive")
        self.assertEqual(format_category("invalid"), "unknown")

    def test_confidence_boundaries_and_invalid(self):
        values = (0,.249,.25,.499,.50,.749,.75,.899,.90,1,None,-.1,1.01,float("inf"),"0.99")
        for i,value in enumerate(values):
            self.add(str(i), "text/plain", value)
        counts = confidence_distribution(self.c)["counts"]
        self.assertEqual({r["bin"]:r["artifacts"] for r in counts}, {"0_to_lt_0.25":2,"0.25_to_lt_0.50":2,"0.50_to_lt_0.75":2,"0.75_to_lt_0.90":2,"0.90_to_1":2,"missing":1,"invalid":4})
        self.assertEqual(confidence_category(float("nan")), "invalid")
        self.assertEqual(confidence_category(True), "invalid")

    def test_protection_precedes_other_reasons(self):
        self.assertEqual(gate_category("manifest requested review", "REVIEW_REQUIRED", "medical"), "protected_policy_review")
        self.assertEqual(gate_category("calibration always requires review", "REVIEW_REQUIRED"), "protected_policy_review")
        self.assertEqual(gate_category("person attribution unresolved", "REVIEW_REQUIRED"), "attribution_review")
        self.assertEqual(gate_category("no confident route marker", "QUARANTINE"), "routing_uncertainty")
        self.assertEqual(gate_category("manifest requested review", "REVIEW_REQUIRED"), "explicit_owner_review")
        self.assertEqual(gate_category("unknown secret", "QUARANTINE"), "unresolved_gate")

    def test_workflow_errors_independent_of_protected_gate(self):
        self.add("p", "text/plain", .99, "manifest requested review", "medical")
        self.add("q", "text/plain", .1, "no confident route marker", lane="QUARANTINE")
        self.add("u", None, None, "secret note")
        self.c.executemany("INSERT INTO artifact_workflow VALUES(?,?,?)", [("p","dead_letter","private error"),("q","blocked","")])
        r = review_gate_breakdown(self.c)
        self.assertEqual(sum(x["artifacts"] for x in r["counts"]), 3)
        self.assertEqual(sum(x["artifacts"] for x in r["workflow_errors"]["counts"]), 3)
        self.assertIn("protected_policy_review", {x["gate"] for x in r["counts"]})
        self.assertIn("blocked_with_recorded_error", {x["condition"] for x in r["workflow_errors"]["counts"]})
        self.assertIn("blocked_without_recorded_error", {x["condition"] for x in r["workflow_errors"]["counts"]})
        self.assertNotIn("private error", str(r))
        self.assertNotIn("secret note", str(r))
        self.assertFalse(r["automatic_approval_permitted"])

    def test_legacy_schema_and_empty_queue(self):
        self.assertEqual(source_format_breakdown(self.c)["counts"], [])
        self.c.execute("DROP TABLE artifacts")
        self.c.execute("CREATE TABLE artifacts(status,disposition,reason)")
        self.c.execute("INSERT INTO artifacts VALUES('STAGED','REVIEW_REQUIRED','unknown')")
        self.assertFalse(source_format_breakdown(self.c)["available"])
        self.assertFalse(confidence_distribution(self.c)["available"])
        r = review_gate_breakdown(self.c)
        self.assertFalse(r["domain_fallback_available"])
        self.assertFalse(r["workflow_errors"]["available"])
        self.assertEqual(r["counts"][0]["gate"], "unresolved_gate")


if __name__ == "__main__":
    unittest.main()
