"""PR37-036 declared redacted export scope: disposable data and pure validation."""
import ast
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from services.system.msc_master_startup_migrations import BASE, apply_startup_migrations
from services.system.msc_master_state_export import (
    create_export, serialize_export, validate_export, GRANTS_ENV
)

ROOT = Path(__file__).resolve().parents[1]
LANES = {
    "issues": {"severity":"high","status":"open"},
    "tasks": {"status":"todo","priority":"normal"},
    "proposals": {"status":"draft","risk":"low"},
    "health": {"status":"healthy"},
    "capabilities": {"implementation_status":"implemented","health_status":"pass"}
}
MARKER = "fixture-only-private-value"
TOKEN = "isolated-synthetic-fixture-token-for-tests"
HEADER = "Bearer "+TOKEN
ENV = {GRANTS_ENV:json.dumps([{"token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),
                              "lanes":list(LANES)}])}


def rehash(envelope):
    payload = {k:envelope[k] for k in ("schema","manifest","items")}
    envelope["integrity"]["digest"] = hashlib.sha256(serialize_export(payload)).hexdigest()
    return serialize_export(envelope)


class StateExportClosureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/"master.db"
        apply_startup_migrations(self.path,(BASE,),allow_create=True)
        with closing(sqlite3.connect(self.path)) as con,con:
            con.execute("INSERT INTO issues (id,updated_at,severity,status,title) VALUES (?,?,?,?,?)",
                        ("fixture-issue","date","high","open",MARKER))
            con.execute("INSERT INTO tasks (id,created_at,status,priority,title) VALUES (?,?,?,?,?)",
                        ("fixture-task","date","todo","normal",MARKER))
            con.execute("INSERT INTO proposals (id,created_at,status,risk,title) VALUES (?,?,?,?,?)",
                        ("fixture-proposal","date","draft","low",MARKER))
            con.execute("INSERT INTO health_runs (id,created_at,status,summary) VALUES (?,?,?,?)",
                        ("fixture-health","date","healthy",MARKER))
            con.execute("INSERT INTO capabilities (route,implementation_status,health_status,evidence) VALUES (?,?,?,?)",
                        ("fixture-capability","implemented","pass",MARKER))

    def envelope(self, lane="issues", extra=""):
        return create_export(self.path,HEADER,"lane="+lane+extra,environ=ENV)

    def test_all_declared_lanes_roundtrip_only_their_fixed_vocabulary(self):
        before = self.path.read_bytes()
        for lane, expected in LANES.items():
            with self.subTest(lane=lane):
                envelope = self.envelope(lane)
                encoded = serialize_export(envelope)
                self.assertEqual(envelope["items"],[expected])
                self.assertEqual(set(envelope["manifest"]["fields"]),set(expected))
                self.assertEqual(validate_export(encoded),envelope)
                self.assertEqual(serialize_export(self.envelope(lane)),encoded)
                self.assertNotIn(MARKER.encode(),encoded)
                self.assertNotIn(TOKEN.encode(),encoded)
                self.assertNotIn(b"fixture-",encoded)
                self.assertFalse(envelope["manifest"]["grants_authority"])
                self.assertFalse(envelope["manifest"]["import_supported"])
                self.assertFalse(envelope["integrity"]["authenticity_verified"])
        self.assertEqual(self.path.read_bytes(),before)

    def test_invalid_stored_enumeration_is_unknown_not_raw_text(self):
        with closing(sqlite3.connect(self.path)) as con,con:
            con.execute("UPDATE issues SET severity=?,status=?",(MARKER,None))
        before = self.path.read_bytes()
        result = self.envelope()
        self.assertEqual(result["items"],[{"severity":"unknown","status":"unknown"}])
        self.assertNotIn(MARKER.encode(),serialize_export(result))
        self.assertEqual(self.path.read_bytes(),before)

    def test_schema_flags_and_digest_remain_distinct_from_authenticity(self):
        for action in (
            lambda e: e.update(schema="unknown-schema"),
            lambda e: e["manifest"].update(cross_page_snapshot=True),
            lambda e: e["manifest"].update(read_only=1),
            lambda e: e["manifest"].update(redacted=False),
            lambda e: e["integrity"].update(authenticity_verified=True),
            lambda e: e["integrity"].update(algorithm="other"),
        ):
            with self.subTest(action=action):
                envelope = self.envelope()
                action(envelope)
                with self.assertRaises(ValueError):
                    validate_export(rehash(envelope))

    def test_cross_lane_schema_mismatch_and_invalid_enum_rejected(self):
        for update in (
            lambda e:e["manifest"].update(lane="tasks"),
            lambda e:e["manifest"].update(fields=["status","severity"]),
            lambda e:e["items"][0].update(severity=2),
            lambda e:e["items"][0].update(status="unrecognized"),
        ):
            envelope = self.envelope()
            update(envelope)
            with self.assertRaises(ValueError):
                validate_export(rehash(envelope))

    def test_pagination_ceiling_and_empty_page_projection(self):
        with closing(sqlite3.connect(self.path)) as con,con:
            con.executemany("INSERT INTO issues(id,updated_at,severity,status) VALUES (?,?,?,?)",
                            ((f"fixture-{i:05d}","date","low","open") for i in range(10001)))
        before = self.path.read_bytes()
        page = self.envelope(extra="&limit=1&offset=10000")
        self.assertTrue(page["manifest"]["has_more"])
        self.assertTrue(page["manifest"]["pagination_ceiling_reached"])
        self.assertIsNone(page["manifest"]["next_offset"])
        self.assertFalse(page["manifest"]["cross_page_snapshot"])
        self.assertEqual(validate_export(serialize_export(page)),page)
        self.assertEqual(self.path.read_bytes(),before)

    def test_source_read_only_diagnostic_wiring_and_no_native_execution(self):
        base = ast.parse((ROOT/"server.py").read_text())
        branches = [n for n in ast.walk(base) if isinstance(n,ast.If)]
        route = next(n for n in branches if ast.unparse(n.test)=="u.path == EXPORT_PATH")
        self.assertTrue(any(isinstance(n,ast.Call) and ast.unparse(n.func)=="export_http"
                            for n in ast.walk(route)))
        fallback = next(n for n in branches if ast.unparse(n.test)=="path == EXPORT_PATH")
        self.assertIn("export_read_only",ast.unparse(fallback))
        for name in ("server_integrated.py","server_attention_integrated.py","server_runtime.py"):
            tree = ast.parse((ROOT/name).read_text())
            self.assertTrue(any(isinstance(n,ast.Return) and n.value is not None
                                and ast.unparse(n.value)=="super().do_GET()" for n in ast.walk(tree)))


if __name__ == "__main__":
    unittest.main()
