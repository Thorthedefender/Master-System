"""CAP-373: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_historical_configuration as F


class ContractTests(unittest.TestCase):
    def test_distinct_versions_preserved(self):
        r = F(historical_config="v1", historical_schema="s1", current_config="v2",
              event_time_provenance=True)
        self.assertEqual(r["status"], "HISTORICAL_VERSION_DECLARED_NOT_VERIFIED")
        self.assertEqual((r["historical_config"], r["current_config"]), ("v1", "v2"))

    def test_no_current_substitution(self):
        r = F(current_config="v2", event_time_provenance=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(r["historical_config"])

    def test_blocked_or_missing_provenance(self):
        self.assertEqual(F(event_time_provenance=False)["status"],
                         "DECLARED_EVENT_TIME_PROVENANCE_BLOCKED")
        self.assertEqual(F(historical_config="v1", historical_schema="s1")["status"],
                         "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for value in ("", " ", 1):
            with self.assertRaises(ValueError):
                F(historical_config=value)

    def test_no_authority(self):
        r = F()
        self.assertIsNone(r["threshold_bound"])
        for k in ("historical_version_verified", "current_version_substituted",
                  "calibration_performed", "permission_granted", "personal_state_inferred",
                  "consent_inferred", "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
