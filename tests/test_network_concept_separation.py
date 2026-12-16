"""CAP-359: independent non-personal data-center concepts."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_network_concepts


class NetworkConceptSeparationTests(unittest.TestCase):
    def test_all_unknown(self):
        r = describe_network_concepts()
        self.assertEqual(len(r["concepts"]), 9)
        self.assertTrue(all(v == "UNKNOWN_NO_DATA" for v in r["concepts"].values()))

    def test_traffic_and_telemetry_not_authorization(self):
        r = describe_network_concepts(traffic_observed=True, telemetry_available=True)
        self.assertEqual(r["concepts"]["authorization"], "UNKNOWN_NO_DATA")
        self.assertEqual(r["concepts"]["deployment"], "UNKNOWN_NO_DATA")

    def test_authorization_not_deployment(self):
        r = describe_network_concepts(authorization_declared=True)
        self.assertEqual(r["concepts"]["authorization"], "DECLARED_PRESENT")
        self.assertEqual(r["concepts"]["deployment"], "UNKNOWN_NO_DATA")
        self.assertIs(r["authorization_verified"], False)

    def test_independent_mixed_declarations(self):
        r = describe_network_concepts(backbone_healthy=True, service_available=False,
            traffic_observed=True, authorization_declared=False, deployment_declared=True,
            telemetry_available=True, fault_alarm_reported=True,
            operational_reliability_declared=False, capacity_sufficient_declared=False)
        self.assertEqual(r["concepts"]["deployment"], "DECLARED_PRESENT")
        self.assertEqual(r["concepts"]["authorization"], "DECLARED_ABSENT")
        self.assertEqual(r["concepts"]["service_availability"], "DECLARED_ABSENT")
        self.assertEqual(r["concepts"]["fault_alarms"], "DECLARED_PRESENT")
        self.assertEqual(r["concepts"]["capacity_sufficient"], "DECLARED_ABSENT")

    def test_invalid(self):
        for value in (1, "true", [], 0):
            with self.assertRaises(ValueError):
                describe_network_concepts(traffic_observed=value)

    def test_no_authority_or_inference(self):
        for v in (None, True, False):
            r = describe_network_concepts(authorization_declared=v, deployment_declared=v)
            self.assertEqual(r["model"], "DCM")
            for key in ("cross_field_inference", "authorization_verified", "deployment_verified",
                        "independent_verification", "personal_state_inferred", "consent_inferred",
                        "permission_granted", "source_evidence", "state_mutation"):
                self.assertIs(r[key], False)
