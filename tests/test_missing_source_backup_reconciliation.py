"""GAP-003 deleted-source backup comparison fixtures."""
import unittest
from services.migrations.msc_missing_source_backup_reconciliation import (
    MANIFEST_SCHEMA, reconcile_missing_source_backups,
)


def record(kind="FILE", item_id="id-1", **kw):
    return dict(kind=kind, item_id=item_id, content_sha256="a"*64, byte_length=10) | kw


def manifest(role, records=None, **kw):
    return dict(schema=MANIFEST_SCHEMA, role=role, project_id="project",
                source_ref="local-owner-manifest",
                records=[record()] if records is None else records) | kw


def compare(missing=None, backup=None):
    return reconcile_missing_source_backups(missing_manifest=missing, backup_manifest=backup)


def pair(left=None, right=None):
    return compare(manifest("MISSING_REFERENCE_INVENTORY", left),
                   manifest("OWNER_HELD_BACKUP", right))


class MissingBackupTests(unittest.TestCase):
    def test_no_inputs(self):
        r = compare()
        self.assertFalse(r["comparison_available"])
        self.assertEqual(r["comparisons"], [])
        self.assertIsNone(r["deleted_item_count"])
        self.assertIsNone(r["unrecovered_item_count"])
        self.assertEqual(r["gap_status"], "OPEN_DELETED_SOURCE_RECOVERY_LIMITATION")

    def test_missing_backup_manifest(self):
        r = compare(manifest("MISSING_REFERENCE_INVENTORY"))
        self.assertEqual(r["comparisons"][0]["status"], "UNKNOWN_MISSING_COMPARABLE_MANIFEST")

    def test_match_not_recovery(self):
        r = pair()
        self.assertEqual(r["comparisons"][0]["status"], "BACKUP_CANDIDATE_CLAIMS_MATCH")
        for key in ("deletion_verified", "source_bytes_verified", "source_authenticity_verified",
                    "recovery_verified", "inventory_completeness_verified"):
            self.assertFalse(r[key])

    def test_missing_from_backup_not_deletion(self):
        r = pair(right=[])
        self.assertEqual(r["comparisons"][0]["status"], "UNKNOWN_NOT_LISTED_IN_SUPPLIED_BACKUP")
        self.assertFalse(r["deletion_verified"])

    def test_backup_only(self):
        self.assertEqual(pair(left=[])["comparisons"][0]["status"],
                         "BACKUP_REFERENCE_NOT_IN_MISSING_INVENTORY")

    def test_digest_conflict(self):
        self.assertEqual(pair(right=[record(content_sha256="b"*64)])["comparisons"][0]["status"],
                         "BACKUP_CLAIMS_CONFLICT")

    def test_known_size_conflict_with_unknown_hash(self):
        self.assertEqual(pair(right=[record(content_sha256=None, byte_length=20)])["comparisons"][0]["status"],
                         "BACKUP_CLAIMS_CONFLICT")

    def test_unknown_claim_not_match(self):
        self.assertEqual(pair(right=[record(content_sha256=None)])["comparisons"][0]["status"],
                         "UNKNOWN_INCOMPLETE_CLAIMS")

    def test_kind_identity_separation(self):
        r = pair(right=[record(kind="CONVERSATION")])
        self.assertEqual([x["status"] for x in r["comparisons"]],
                         ["BACKUP_REFERENCE_NOT_IN_MISSING_INVENTORY",
                          "UNKNOWN_NOT_LISTED_IN_SUPPLIED_BACKUP"])

    def test_cross_project_rejected(self):
        with self.assertRaises(ValueError):
            compare(manifest("MISSING_REFERENCE_INVENTORY"),
                    manifest("OWNER_HELD_BACKUP", project_id="other"))

    def test_duplicate_reference_rejected(self):
        with self.assertRaises(ValueError):
            pair(right=[record(), record()])

    def test_malformed_or_raw_claims_rejected(self):
        for item in (record(content_sha256="bad"), record(byte_length=True),
                     record(kind="UNKNOWN"), record(raw_content="private")):
            with self.subTest(item=item), self.assertRaises(ValueError):
                pair(right=[item])
        with self.assertRaises(ValueError):
            compare(manifest("OWNER_HELD_BACKUP"))
