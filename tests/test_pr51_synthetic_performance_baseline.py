"""PR37-451 fixed versioned multi-workload synthetic performance protocol."""
import hashlib
import io
import json
from pathlib import Path
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from services.system import msc_synthetic_baseline as baseline


class SyntheticPerformanceBaselineTests(unittest.TestCase):
    def test_actual_two_fixed_workloads_stable_metrics_and_timing_variance(self):
        volume=baseline.measure("calendar_event_volume",2)
        timeline=baseline.measure("calendar_timeline",2)
        for report in (volume,timeline):
            self.assertEqual(report["status"],"comparable")
            self.assertTrue(report["stable_fixture_metrics"])
            self.assertEqual(report["runs"][0]["metrics"],report["runs"][1]["metrics"])
            self.assertEqual(report["elapsed_ns_range"],report["elapsed_ns_max"]-report["elapsed_ns_min"])
            self.assertGreater(report["elapsed_ns_total"],0)
            self.assertFalse(report["live_host_verified"])
            self.assertEqual(report["host_acceptance"]["status"],"held")
        self.assertEqual(volume["runs"][0]["metrics"]["unique_events"],50)
        self.assertEqual(timeline["runs"][0]["metrics"]["rows"],200)
        self.assertNotEqual(volume["manifest_sha256"],timeline["manifest_sha256"])

    def test_exact_manifest_digest_and_installed_source_pins(self):
        report=baseline.measure("calendar_event_volume",2)
        manifest=report["manifest"]
        canonical=json.dumps(manifest,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()
        self.assertEqual(report["manifest_sha256"],hashlib.sha256(canonical).hexdigest())
        root=Path(baseline.__file__).resolve().parents[2]
        for path,digest in manifest["source_sha256"].items():
            self.assertEqual(digest,hashlib.sha256((root/path).read_bytes()).hexdigest())
        self.assertFalse(manifest["deployed_revision_verified"])
        self.assertFalse(manifest["resources"]["container_memory_budget_verified"])
        self.assertFalse(manifest["resources"]["deployed_host_resources_verified"])

    def test_changed_result_or_invalid_fixture_holds_comparability(self):
        with patch.object(baseline,"_project",side_effect=[(True,{"rows":1}),(True,{"rows":2})]):
            report=baseline.measure("calendar_timeline",2)
        self.assertEqual(report["status"],"held")
        self.assertFalse(report["stable_fixture_metrics"])
        with patch.object(baseline,"_project",return_value=(False,{"rows":1})):
            self.assertEqual(baseline.measure("calendar_timeline",2)["status"],"held")

    def test_unknown_workload_and_repeat_denied_before_fixture(self):
        with patch.object(baseline,"_project") as project:
            for workload,count in (("unsupported",2),("calendar_event_volume",1),("calendar_timeline",4),("calendar_timeline",True)):
                with self.assertRaises(ValueError):
                    baseline.measure(workload,count)
            project.assert_not_called()

    def test_cli_output_label_and_unavailable_process_affinity(self):
        output=io.StringIO()
        with patch.object(baseline.os,"sched_getaffinity",side_effect=OSError("fixture")),redirect_stdout(output):
            self.assertEqual(baseline.main(["--workload","calendar_event_volume","--repeat","2"]),0)
        report=json.loads(output.getvalue())
        self.assertIsNone(report["manifest"]["resources"]["process_cpu_affinity_count"])
        self.assertEqual(report["evidence"]["evidence_class"],"synthetic_fixture")
        self.assertTrue(report["instrumented_local_timing_only"])
