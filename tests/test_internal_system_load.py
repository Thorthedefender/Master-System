"""CAP-353: non-personal system diagnostic declarations."""
import unittest
from services.relational.msc_pressure_safety_guards import describe_internal_system_load


class InternalSystemLoadTests(unittest.TestCase):
    def test_reported_load(self):
        r = describe_internal_system_load(internal_load_reported=True,
                                          coherent_test_records_reported=True)
        self.assertEqual(r["internal_system_load_status"], "DECLARED_INTERNAL_SYSTEM_LOAD")

    def test_no_reported_load(self):
        r = describe_internal_system_load(internal_load_reported=False,
                                          coherent_test_records_reported=True)
        self.assertEqual(r["internal_system_load_status"], "NO_INTERNAL_LOAD_REPORTED")

    def test_coherence_not_established(self):
        for load in (True, False):
            r = describe_internal_system_load(internal_load_reported=load,
                                              coherent_test_records_reported=False)
            self.assertEqual(r["internal_system_load_status"], "TEST_COHERENCE_NOT_ESTABLISHED")

    def test_unknown(self):
        for kwargs in ({}, {"internal_load_reported": True},
                       {"coherent_test_records_reported": True}):
            self.assertEqual(describe_internal_system_load(**kwargs)["internal_system_load_status"],
                             "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for value in (1, "true", [], 0):
            with self.assertRaises(ValueError):
                describe_internal_system_load(coherent_test_records_reported=value)

    def test_no_inference_or_authority(self):
        for load in (None, True, False):
            for coherence in (None, True, False):
                r = describe_internal_system_load(internal_load_reported=load,
                                                  coherent_test_records_reported=coherence)
                self.assertEqual(r["diagnostic_propagation_status"], "UNKNOWN_NO_DATA")
                for key in ("load_magnitude_computed", "propagation_inferred",
                            "permission_granted", "consent_inferred", "gate_reopened",
                            "personal_state_inferred", "independent_verification",
                            "source_evidence", "state_mutation"):
                    self.assertIs(r[key], False)
