"""PR37-373: two real SQLite connections and bounded health diagnostics."""
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from services.storage.msc_sqlite import (
    durable_connect, sqlite_health, sqlite_contention_code,
    HEALTH_BUSY_TIMEOUT_MS, MAX_BUSY_TIMEOUT_MS, verify_connection_policy,
)

class SQLiteContentionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "fixture.db"

    def test_competing_wal_writer_is_bounded_and_committed_rows_preserved(self):
        with closing(durable_connect(self.path,busy_timeout_ms=25)) as first, closing(durable_connect(self.path,busy_timeout_ms=25)) as second:
            with first:
                first.execute("CREATE TABLE fixture(value TEXT)")
                first.execute("INSERT INTO fixture VALUES ('known-good')")
            first.execute("BEGIN IMMEDIATE")
            first.execute("INSERT INTO fixture VALUES ('first-writer')")
            start=time.monotonic()
            with self.assertRaises(sqlite3.Error) as held:
                second.execute("INSERT INTO fixture VALUES ('must-not-insert')")
            self.assertEqual(sqlite_contention_code(held.exception),"sqlite_busy")
            self.assertLess(time.monotonic()-start,1)
            second.rollback()
            first.commit()
            self.assertEqual([r[0] for r in second.execute("SELECT value FROM fixture ORDER BY rowid")],
                             ["known-good","first-writer"])
            with second:
                second.execute("INSERT INTO fixture VALUES ('manual-later-write')")
            self.assertEqual([r[0] for r in first.execute("SELECT value FROM fixture ORDER BY rowid")],
                             ["known-good","first-writer","manual-later-write"])

    def test_read_health_reports_exclusive_lock_and_recovers_without_retry(self):
        with closing(sqlite3.connect(self.path)) as writer:
            with writer:
                writer.execute("CREATE TABLE fixture(value TEXT)")
                writer.execute("INSERT INTO fixture VALUES ('committed')")
            writer.execute("BEGIN EXCLUSIVE")
            writer.execute("INSERT INTO fixture VALUES ('uncommitted')")
            result=sqlite_health(self.path,busy_timeout_ms=25)
            self.assertFalse(result["ok"])
            self.assertEqual(result["error"],"sqlite_busy")
            self.assertEqual(result["contention"]["status"],"observed")
            self.assertEqual(result["contention"]["wait_budget_ms"],25)
            self.assertEqual(result["contention"]["wait_budget_scope"],"per_sqlite_lock_wait")
            self.assertEqual(result["contention"]["retry_attempts"],0)
            self.assertLess(result["contention"]["elapsed_ms"],1000)
            self.assertFalse(result["contention"]["write_lock_checked"])
            writer.rollback()
            result=sqlite_health(self.path,busy_timeout_ms=25)
            self.assertTrue(result["ok"])
            self.assertEqual(result["contention"]["status"],"none_observed")
            self.assertEqual(writer.execute("SELECT value FROM fixture").fetchall(),[("committed",)])

    def test_wal_read_while_writer_active_never_claims_write_availability(self):
        with closing(durable_connect(self.path,busy_timeout_ms=50)) as writer:
            with writer:
                writer.execute("CREATE TABLE fixture(value TEXT)")
                writer.execute("INSERT INTO fixture VALUES ('committed')")
            writer.execute("BEGIN IMMEDIATE")
            writer.execute("INSERT INTO fixture VALUES ('uncommitted')")
            report=sqlite_health(self.path,busy_timeout_ms=50)
            self.assertTrue(report["ok"])
            self.assertFalse(report["contention"]["write_lock_checked"])
            self.assertEqual(report["contention"]["status"],"none_observed")
            writer.rollback()

    def test_overlarge_busy_setting_is_capped_and_default_health_short(self):
        with closing(durable_connect(self.path,timeout=100,busy_timeout_ms=100_000)) as c:
            self.assertEqual(c.execute("PRAGMA busy_timeout").fetchone()[0],MAX_BUSY_TIMEOUT_MS)
            self.assertTrue(verify_connection_policy(c)["ok"])
            c.execute("PRAGMA busy_timeout=100000")
            self.assertFalse(verify_connection_policy(c)["ok"])
            c.execute("CREATE TABLE fixture(value TEXT)")
        self.assertEqual(sqlite_health(self.path)["contention"]["wait_budget_ms"],HEALTH_BUSY_TIMEOUT_MS)

    def test_invalid_timeout_rejected_before_creation(self):
        for kwargs in ({"timeout":float("inf")},{"timeout":-1},{"busy_timeout_ms":True},{"busy_timeout_ms":float("nan")}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                durable_connect(self.path,**kwargs)
            self.assertFalse(self.path.exists())

    def test_connection_setup_failure_closes_handle_without_retry(self):
        from unittest.mock import MagicMock
        handle=MagicMock()
        handle.execute.side_effect=sqlite3.OperationalError("synthetic setup failure")
        with patch("services.storage.msc_sqlite.sqlite3.connect",return_value=handle) as connect:
            with self.assertRaises(sqlite3.OperationalError):
                durable_connect(self.path)
        connect.assert_called_once()
        handle.close.assert_called_once()

    def test_missing_health_unknown_not_no_contention(self):
        report=sqlite_health(self.path)
        self.assertFalse(report["ok"])
        self.assertFalse(self.path.exists())
        self.assertEqual(report["contention"]["status"],"unknown")
