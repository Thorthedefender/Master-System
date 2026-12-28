"""PR37-460: actual CalendarStore managed lifetime and bounded concurrency."""
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from services.calendar.msc_calendar_store import CalendarStore, MANAGED_CONNECTION_LIMIT

class CalendarConnectionManagementTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store=CalendarStore(Path(temp.name)/"fixture.db")

    def test_repeated_real_store_state_closes_every_managed_connection(self):
        connections=[]
        original=self.store.connect
        def track():
            con=original()
            connections.append(con)
            return con
        with patch.object(self.store,"connect",side_effect=track):
            self.store.create_calendar(person_id="fixture",name="Training",timezone="UTC")
            for _ in range(20):
                state=self.store.state(person_id="fixture")
                self.assertEqual(state["connection_diagnostics"]["active"],0)
        self.assertGreater(len(connections),60)
        for con in connections:
            with self.assertRaises(sqlite3.ProgrammingError):
                con.execute("SELECT 1")
        self.assertEqual(self.store.connection_diagnostics()["peak"],1)

    def test_connection_capacity_holds_excess_and_releases_all(self):
        release=threading.Event()
        entered=threading.Barrier(MANAGED_CONNECTION_LIMIT+1)
        failures=[]
        def hold():
            try:
                with self.store._managed_connect() as con:
                    con.execute("SELECT 1").fetchone()
                    entered.wait(timeout=5)
                    if not release.wait(5):
                        raise RuntimeError("fixture release not observed")
            except Exception as exc:
                failures.append(type(exc).__name__)
        threads=[threading.Thread(target=hold) for _ in range(MANAGED_CONNECTION_LIMIT)]
        for thread in threads: thread.start()
        try:
            entered.wait(timeout=5)
            self.assertEqual(self.store.connection_diagnostics()["active"],MANAGED_CONNECTION_LIMIT)
            start=time.monotonic()
            with self.assertRaisesRegex(sqlite3.OperationalError,"calendar_connection_capacity_unavailable"):
                self.store.state()
            self.assertLess(time.monotonic()-start,2)
            self.assertEqual(self.store.connection_diagnostics()["capacity_denials"],1)
        finally:
            release.set()
            for thread in threads: thread.join(timeout=6)
        self.assertFalse(failures)
        self.assertTrue(all(not t.is_alive() for t in threads))
        state=self.store.state()
        self.assertEqual(state["connection_diagnostics"]["active"],0)
        self.assertEqual(state["connection_diagnostics"]["peak"],MANAGED_CONNECTION_LIMIT)
        self.assertFalse(state["connection_diagnostics"]["global_pool_measured"])

    def test_open_failure_does_not_leak_capacity(self):
        with patch.object(self.store,"connect",side_effect=sqlite3.OperationalError("fixture")):
            with self.assertRaises(sqlite3.OperationalError):
                self.store.state()
        self.assertEqual(self.store.connection_diagnostics()["active"],0)
        self.assertTrue(self.store.state()["ok"])

    def test_commit_rollback_and_close_on_participant_validation_failure(self):
        cal=self.store.create_calendar(person_id="fixture",name="Training",timezone="UTC")
        connections=[]
        original=self.store.connect
        def track():
            connection=original()
            connections.append(connection)
            return connection
        with patch.object(self.store,"connect",side_effect=track):
            with self.assertRaises(ValueError):
                self.store.add_event(calendar_id=cal["calendar_id"],person_id="fixture",
                    event_kind="event",title="Training",start_at="2030-01-01T00:00:00+00:00",
                    timezone="UTC",source_kind="fixture",source_ref="bad",
                    participants=[{"display_name":"fixture","role":"invalid"}])
        self.assertEqual(self.store.connection_diagnostics()["active"],0)
        for con in connections:
            with self.assertRaises(sqlite3.ProgrammingError):
                con.execute("SELECT 1")
        self.assertEqual(self.store.state(person_id="fixture")["summary"]["events"],0)

    def test_native_ingest_candidate_helpers_share_managed_lifetime(self):
        connections=[]
        original=self.store.connect
        def track():
            con=original()
            connections.append(con)
            return con
        with patch.object(self.store,"connect",side_effect=track):
            candidate=self.store.register_ingest_candidate(artifact_id="fixture-artifact",
                job_id=None,source_name="fixture",source_project=None,relative_path="fixture.txt",
                artifact_sha256="a"*64,person_id="fixture",confidence=.5,payload={})
            state=self.store.state(person_id="fixture")
            self.assertEqual(state["summary"]["pending_ingest_candidates"],1)
            self.store.review_ingest_candidate(candidate["candidate_id"],"rejected",reviewer="fixture")
            state=self.store.state(person_id="fixture")
            self.assertEqual(state["summary"]["pending_ingest_candidates"],0)
            self.assertEqual(state["summary"]["events"],0)
        self.assertTrue(connections)
        for con in connections:
            with self.assertRaises(sqlite3.ProgrammingError):
                con.execute("SELECT 1")
        self.assertEqual(self.store.connection_diagnostics()["active"],0)
