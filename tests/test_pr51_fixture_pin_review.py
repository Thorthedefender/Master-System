"""PR37-391 independently pinned fixture gate and manual change review."""
from contextlib import redirect_stdout
import io
import json
import unittest
from unittest.mock import patch

from services.system import msc_fixture_pin_review as pins
from services.system import msc_historical_migration_fixture as historical
from services.system import msc_migration_restart_fixture as restart


class FixturePinReviewTests(unittest.TestCase):
    def test_current_source_matches_both_independently_reviewed_pins(self):
        old = historical._ddl().encode()
        self.assertEqual(pins.fingerprint(old), {"sha256":historical.OLD_DDL_SHA256,
                                                "git_blob":historical.OLD_DDL_GIT_BLOB})
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(pins.main([]), 0)
        report=json.loads(out.getvalue())
        self.assertEqual(report["status"],"pinned_fixture_verified")
        self.assertFalse(report["fixture_execution_authorized"])

    def test_changed_fixture_blocks_both_existing_native_runners_before_setup(self):
        altered = historical._ddl().encode()+b"\n-- synthetic candidate comment\n"
        with patch.object(historical.Path, "read_bytes", return_value=altered), \
             patch.object(historical.tempfile, "TemporaryDirectory") as temp:
            with self.assertRaises(ValueError):
                historical.measure()
            with self.assertRaises(ValueError):
                restart.measure()
            temp.assert_not_called()

    def test_change_review_requires_matching_old_and_both_new_independent_pins(self):
        old=b"synthetic old"; candidate=b"synthetic candidate"
        prior=pins.fingerprint(old); proposed=pins.fingerprint(candidate)
        result=pins.review_change(old, old_sha256=prior["sha256"], old_git_blob=prior["git_blob"],
                                  candidate_raw=candidate)
        self.assertEqual(result["status"],"change_requires_review")
        self.assertEqual(result["candidate"],proposed)
        self.assertFalse(result["pin_updated"])
        self.assertFalse(result["owner_approval_verified"])
        with self.assertRaises(ValueError):
            pins.verify_pin(candidate, sha256=proposed["sha256"], git_blob=prior["git_blob"])
        with self.assertRaises(ValueError):
            pins.review_change(old, old_sha256=prior["sha256"], old_git_blob=proposed["git_blob"],
                               candidate_raw=candidate)
        # Simulate independent review with explicit matching TEST-only pins.
        # No live registry or historical fixture pin is being updated.
        self.assertEqual(pins.verify_pin(candidate, sha256=proposed["sha256"],
                                         git_blob=proposed["git_blob"]),candidate)

    def test_missing_or_drifted_pin_is_held_and_cli_has_no_repin(self):
        with patch.object(historical,"OLD_DDL_GIT_BLOB","0"*40), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(pins.main([]),2)
            self.assertEqual(json.loads(out.getvalue())["status"],"held")
        with self.assertRaises(ValueError):
            pins.fingerprint(b"x"*(pins.MAX_SCHEMA_BYTES+1))
        with patch.object(historical,"_ddl") as load:
            with self.assertRaises(SystemExit):
                pins.main(["--repin","unreviewed"])
            load.assert_not_called()
