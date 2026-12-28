"""Disposable database checks for manual review declarations, never actions."""
import hashlib
from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.system import msc_manual_incident_history as ledger

INCIDENT = "1"*32
OTHER = "2"*32
STATES = ("DETECTED", "TRIAGED", "CONTAINED", "RECOVERED", "VERIFIED")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class ManualIncidentHistoryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "review.sqlite"
        self.connection = sqlite3.connect(self.path)
        self.addCleanup(self.connection.close)
        ledger.initialize(self.connection)

    def append(self, revision, incident=INCIDENT, **overrides):
        args = dict(expected_revision=revision, declared_state=STATES[revision],
                    review_digest=digest(f"review-{revision}"))
        if revision == 4:
            args["declared_postcondition_digest"] = digest("postcondition")
        args.update(overrides)
        return ledger.append_review(self.connection, incident, **args)

    def test_complete_manual_history_persists_on_reopen_without_verification_claim(self):
        for revision in range(5):
            self.assertFalse(self.append(revision).independently_verified)
        with closing(sqlite3.connect(self.path)) as reopened:
            records = ledger.history(reopened, INCIDENT)
            self.assertEqual(tuple(row.declared_state for row in records), STATES)
            self.assertEqual(tuple(row.revision for row in records), (1,2,3,4,5))
            self.assertFalse(records[-1].independently_verified)

    def test_cannot_skip_or_reopen_without_reviewed_revision(self):
        with self.assertRaisesRegex(ValueError, "STALE_INCIDENT_REVISION"):
            self.append(2)
        for revision in range(5):
            self.append(revision)
        with self.assertRaisesRegex(ValueError, "STALE_INCIDENT_REVISION"):
            self.append(0)
        self.assertEqual(len(ledger.history(self.connection, INCIDENT)), 5)

    def test_recovered_is_not_verified_and_requires_distinct_postcondition(self):
        for revision in range(4):
            self.append(revision)
        for evidence in (None, digest("review-4"), "not-a-digest"):
            with self.subTest(evidence=evidence):
                with self.assertRaisesRegex(ValueError, "DISTINCT_DECLARED_POSTCONDITION_REQUIRED"):
                    self.append(4, declared_postcondition_digest=evidence)
        rows = ledger.history(self.connection, INCIDENT)
        self.assertEqual(rows[-1].declared_state, "RECOVERED")
        self.assertFalse(rows[-1].independently_verified)

    def test_stale_second_connection_does_not_replace_record(self):
        with closing(sqlite3.connect(self.path)) as second:
            before = ledger.history(second, INCIDENT)
            self.assertEqual(before, ())
            first = self.append(0)
            with self.assertRaisesRegex(ValueError, "STALE_INCIDENT_REVISION"):
                ledger.append_review(second, INCIDENT, expected_revision=0,
                                     declared_state="DETECTED", review_digest=digest("second"))
            self.assertEqual(ledger.history(second, INCIDENT), (first,))

    def test_other_incident_history_is_independent(self):
        self.append(0)
        self.append(0, OTHER)
        self.append(1)
        self.assertEqual(len(ledger.history(self.connection, INCIDENT)), 2)
        self.assertEqual(len(ledger.history(self.connection, OTHER)), 1)

    def test_reused_receipt_and_malformed_revision_preserve_history(self):
        first = self.append(0)
        with self.assertRaisesRegex(ValueError, "REVIEW_RECEIPT_REUSED"):
            self.append(1, review_digest=first.review_digest)
        for bad in (True, 1.0, "1", -1):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "INVALID_REVIEW_RECORD"):
                    self.append(1, expected_revision=bad)
        self.assertEqual(ledger.history(self.connection, INCIDENT), (first,))

    def test_existing_table_and_caller_transaction_are_not_changed(self):
        first = self.append(0)
        with self.assertRaisesRegex(ValueError, "REVIEW_DATABASE_NOT_EMPTY"):
            ledger.initialize(self.connection)
        self.connection.execute("BEGIN")
        with self.assertRaisesRegex(ValueError, "DEDICATED_IDLE_REVIEW_CONNECTION_REQUIRED"):
            self.append(1)
        self.assertTrue(self.connection.in_transaction)
        self.connection.rollback()
        self.assertEqual(ledger.history(self.connection, INCIDENT), (first,))

    def test_inconsistent_existing_history_holds_without_rewriting(self):
        self.append(0)
        self.connection.execute(
            "UPDATE manual_incident_review SET declared_state='TRIAGED' WHERE incident_id=?",
            (INCIDENT,))
        self.connection.commit()
        with self.assertRaisesRegex(ValueError, "INCIDENT_HISTORY_INCONSISTENT"):
            self.append(1)
        self.assertEqual(self.connection.execute(
            "SELECT declared_state FROM manual_incident_review").fetchone(), ("TRIAGED",))


if __name__ == "__main__":
    unittest.main()
