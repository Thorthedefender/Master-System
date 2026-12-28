import io
import json
import sqlite3
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from services.calendar.msc_calendar_profile import reproducibility_manifest, _manifest_digest
from services.calendar.msc_calendar_regression_review import compare, digest, main, policy_for

class RegressionReviewTests(unittest.TestCase):
    def setUp(self):
        self.pin = _manifest_digest(reproducibility_manifest(60, 10, 2))
        self.policy = policy_for(self.pin, 20000, 1000000, 100)
        self.kw = dict(events=60, limit=10, repeats=2)

    def run_review(self, policy=None):
        p = self.policy if policy is None else policy
        return compare(p, expected_policy_sha=digest(p), **self.kw)

    def test_actual_native_two_run_limits(self):
        r, code = self.run_review()
        self.assertEqual(code, 0)
        self.assertEqual(r["status"], "fixture_thresholds_met")
        self.assertEqual(r["fixture_runs"], 2)
        self.assertEqual(len(r["metric_checks"]), 4)
        self.assertFalse(r["owner_approval_verified"])
        self.assertFalse(r["live_host_verified"])

    def test_absolute_limit_overrules_relative_improvement(self):
        r, code = self.run_review(policy_for(self.pin, 20000, 1, 100))
        self.assertEqual(code, 2)
        checks = [x for x in r["metric_checks"] if x["metric"] == "native_vm_steps"]
        self.assertTrue(all(x["relative_pass"] and not x["absolute_pass"] for x in checks))
        self.assertIn("native_vm_steps_absolute_limit", r["reasons"])

    def test_relative_limit_overrules_absolute_pass(self):
        r, code = self.run_review(policy_for(self.pin, 1, 1000000, 100))
        self.assertEqual(code, 2)
        self.assertIn("native_select_count_relative_limit", r["reasons"])

    def test_pin_or_recipe_change_denies_before_fixture(self):
        with patch("services.calendar.msc_calendar_regression_review.repeat_profile") as run:
            for args in (dict(expected_policy_sha="0"*64, **self.kw),
                         dict(expected_policy_sha=digest(self.policy), events=61, limit=10, repeats=2)):
                self.assertEqual(compare(self.policy, **args)[1], 2)
            run.assert_not_called()

    def test_unstable_evidence_denies(self):
        with patch("services.calendar.msc_calendar_regression_review.repeat_profile",
                   return_value=({"status":"held"}, 2)):
            r, code = self.run_review()
        self.assertEqual(code, 2)
        self.assertEqual(r["reasons"], ["fixture_evidence_not_comparable"])

    def test_print_policy_is_not_a_pass_or_fixture_run(self):
        out = io.StringIO()
        with patch("services.calendar.msc_calendar_regression_review.repeat_profile") as run, redirect_stdout(out):
            code = main(["--manifest-sha256",self.pin,"--relative-bps","20000",
                         "--max-steps","1000000","--max-selects","100"])
            run.assert_not_called()
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out.getvalue())["policy_sha256"], digest(self.policy))

    def test_invalid_threshold_types_and_bounds(self):
        for v in (True, 0, -1, 20001, 1.5):
            with self.subTest(v=v), self.assertRaises(ValueError):
                policy_for(self.pin,v,1000000,100)

    def test_measurement_storage_error_is_held(self):
        with patch("services.calendar.msc_calendar_regression_review.repeat_profile",
                   side_effect=sqlite3.OperationalError("synthetic-private-marker")):
            report, code = self.run_review()
        self.assertEqual(code, 2)
        self.assertEqual(report["reasons"], ["fixture_measurement_unavailable"])
        self.assertNotIn("synthetic-private-marker", json.dumps(report))
