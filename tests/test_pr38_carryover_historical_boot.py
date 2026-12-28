"""Candidate shared bootstrap on a separately pinned historical DDL copy.

No import/execute of historical server or full app; real shared bootstrap
and local migration primitives with fake server only.
"""
from contextlib import closing
import sqlite3
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from services.system.msc_historical_migration_fixture import _ddl,_seed,_read_original_projection
from services.system.msc_master_entrypoint import serve_master
from services.system.msc_master_ownership import RuntimeLease
from services.system.msc_master_startup_migrations import BASE,apply_startup_migrations
from test_pr37_runtime_convergence import Handler,FakeHTTPServer

class HistoricalCandidateBootTests(unittest.TestCase):
    def test_pinned_legacy_copy_candidate_boot_restart_preserves_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            old=root/"old";candidate=root/"candidate"
            old.mkdir();candidate.mkdir()
            source=old/"master.db";target=candidate/"master.db"
            _seed(source,_ddl())
            # Populate the synthetic historical review lanes with valid
            # historical-shaped evidence before freezing the baseline.
            # The generic all-column fixture deliberately has invalid labels.
            with closing(sqlite3.connect(source)) as c,c:
                c.execute("UPDATE capabilities SET route='/master/'||route, implementation_status='implemented',health_status='unknown',contract_status='fixture',evidence=?",
                          (json.dumps({"route_file_exists":True,"contract_exists":True,"functional_ui_wiring":False}),))
                c.execute("UPDATE health_runs SET status='healthy',summary=?,duration_ms=1",
                          (json.dumps({"checks":1,"passed":1,"warnings":0,"failures":0}),))
                run_ids=[row[0] for row in c.execute("SELECT id FROM health_runs ORDER BY id")]
                check_ids=[row[0] for row in c.execute("SELECT id FROM health_checks ORDER BY id")]
                for check_id,run_id in zip(check_ids,run_ids):
                    c.execute("UPDATE health_checks SET run_id=?,status='pass',evidence='{}' WHERE id=?",(run_id,check_id))
            before=source.read_bytes()
            baseline,integrity=_read_original_projection(source)
            self.assertTrue(integrity)
            target.write_bytes(before)
            for expected_generation in (1,2):
                with RuntimeLease(candidate),patch("services.system.msc_master_entrypoint.startup_snapshot",return_value=(None,None)):
                    apply_startup_migrations(target,(BASE,))
                    serve_master("fixture",0,Handler,server_factory=FakeHTTPServer,state_dir=candidate)
                projected,integrity=_read_original_projection(target)
                self.assertTrue(integrity)
                self.assertEqual(projected,baseline)
                self.assertEqual(source.read_bytes(),before)
                with closing(sqlite3.connect(target)) as c:
                    self.assertEqual(c.execute("SELECT generation FROM master_lifecycle").fetchone()[0],expected_generation)
    def test_incompatible_historical_copy_held_without_row_loss(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/"old.db";_seed(source,_ddl())
            before=source.read_bytes()
            copy=root/"candidate.db";copy.write_bytes(before)
            with closing(sqlite3.connect(copy)) as c,c:
                c.execute("DROP TABLE notes")
                c.execute("CREATE TABLE notes(id TEXT PRIMARY KEY,body TEXT)")
                c.execute("INSERT INTO notes VALUES('fixture','preserve')")
            with self.assertRaises((ValueError,RuntimeError,sqlite3.Error)):
                apply_startup_migrations(copy,(BASE,))
            with closing(sqlite3.connect(copy)) as c:
                self.assertEqual(c.execute("SELECT * FROM notes").fetchall(),[("fixture","preserve")])
            self.assertEqual(source.read_bytes(),before)

    def test_malformed_historical_evidence_holds_candidate_gate(self):
        class HeldServer(FakeHTTPServer):
            def serve_forever(self):
                if self.master_readiness.allows_local_mutation():
                    raise AssertionError("malformed fixture admitted")
                self.checked=True
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);old=root/"old";candidate=root/"candidate"
            old.mkdir();candidate.mkdir()
            source=old/"master.db";target=candidate/"master.db"
            _seed(source,_ddl())
            before=source.read_bytes();baseline,_=_read_original_projection(source)
            target.write_bytes(before)
            with RuntimeLease(candidate),patch("services.system.msc_master_entrypoint.startup_snapshot",return_value=(None,None)):
                apply_startup_migrations(target,(BASE,))
                serve_master("fixture",0,Handler,server_factory=HeldServer,state_dir=candidate)
            after,_=_read_original_projection(target)
            self.assertEqual(after,baseline)
            self.assertEqual(source.read_bytes(),before)
