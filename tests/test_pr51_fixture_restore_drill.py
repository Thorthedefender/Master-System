"""PR37-386: separate persistent disposable fixture target, never owner data."""
import io
import json
import sqlite3
import tempfile
from contextlib import closing,redirect_stdout,redirect_stderr
from pathlib import Path
import unittest
from unittest.mock import patch

from services.backups import msc_fixture_restore_drill as drill
from services.backups.msc_backup_review_cli import ReviewError

class FixtureRestoreDrillTests(unittest.TestCase):
    def test_actual_persistent_fixture_reopens_preserves_source_and_parity(self):
        report=drill.run_fixture_drill()
        self.assertEqual(report["status"],"passed")
        self.assertTrue(report["separate_persistent_fixture_target"])
        self.assertTrue(report["source_preserved"])
        self.assertTrue(report["row_parity"])
        self.assertTrue(report["schema_metadata_parity"])
        self.assertEqual(report["destination_integrity"],"passed")
        self.assertFalse(report["persistent_owner_restore_performed"])
        self.assertFalse(report["promotion_supported"])
        self.assertEqual(report["host_acceptance"]["status"],"held")

    def test_logical_difference_holds_even_when_destination_valid(self):
        original=drill._restore_fixture_copy
        def changed(data,target):
            original(data,target)
            with closing(sqlite3.connect(target)) as con,con:
                con.execute("UPDATE parent SET value='altered-immutable-fixture'")
            return target.read_bytes(),False,False
        with patch.object(drill,"_restore_fixture_copy",side_effect=changed):
            report=drill.run_fixture_drill()
        self.assertEqual(report["status"],"held")
        self.assertFalse(report["row_parity"])
        self.assertTrue(report["source_preserved"])
        self.assertEqual(report["destination_integrity"],"passed")

    def test_existing_fixture_target_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            target=Path(temp)/"fixture.db"
            target.write_bytes(b"existing disposable fixture")
            before=target.read_bytes()
            with self.assertRaises(ReviewError):
                drill._restore_fixture_copy(b"not used",target)
            self.assertEqual(target.read_bytes(),before)

    def test_archive_verification_failure_denies_target(self):
        out=io.StringIO()
        with patch.object(drill,"_review_archive",side_effect=ReviewError("held")), \
             patch.object(drill,"_restore_fixture_copy") as target,redirect_stdout(out):
            code=drill.main([])
        self.assertEqual(code,2)
        target.assert_not_called()
        self.assertEqual(json.loads(out.getvalue())["status"],"held")

    def test_command_never_accepts_external_source_or_target(self):
        with patch.object(drill,"run_fixture_drill") as fixture,redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as result:
                drill.main(["--target","not-used"])
            self.assertEqual(result.exception.code,2)
            fixture.assert_not_called()
