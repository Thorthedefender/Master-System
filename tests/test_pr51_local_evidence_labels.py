"""PR37-393: native manual and diagnostic receipts cannot certify a live host."""
import tempfile
from pathlib import Path
from contextlib import closing
import sqlite3
import unittest

from services.system.msc_local_evidence_labels import evidence_label, host_evidence_gate
from services.calendar.msc_calendar_profile import profile
from services.storage.msc_sqlite import sqlite_health
from services.backups.msc_backup_review_cli import main as backup_main
import io
import json

class LocalEvidenceLabelsTests(unittest.TestCase):
    def assert_held(self, report, evidence_class):
        self.assertEqual(report["evidence"]["evidence_class"],evidence_class)
        self.assertEqual(report["evidence"]["workload_revision"],1)
        self.assertEqual(report["evidence"]["acceptance_status"],"local_evidence_only")
        self.assertFalse(report["evidence"]["live_host_verified"])
        self.assertEqual(report["host_acceptance"]["status"],"held")
        self.assertFalse(report["host_acceptance"]["host_acceptance_verified"])
        self.assertEqual(report["host_acceptance"],host_evidence_gate(report["evidence"]))

    def test_actual_calendar_profile_cannot_attest_live_acceptance(self):
        report=profile(60,10)
        self.assertTrue(report["result_parity"])
        self.assert_held(report,"synthetic_fixture")
        self.assertEqual(report["evidence"]["environment_class"],"disposable_local_fixture")

    def test_actual_readonly_health_is_unattested_not_synthetic_or_live(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"fixture.db"
            with closing(sqlite3.connect(path)) as c,c:
                c.execute("CREATE TABLE t(value INTEGER)")
            report=sqlite_health(path)
            self.assertTrue(report["ok"])
            self.assert_held(report,"unattested_local_observation")
            self.assert_held(sqlite_health(path.with_name("absent.db")),"unattested_local_observation")

    def test_backup_verify_held_receipt_retains_supplied_snapshot_class(self):
        with tempfile.TemporaryDirectory() as temp:
            out=io.StringIO()
            code=backup_main(["verify","--archive",str(Path(temp)/"absent.tar.gz"),
                "--archive-sha256","a"*64,"--root","msc","--profile","server",
                "--manifest",str(Path(temp)/"absent.json"),"--manifest-sha256","b"*64],stdout=out)
            self.assertEqual(code,2)
            self.assert_held(json.loads(out.getvalue()),"supplied_snapshot")

    def test_forged_live_class_or_boolean_never_passes_host_gate(self):
        label=evidence_label("calendar_profile")
        for invalid in (None,{}, {**label,"live_host_verified":True},
                        {**label,"evidence_class":"live_host"},
                        {**label,"workload_revision":False},{**label,"workload_revision":True},
                        {**label,"live_host_verified":0},
                        {**label,"acceptance_status":"verified"},
                        {**label,"source":"Tower"}):
            with self.subTest(invalid=invalid):
                result=host_evidence_gate(invalid)
                self.assertEqual(result["status"],"held")
                self.assertFalse(result["host_acceptance_verified"])
                self.assertEqual(result["reason"],"unrecognized_or_invalid_evidence")
        self.assertEqual(host_evidence_gate(label)["reason"],"separate_live_host_review_required")
        with self.assertRaises(ValueError):
            evidence_label("Tower")
