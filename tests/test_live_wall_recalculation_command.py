"""CAP-007 native live-wall command boundaries; no real runtime is started."""
import datetime as dt
import sqlite3
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

from services.system.msc_live_wall_recalculation_command import (
    LiveWallRecalculationCommand, _instant, SCHEMA,
)

NOW = dt.datetime(2026, 10, 18, 16, 0, tzinfo=ZoneInfo("America/Chicago"))


class Store:
    def __init__(self, filename):
        self.filename = filename
        with self.connect() as con:
            con.executescript("""
                CREATE TABLE relations (relation_id TEXT PRIMARY KEY);
                INSERT INTO relations VALUES ('r1');
                CREATE TABLE evidence_events (
                  ingest_sequence INTEGER PRIMARY KEY,event_id TEXT,relation_id TEXT,
                  source_tier TEXT,event_origin TEXT,runtime_eligible INTEGER,
                  event_time TEXT,available_to_engine_at TEXT
                );
                CREATE TABLE eod_closes (
                  close_id TEXT,relation_id TEXT,close_date TEXT,
                  snapshot_id TEXT,frozen INTEGER
                );
                CREATE TABLE relational_formal_eod_freezes (
                  close_id TEXT,relation_id TEXT,freeze_sha256 TEXT,
                  status TEXT,created_at TEXT
                );
                CREATE TABLE relational_current_day_event_registers (
                  relation_id TEXT,local_date TEXT,processed_horizon_sequence INTEGER
                );
                CREATE TABLE relational_runtime_heads (relation_id TEXT,local_date TEXT);
                INSERT INTO evidence_events VALUES
                  (1,'e1','r1','tier1','native',1,
                   '2026-10-18T12:00:00-05:00','2026-10-18T12:01:00-05:00');
                INSERT INTO eod_closes VALUES ('c1','r1','2026-10-17','s1',1);
                INSERT INTO relational_formal_eod_freezes VALUES
                  ('c1','r1','sha1','FROZEN','2026-10-18T01:00:00Z');
            """)

    def connect(self):
        c = sqlite3.connect(self.filename)
        c.row_factory = sqlite3.Row
        return c

    def get_relation(self, relation_id):
        if relation_id != "r1":
            raise KeyError(relation_id)
        return {"relation_id": relation_id}


class Runtime:
    def __init__(self):
        self.calls = []
        self.override = None

    def cold_start(self, relation_id, **kwargs):
        self.calls.append((relation_id, kwargs))
        if self.override is not None:
            return self.override
        return {"ok": True, "run": {
            "status": "PASS", "relation_id": relation_id,
            "local_date": kwargs["local_date"],
            "source_horizon_sequence": 1,
            "run_id": "run1", "boot_receipt_id": "boot1",
            "writeback_receipt_id": "writeback1",
        }, "verification": {"ok": True}}


class LiveWallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(str(Path(temp.name) / "rel.sqlite"))
        self.runtime = Runtime()
        self.service = LiveWallRecalculationCommand(self.store, self.runtime)

    def call(self, **changes):
        args = dict(command="recalculate",relation_id="r1",
                    event_id="e1",request_id="req1",confirmed=True,now=NOW)
        args.update(changes)
        return self.service.execute(**args)

    def test_verified_runtime_is_not_wall_parity(self):
        result = self.call()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["status"], "NATIVE_RUNTIME_PASS_WALL_UNVERIFIED")
        self.assertFalse(result["ok"])
        self.assertFalse(result["live_wall_recalculation_verified"])
        self.assertEqual(result["native_run_id"], "run1")
        self.assertEqual(self.runtime.calls[0][1]["mode"],
                         "cap007_live_wall_recalculation_command")

    def test_command_retry_never_starts_second_native_run(self):
        self.call()
        self.assertEqual(self.call()["status"], "NATIVE_RUNTIME_PASS_WALL_UNVERIFIED")
        self.assertEqual(len(self.runtime.calls), 1)

    def test_ambiguous_request_reuse_blocks(self):
        self.call()
        result = self.call(event_id="e2")
        self.assertEqual(result["status"], "BLOCKED_REQUEST_ID_CONFLICT")

    def test_missing_packet_blocks(self):
        self.assertEqual(self.call(event_id="missing")["status"],
                         "BLOCKED_NO_NATIVE_PACKET")
        self.assertEqual(self.runtime.calls, [])

    def test_old_processed_packet_blocks(self):
        with self.store.connect() as c:
            c.execute("INSERT INTO relational_current_day_event_registers VALUES ('r1','2026-10-18',1)")
        self.assertEqual(self.call()["status"], "BLOCKED_SOURCE_ALREADY_PROCESSED")

    def test_prior_formal_close_required(self):
        with self.store.connect() as c:
            c.execute("DELETE FROM relational_formal_eod_freezes")
        self.assertEqual(self.call()["status"], "BLOCKED_PRIOR_FORMAL_CLOSE_UNVERIFIED")

    def test_source_tier_must_be_direct(self):
        with self.store.connect() as c:
            c.execute("UPDATE evidence_events SET source_tier='tier3'")
        self.assertEqual(self.call()["status"], "BLOCKED_UNSUPPORTED_SOURCE")

    def test_future_packet_refused(self):
        with self.store.connect() as c:
            c.execute("UPDATE evidence_events SET event_time='2026-10-20T10:00:00-05:00'")
        self.assertEqual(self.call()["status"], "BLOCKED_SOURCE_HORIZON")

    def test_not_latest_packet_refused(self):
        with self.store.connect() as c:
            c.execute("""INSERT INTO evidence_events VALUES
               (2,'e2','r1','tier1','native',1,
                '2026-10-18T12:05:00-05:00','2026-10-18T12:06:00-05:00')""")
        self.assertEqual(self.call()["status"], "BLOCKED_NOT_LATEST_PACKET")

    def test_no_implicit_owner_confirmation(self):
        for value in (False, None, 1, "true"):
            with self.assertRaises(PermissionError):
                self.call(confirmed=value)
        self.assertEqual(self.runtime.calls, [])

    def test_reject_invalid_identifiers_and_command(self):
        with self.assertRaises(ValueError):
            self.call(command="EOD")
        for field in ("relation_id","event_id","request_id"):
            with self.assertRaises(ValueError):
                self.call(**{field:"has space"})
        self.assertEqual(self.runtime.calls, [])

    def test_native_failure_not_a_pass(self):
        self.runtime.override = {"ok": False, "run": {"status": "FAIL"}, "verification": {"ok": False}}
        self.assertEqual(self.call()["status"], "NATIVE_RUNTIME_RESULT_UNVERIFIED")
        self.assertEqual(len(self.runtime.calls), 1)

    def test_exception_is_fail_closed_and_nonretryable(self):
        def fail(*args, **kwargs):
            raise RuntimeError("native failure")
        self.runtime.cold_start = fail
        self.assertEqual(self.call()["status"], "NATIVE_RUNTIME_FAILED_UNVERIFIED")
        self.assertEqual(self.call()["status"], "NATIVE_RUNTIME_FAILED_UNVERIFIED")

    def test_earlier_runtime_date_rejected(self):
        with self.store.connect() as c:
            c.execute("INSERT INTO relational_runtime_heads VALUES ('r1','2026-10-19')")
        self.assertEqual(self.call()["status"], "BLOCKED_RUNTIME_DAY_ROLLBACK")

    def test_explicit_clock_parser_rejects_naive(self):
        with self.assertRaises(ValueError):
            _instant("2026-10-18T12:00:00")

    def test_http_route_uses_existing_role_gate(self):
        source = Path("server_runtime.py").read_text(encoding="utf-8")
        start = source.index("    def _relational_post(")
        end = source.index("    def ", start + 8)
        handler = source[start:end]
        self.assertIn("if not self._relational_mutation_allowed():",handler)
        self.assertIn('if route == "/api/relational/wall/live/recalculate":', handler)
        self.assertIn('{"command", "relation_id", "event_id", "request_id", "confirm_execute"}',handler)


if __name__ == "__main__":
    unittest.main()
