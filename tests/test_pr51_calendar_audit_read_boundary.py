"""Read-only Calendar audit on disposable stores; never create or repair."""
from contextlib import closing
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch

import test_pr51_calendar_audit_receipts as fixture
from services.calendar.msc_calendar_store import MANAGED_CONNECTION_LIMIT


class CalendarAuditReadBoundaryTests(unittest.TestCase):
    setUp=fixture.CalendarAuditReceiptTests.setUp
    event=fixture.CalendarAuditReceiptTests.event

    def test_missing_database_held_without_creating_new_store(self):
        self.event()
        retained=self.path.with_name("retained.sqlite3")
        self.path.rename(retained)
        before=retained.read_bytes()
        result=self.store.audit_integrity()
        self.assertEqual(result["status"],"held")
        self.assertEqual(result["reason"],"audit_review_unavailable")
        self.assertIsNone(result["checked_receipts"])
        self.assertFalse(self.path.exists())
        self.assertEqual(retained.read_bytes(),before)

    def test_review_cannot_use_writable_connection(self):
        self.event()
        before=self.path.read_bytes()
        original=self.store._audit_review
        def inspect(con,expected_head):
            self.assertEqual(con.execute("PRAGMA query_only").fetchone()[0],1)
            with self.assertRaises(sqlite3.Error):
                con.execute("UPDATE calendar_events_audit SET payload_json='{}'")
            return original(con,expected_head)
        with patch.object(self.store,"_audit_review",side_effect=inspect):
            result=self.store.audit_integrity()
        self.assertEqual(result["status"],"consistent_receipts")
        self.assertFalse(result["grants_authority"])
        self.assertEqual(self.path.read_bytes(),before)

    def test_review_does_not_change_journal_mode(self):
        self.event()
        with closing(sqlite3.connect(self.path)) as con:
            self.assertEqual(con.execute("PRAGMA journal_mode=DELETE").fetchone()[0],"delete")
        before=self.path.read_bytes()
        result=self.store.audit_integrity()
        self.assertEqual(result["status"],"consistent_receipts")
        with closing(sqlite3.connect(self.path)) as con:
            self.assertEqual(con.execute("PRAGMA journal_mode").fetchone()[0],"delete")
        self.assertEqual(self.path.read_bytes(),before)

    def test_invalid_expected_head_does_not_open_any_store(self):
        with patch("sqlite3.connect", side_effect=AssertionError("must not open")):
            self.assertEqual(self.store.audit_integrity("private fixture marker")["reason"],"invalid_expected_head")

    def test_missing_schema_holds_unknown_without_repair(self):
        with closing(self.store.connect()) as con, con:
            con.execute("DROP TABLE calendar_audit_receipts")
        before=self.path.read_bytes()
        result=self.store.audit_integrity()
        self.assertEqual(result["reason"],"audit_review_unavailable")
        self.assertIsNone(result["checked_receipts"])
        self.assertEqual(self.path.read_bytes(),before)

    def test_capacity_denial_releases_no_other_slots(self):
        for _ in range(MANAGED_CONNECTION_LIMIT):
            self.assertTrue(self.store._connection_slots.acquire(blocking=False))
        try:
            result=self.store.audit_integrity()
            self.assertEqual(result["reason"],"audit_review_unavailable")
            self.assertIsNone(result["checked_receipts"])
            self.assertEqual(self.store.connection_diagnostics()["capacity_denials"],1)
        finally:
            for _ in range(MANAGED_CONNECTION_LIMIT):
                self.store._connection_slots.release()
        self.assertEqual(self.store.audit_integrity()["status"],"consistent_receipts")
        self.assertEqual(self.store.connection_diagnostics()["active"],0)
