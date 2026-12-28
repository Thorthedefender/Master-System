"""Synthetic arguments must not leak into manual diagnostic stderr/stdout."""
import contextlib
import io
import sys
import unittest
from unittest.mock import patch

from services.backups import msc_backup_review_cli as backup
from services.calendar import msc_calendar_profile as profile
from services.calendar import msc_calendar_regression_review as regression
from services.system import msc_migration_disk_threshold_fixture as migration

MARKER = "synthetic-private-marker-4f37"

class ManualCliRedactionTests(unittest.TestCase):
    def assert_held(self, call, args):
        out,err=io.StringIO(),io.StringIO()
        with patch.object(sys,"argv",[MARKER]),contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as failure:
                call(args)
        self.assertEqual(failure.exception.code,2)
        self.assertNotIn(MARKER,out.getvalue()+err.getvalue())
        self.assertIn("invalid_arguments",err.getvalue())

    def test_backup_invalid_choice_and_program_path_redacted(self):
        with patch.object(backup,"_bounded_file") as read:
            self.assert_held(backup.main,[MARKER])
            read.assert_not_called()

    def test_backup_unknown_flag_redacted_before_io(self):
        with patch.object(backup,"_bounded_file") as read:
            self.assert_held(backup.main,["prepare","--archive",MARKER,"--archive-sha256","0"*64,
                                          "--root","fixture","--profile","server","--"+MARKER])
            read.assert_not_called()

    def test_profile_invalid_number_redacted_before_fixture(self):
        with patch.object(profile,"repeat_profile") as run:
            self.assert_held(profile.main,["--events",MARKER])
            run.assert_not_called()

    def test_regression_invalid_number_redacted_before_fixture(self):
        with patch.object(regression,"compare") as run:
            self.assert_held(regression.main,["--relative-bps",MARKER])
            run.assert_not_called()

    def test_migration_unknown_option_redacted_before_fixture(self):
        with patch.object(migration,"measure") as run:
            self.assert_held(migration.main,["--"+MARKER])
            run.assert_not_called()

    def test_help_uses_fixed_name_and_keeps_usage(self):
        for call in (backup.main,profile.main,regression.main,migration.main):
            with self.subTest(command=call.__module__):
                out,err=io.StringIO(),io.StringIO()
                with patch.object(sys,"argv",[MARKER]),contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
                    with self.assertRaises(SystemExit) as result:
                        call(["--help"])
                self.assertEqual(result.exception.code,0)
                self.assertIn("usage:",out.getvalue())
                self.assertNotIn(MARKER,out.getvalue()+err.getvalue())

    def test_profile_semantic_error_does_not_echo_exception_text(self):
        with patch.object(profile,"repeat_profile",side_effect=ValueError(MARKER)):
            self.assert_held(profile.main,[])
