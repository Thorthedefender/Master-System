"""CAP-349: instrument availability cannot establish traffic or gate state."""
import unittest
from services.relational.msc_instrumentation_quality import describe_observation_cap


class ObservationCapTests(unittest.TestCase):
    def test_limitation(self):
        self.assertEqual(describe_observation_cap(resolution_available=False)["observation_status"],
                         "DECLARED_OBSERVATION_LIMIT")

    def test_available(self):
        self.assertEqual(describe_observation_cap(resolution_available=True)["observation_status"],
                         "DECLARED_RESOLUTION_AVAILABLE")

    def test_unknown(self):
        self.assertEqual(describe_observation_cap()["observation_status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for value in (0, 1, "false", []):
            with self.assertRaises(ValueError):
                describe_observation_cap(resolution_available=value)

    def test_no_inference(self):
        for value in (None, False, True):
            r = describe_observation_cap(resolution_available=value)
            for key in ("traffic_status", "route_status", "gate_status"):
                self.assertEqual(r[key], "UNKNOWN_NO_DATA")
            for key in ("traffic_inferred", "gate_state_inferred", "permission_granted",
                        "independent_verification", "source_evidence", "state_mutation"):
                self.assertIs(r[key], False)
