"""CAP-396: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_daily_record_schema as F


class ContractTests(unittest.TestCase):
    def test_record(self):
        r = F(run_day="2026-01-01", record_day="2026-01-01", record_id="fixture",
              component="pump", record_status="OBSERVED")
        self.assertEqual(r["status"], "OBSERVATION_DECLARED_NOT_VERIFIED")
        self.assertIs(r["record_ingested"], False)

    def test_pending(self):
        for s in ("DERIVED", "PENDING", "UNRESOLVED"):
            r = F(run_day="2026-01-01", record_day="2026-01-01", record_id="fixture",
                  component="pump", record_status=s)
            self.assertEqual(r["status"], "NON_OBSERVATION_DECLARATION")

    def test_mismatch(self):
        self.assertEqual(F(run_day="2026-01-01", record_day="2026-01-02")["status"],
                         "RECORD_DAY_MISMATCH")

    def test_unknown(self):
        self.assertEqual(F(record_status="OBSERVED")["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"run_day": "2026-02-30"}, {"record_day": "20260101"},
                     {"component": " "}, {"record_status": "PASS"}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
