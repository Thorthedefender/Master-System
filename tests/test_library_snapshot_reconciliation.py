"""GAP-004 Library/Project inventory comparison fixtures."""
import unittest
from services.migrations.msc_library_snapshot_reconciliation import (
    MANIFEST_SCHEMA, reconcile_library_snapshot,
)


def record(item_id="id-1", **kw):
    return dict(item_id=item_id, content_sha256="a"*64, byte_length=10) | kw


def manifest(role, records=None, **kw):
    return dict(schema=MANIFEST_SCHEMA, role=role, project_id="project",
                identity_namespace="owner-established-common-ids",
                source_ref="local-owner-inventory",
                records=[record()] if records is None else records) | kw


def compare(library=None, project=None):
    return reconcile_library_snapshot(library_manifest=library, project_manifest=project)


def pair(left=None, right=None):
    return compare(manifest("HISTORICAL_LIBRARY_SNAPSHOT", left),
                   manifest("PROJECT_ATTACHMENT_EXPORT", right))


class LibrarySnapshotTests(unittest.TestCase):
    def test_no_inputs(self):
        r = compare()
        self.assertFalse(r["comparison_available"])
        self.assertEqual(r["gap_status"], "OPEN_HISTORICAL_LIBRARY_COVERAGE_LIMITATION")
        self.assertIsNone(r["library_inventory"])
        self.assertIsNone(r["project_inventory"])
        self.assertEqual(r["audit_reported_library_entry_count"], 494)
        self.assertFalse(r["audit_reported_count_verified"])
        self.assertIsNone(r["historical_project_item_count"])
        self.assertIsNone(r["historical_coverage_percentage"])

    def test_one_inventory_missing(self):
        r = compare(manifest("HISTORICAL_LIBRARY_SNAPSHOT"))
        self.assertEqual(r["comparisons"][0]["status"], "UNKNOWN_MISSING_COMPARABLE_INVENTORY")
        self.assertIsNone(r["project_inventory"])

    def test_empty_inventory_distinct_from_missing(self):
        r = pair([], [])
        self.assertTrue(r["comparison_available"])
        self.assertEqual(r["library_inventory"]["supplied_unique_item_count"], 0)
        self.assertFalse(r["historical_coverage_verified"])

    def test_matching_claims_not_verification(self):
        r = pair()
        self.assertEqual(r["comparisons"][0]["status"], "SUPPLIED_CONTENT_CLAIMS_MATCH")
        for key in ("historical_coverage_verified", "project_inventory_completeness_verified",
                    "identity_mapping_verified", "source_bytes_verified",
                    "source_authenticity_verified", "deletion_verified", "newness_verified"):
            self.assertFalse(r[key])

    def test_reported_count_is_not_closure(self):
        records = [record(str(i)) for i in range(494)]
        r = pair(records, records)
        self.assertEqual(r["library_inventory"]["supplied_unique_item_count"], 494)
        self.assertFalse(r["audit_reported_count_verified"])
        self.assertIsNone(r["historical_coverage_percentage"])
        self.assertFalse(r["historical_coverage_verified"])

    def test_library_only_not_deleted(self):
        r = pair(right=[])
        self.assertEqual(r["comparisons"][0]["status"], "ONLY_IN_SUPPLIED_LIBRARY_SNAPSHOT")
        self.assertFalse(r["deletion_verified"])

    def test_project_only_not_new(self):
        r = pair(left=[])
        self.assertEqual(r["comparisons"][0]["status"], "ONLY_IN_SUPPLIED_PROJECT_INVENTORY")
        self.assertFalse(r["newness_verified"])

    def test_equal_digest_different_id_not_match(self):
        r = pair(right=[record("id-2")])
        self.assertEqual([x["status"] for x in r["comparisons"]],
                         ["ONLY_IN_SUPPLIED_LIBRARY_SNAPSHOT", "ONLY_IN_SUPPLIED_PROJECT_INVENTORY"])

    def test_digest_conflict(self):
        self.assertEqual(pair(right=[record(content_sha256="b"*64)])["comparisons"][0]["status"],
                         "SUPPLIED_CONTENT_CLAIMS_CONFLICT")

    def test_size_conflict_even_with_unknown_hash(self):
        self.assertEqual(pair(right=[record(content_sha256=None, byte_length=20)])["comparisons"][0]["status"],
                         "SUPPLIED_CONTENT_CLAIMS_CONFLICT")

    def test_unknown_claim_not_match(self):
        self.assertEqual(pair(right=[record(byte_length=None)])["comparisons"][0]["status"],
                         "UNKNOWN_INCOMPLETE_CONTENT_CLAIMS")

    def test_cross_project_rejected(self):
        with self.assertRaises(ValueError):
            compare(manifest("HISTORICAL_LIBRARY_SNAPSHOT"),
                    manifest("PROJECT_ATTACHMENT_EXPORT", project_id="other"))

    def test_different_namespace_rejected(self):
        with self.assertRaises(ValueError):
            compare(manifest("HISTORICAL_LIBRARY_SNAPSHOT"),
                    manifest("PROJECT_ATTACHMENT_EXPORT", identity_namespace="other"))

    def test_invalid_duplicate_or_raw_claims_rejected(self):
        for records in ([record(), record()], [record(content_sha256="bad")],
                        [record(byte_length=True)], [record(raw_content="private")]):
            with self.subTest(records=records), self.assertRaises(ValueError):
                pair(right=records)
        with self.assertRaises(ValueError):
            compare(manifest("PROJECT_ATTACHMENT_EXPORT"))

    def test_canonical_claim_hash_order_independent(self):
        first = pair([record("a"), record("b")])["library_inventory"]
        second = pair([record("b"), record("a")])["library_inventory"]
        self.assertEqual(first["manifest_claim_sha256"], second["manifest_claim_sha256"])
        third = pair([record("a"), record("b", byte_length=11)])["library_inventory"]
        self.assertNotEqual(first["manifest_claim_sha256"], third["manifest_claim_sha256"])
