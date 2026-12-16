"""GAP-002 owner-visible configuration comparison fixtures."""
import unittest
from services.migrations.msc_project_instruction_reconciliation import (
    MANIFEST_SCHEMA, reconcile_project_instructions,
)

KIND = "OWNER_VISIBLE_PROJECT_INSTRUCTIONS"
CONFIG = "OWNER_VISIBLE_PROJECT_CONFIGURATION"


def record(kind=KIND, **kw):
    return dict(kind=kind, content_sha256="a"*64, byte_length=100) | kw


def manifest(role, records=None, **kw):
    return dict(schema=MANIFEST_SCHEMA, role=role, project_id="p",
                source_ref="local-owner-capture",
                records=[record()] if records is None else records) | kw


def compare(a=None, b=None):
    return reconcile_project_instructions(audit_manifest=a, owner_manifest=b)


class InstructionReconciliationTests(unittest.TestCase):
    def status(self, item, kind=KIND):
        return next(r["status"] for r in item["comparisons"] if r["kind"] == kind)

    def test_no_inputs(self):
        item = compare()
        self.assertEqual(item["gap_status"], "OPEN_CONFIGURATION_ACCESS_LIMITATION")
        self.assertEqual(self.status(item), "UNKNOWN_MISSING_COMPARABLE_SOURCE")
        self.assertFalse(item["complete_instruction_inventory_verified"])

    def test_matching_claims_not_parity(self):
        item = compare(manifest("AUDIT_BASELINE"), manifest("OWNER_VISIBLE_CAPTURE"))
        self.assertEqual(self.status(item), "SUPPLIED_CLAIMS_MATCH")
        self.assertFalse(item["configuration_parity_verified"])
        self.assertFalse(item["behavioral_parity_verified"])
        self.assertFalse(item["source_bytes_verified"])

    def test_digest_difference(self):
        item = compare(manifest("AUDIT_BASELINE"),
                       manifest("OWNER_VISIBLE_CAPTURE", [record(content_sha256="b"*64)]))
        self.assertEqual(self.status(item), "SUPPLIED_CLAIMS_DIFFER")

    def test_known_length_difference_with_unknown_digest(self):
        item = compare(manifest("AUDIT_BASELINE"),
                       manifest("OWNER_VISIBLE_CAPTURE", [record(content_sha256=None, byte_length=2)]))
        self.assertEqual(self.status(item), "SUPPLIED_CLAIMS_DIFFER")

    def test_missing_claim_not_equal(self):
        item = compare(manifest("AUDIT_BASELINE", [record(content_sha256=None)]),
                       manifest("OWNER_VISIBLE_CAPTURE", [record(content_sha256=None)]))
        self.assertEqual(self.status(item), "UNKNOWN_INCOMPLETE_CLAIMS")

    def test_missing_kind_not_absence(self):
        item = compare(manifest("AUDIT_BASELINE"), manifest("OWNER_VISIBLE_CAPTURE"))
        self.assertEqual(self.status(item, CONFIG), "UNKNOWN_MISSING_COMPARABLE_SOURCE")

    def test_hidden_platform_kind_rejected(self):
        for kind in ("HIDDEN_SYSTEM_PROMPT", "PLATFORM_INSTRUCTIONS"):
            with self.assertRaises(ValueError):
                compare(manifest("AUDIT_BASELINE", [record(kind)]))

    def test_instruction_text_rejected(self):
        with self.assertRaises(ValueError):
            compare(manifest("AUDIT_BASELINE", [record(text="not accepted")]))

    def test_duplicate_kind_rejected(self):
        with self.assertRaises(ValueError):
            compare(manifest("AUDIT_BASELINE", [record(), record()]))

    def test_mismatched_project_rejected(self):
        with self.assertRaises(ValueError):
            compare(manifest("AUDIT_BASELINE"),
                    manifest("OWNER_VISIBLE_CAPTURE", project_id="other"))

    def test_invalid_digest_or_length_rejected(self):
        for r in (record(content_sha256="bad"), record(byte_length=-1), record(byte_length=True)):
            with self.assertRaises(ValueError):
                compare(manifest("AUDIT_BASELINE", [r]))

    def test_read_only_and_no_hidden_scope(self):
        item = compare()
        self.assertFalse(item["instruction_text_executed"])
        self.assertFalse(item["destination_configuration_mutated"])
        self.assertFalse(item["source_state_mutated"])
        self.assertEqual(item["hidden_or_platform_instruction_scope"], "OUT_OF_SCOPE_NOT_RECOVERED")


if __name__ == "__main__":
    unittest.main()
