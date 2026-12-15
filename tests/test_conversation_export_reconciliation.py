"""GAP-001 bounded reconciliation; no fabricated project-wide denominator."""
import unittest
from services.migrations.msc_conversation_export_reconciliation import (
    reconcile_conversation_exports, MANIFEST_SCHEMA,
)


def row(key="a", **kw):
    return dict(conversation_id=key, title="title",
                created_at="2026-09-17T00:00:00+00:00",
                updated_at="2026-09-18T00:00:00+00:00", content_sha256="b"*64, **{}) | kw


def manifest(role, records=None, **kw):
    return dict(schema=MANIFEST_SCHEMA, role=role, project_id="p",
                source_ref="owner-local", source_sha256="a"*64,
                records=[row()] if records is None else records) | kw


def compare(left=None, right=None):
    return reconcile_conversation_exports(audit_manifest=left, export_manifest=right)


class ConversationReconciliationTests(unittest.TestCase):
    def test_absence_is_unknown_not_zero(self):
        item = compare()
        self.assertIsNone(item["raw_project_conversation_total"])
        self.assertIsNone(item["audit_supplied_count"])
        self.assertIsNone(item["comparison"])
        self.assertEqual(item["gap_status"], "OPEN_SOURCE_ACCESS_BLOCKER")

    def test_one_manifest_does_not_compare(self):
        item = compare(manifest("AUDIT_BASELINE"))
        self.assertEqual(item["audit_supplied_count"], 1)
        self.assertIsNone(item["comparison"])

    def test_equal_is_not_exhaustive(self):
        item = compare(manifest("AUDIT_BASELINE"), manifest("OWNER_SUPPLIED_EXPORT"))
        self.assertTrue(item["comparison"]["all_supplied_rows_match"])
        self.assertFalse(item["exhaustive_raw_chat_coverage_verified"])
        self.assertFalse(item["source_bytes_verified"])
        self.assertIsNone(item["raw_project_coverage_percent"])

    def test_new_and_missing_ids_are_not_deletion(self):
        item = compare(manifest("AUDIT_BASELINE", [row("a"), row("b")]),
                       manifest("OWNER_SUPPLIED_EXPORT", [row("a"), row("c")]))
        self.assertEqual(item["comparison"]["audit_only_ids"], ["b"])
        self.assertEqual(item["comparison"]["export_only_ids"], ["c"])
        self.assertFalse(item["comparison"]["missing_id_means_deleted"])

    def test_diff_fields(self):
        item = compare(manifest("AUDIT_BASELINE"),
                       manifest("OWNER_SUPPLIED_EXPORT", [row(title="changed", content_sha256="c"*64)]))
        self.assertEqual(item["comparison"]["shared_field_comparison"][0]["different_fields"],
                         ["title", "content_sha256"])

    def test_unknown_is_not_matching(self):
        item = compare(manifest("AUDIT_BASELINE", [row(content_sha256=None)]),
                       manifest("OWNER_SUPPLIED_EXPORT", [row(content_sha256=None)]))
        self.assertFalse(item["comparison"]["all_supplied_rows_match"])
        self.assertEqual(item["comparison"]["shared_field_comparison"][0]["unknown_fields"],
                         ["content_sha256"])

    def test_empty_manifests_not_coverage(self):
        item = compare(manifest("AUDIT_BASELINE", []), manifest("OWNER_SUPPLIED_EXPORT", []))
        self.assertFalse(item["comparison"]["all_supplied_rows_match"])
        self.assertIsNone(item["raw_project_conversation_total"])

    def test_duplicate_id_rejected(self):
        with self.assertRaises(ValueError):
            compare(manifest("AUDIT_BASELINE", [row(), row()]))

    def test_cross_project_rejected(self):
        with self.assertRaises(ValueError):
            compare(manifest("AUDIT_BASELINE"), manifest("OWNER_SUPPLIED_EXPORT", project_id="other"))

    def test_bad_hash_or_naive_time_rejected(self):
        for record in (row(content_sha256="not-a-hash"), row(created_at="2026-09-17T00:00:00")):
            with self.assertRaises(ValueError):
                compare(manifest("AUDIT_BASELINE", [record]))

    def test_raw_payload_not_accepted(self):
        with self.assertRaises(ValueError):
            compare(manifest("AUDIT_BASELINE", [row(raw_text="private text")]))

    def test_no_output_contains_title_or_source_content(self):
        item = compare(manifest("AUDIT_BASELINE", [row(title="private-original")]),
                       manifest("OWNER_SUPPLIED_EXPORT", [row(title="private-other")]))
        self.assertNotIn("private-original", str(item))
        self.assertNotIn("private-other", str(item))
        self.assertFalse(item["source_evidence_created"])
        self.assertFalse(item["source_state_mutated"])


if __name__ == "__main__":
    unittest.main()
