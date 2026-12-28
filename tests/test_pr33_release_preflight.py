import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_pr33_release_preflight import GATES, MANIFEST_SCHEMA, review_release


class ReleasePreflightTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.build = "a"*40
        rows = []
        for n in range(544):
            tag = (f"LT-AUDIT-MIG-{n+1:03d}" if n < 261 else
                   f"GAP-{n-274:03d}" if 275 <= n <= 296 else
                   f"LT-FS03-CAP-{n-60:03d}" if 322 <= n <= 543 else "other")
            rows.append(f'- [{" " if n == 316 else "x"}] **{n:02d} — {tag}**')
        self.ledger = "\n".join(rows)
        self.inventory = json.dumps({"records": [
            {"path": str(i), "file_id": str(i)} for i in range(569)]}).encode()
        self.pat = [{"id": f"PAT-{i:03d}", "domain": "ABCDEFGHIJKL"[(i-1)//10],
                     "criticality": "REQUIRED" if 61 <= i <= 80 or 91 <= i <= 100 else "BLOCKING"} for i in range(1,121)]
        self.manifest = {"schema": MANIFEST_SCHEMA, "project_id": "Learning Thor", "records": []}
        for gate in GATES:
            data = gate.encode()
            ref = gate + ".txt"
            (self.root / ref).write_bytes(data)
            self.manifest["records"].append({
                "gate_id": gate, "tested_build_commit": self.build,
                "source_lock_sha256": hashlib.sha256(self.inventory).hexdigest(),
                "reported_result": "PASS", "receipt_ref": ref,
                "receipt_sha256": hashlib.sha256(data).hexdigest()})

    def review(self):
        return review_release(build_ledger=self.ledger, coverage_ledger="",
                              inventory_bytes=self.inventory, pat_rows=self.pat,
                              expected_build_commit=self.build, evidence_root=self.root,
                              manifest=self.manifest)

    def test_only_tx316_open_not_circular_prerequisite(self):
        result = self.review()
        self.assertTrue(result["all_prerequisite_claims_present_for_owner_review"])
        self.assertTrue(result["transaction_316_open"])
        self.assertFalse(result["release_authorized"])
        self.assertFalse(result["final_full_scope_workflow_pass_verified"])

    def test_prior_open_blocks_even_all_claims_match(self):
        self.ledger = self.ledger.replace("- [x] **310", "- [ ] **310")
        result = self.review()
        self.assertEqual(result["open_prerequisite_transactions"], [310])
        self.assertFalse(result["all_prerequisite_claims_present_for_owner_review"])

    def test_no_manifest_blocks(self):
        self.manifest = None
        result = self.review()
        self.assertEqual(result["matching_prerequisite_claim_count"], 0)
        self.assertEqual(result["status"], "BLOCKED")

    def test_stale_build_and_lock(self):
        row = self.manifest["records"][0]
        row["tested_build_commit"] = "b"*40
        row["source_lock_sha256"] = "c"*64
        self.assertEqual(self.review()["gates"][0]["issues"],
                         ["TESTED_BUILD_MISMATCH", "SOURCE_LOCK_MISMATCH"])

    def test_changed_receipt_bytes(self):
        row = self.manifest["records"][0]
        (self.root / row["receipt_ref"]).write_bytes(b"changed")
        self.assertIn("RECEIPT_BYTES_NOT_VERIFIED", self.review()["gates"][0]["issues"])

    def test_duplicate_gate_rejected(self):
        self.manifest["records"][-1] = self.manifest["records"][0]
        with self.assertRaises(ValueError):
            self.review()

    def test_missing_resource_gate_blocks(self):
        self.manifest["records"] = [r for r in self.manifest["records"] if r["gate_id"] != "TX315_ACCEPTANCE"]
        self.assertFalse(self.review()["all_prerequisite_claims_present_for_owner_review"])

    def test_structural_defect_blocks(self):
        self.ledger += "\n" + self.ledger.splitlines()[0]
        self.assertFalse(self.review()["all_prerequisite_claims_present_for_owner_review"])


if __name__ == "__main__":
    unittest.main()
