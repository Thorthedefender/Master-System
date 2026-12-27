"""PR37-489: actual bounded repeat with exact source/recipe pin."""
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from services.calendar.msc_calendar_profile import repeat_profile, main

class CalendarReproducibilityTests(unittest.TestCase):
    def test_independent_repeat_pins_source_recipe_and_measured_results(self):
        first,code=repeat_profile(60,10,2)
        self.assertEqual(code,0)
        evidence=first["reproducibility"]
        pin=evidence["manifest_sha256"]
        self.assertFalse(evidence["independent_pin_matched"])
        self.assertEqual(evidence["fixture_runs"],2)
        self.assertTrue(evidence["stable_metrics_match"])
        self.assertEqual(len(evidence["manifest"]["source_sha256"]),6)
        self.assertIn("services/system/msc_manual_cli.py",evidence["manifest"]["source_sha256"])
        self.assertFalse(evidence["manifest"]["git_commit_verified"])
        self.assertIn("sqlite",evidence["manifest"]["environment"])
        second,code=repeat_profile(60,10,2,pin)
        self.assertEqual(code,0)
        other=second["reproducibility"]
        self.assertTrue(other["independent_pin_matched"])
        self.assertEqual(other["manifest_sha256"],pin)
        self.assertEqual(other["per_run_stable_metrics"],evidence["per_run_stable_metrics"])
        for values in other["instrumented_timing_range"].values():
            self.assertLessEqual(values["min_ns"],values["max_ns"])

    def test_independent_wrong_pin_stops_before_fixture(self):
        with patch("services.calendar.msc_calendar_profile.profile") as fixture:
            for pin in ("0"*64,True,"invalid"):
                result,code=repeat_profile(60,10,2,pin)
                self.assertEqual(code,2)
                self.assertEqual(result["reason"],"manifest_pin_mismatch")
                self.assertEqual(result["fixture_runs"],0)
            fixture.assert_not_called()

    def test_changed_workload_invalidates_manifest_pin_before_fixture(self):
        first,_=repeat_profile(60,10,1)
        self.assertEqual(first["status"],"single_sample")
        self.assertIsNone(first["reproducibility"]["stable_metrics_match"])
        with patch("services.calendar.msc_calendar_profile.profile") as fixture:
            report,code=repeat_profile(60,11,1,first["reproducibility"]["manifest_sha256"])
            self.assertEqual(code,2)
            self.assertEqual(report["fixture_runs"],0)
            fixture.assert_not_called()

    def test_changed_stable_metrics_are_held(self):
        from services.calendar.msc_calendar_profile import profile
        first=profile(60,10)
        second={**first,"candidate":{**first["candidate"],"native_vm_steps":999999}}
        with patch("services.calendar.msc_calendar_profile.profile",side_effect=[first,second]):
            report,code=repeat_profile(60,10,2)
        self.assertEqual(code,2)
        self.assertFalse(report["reproducibility"]["stable_metrics_match"])

    def test_cli_repeat_count_bounds_and_output(self):
        out=io.StringIO()
        with redirect_stdout(out):
            code=main(["--events","60","--limit","10","--repeat","2"])
        self.assertEqual(code,0)
        self.assertEqual(json.loads(out.getvalue())["reproducibility"]["fixture_runs"],2)
        with patch("services.calendar.msc_calendar_profile.profile") as fixture:
            for repeats in (0,6,True):
                with self.assertRaises(ValueError):
                    repeat_profile(60,10,repeats)
            fixture.assert_not_called()
