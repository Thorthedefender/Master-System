"""Existing manual local fault owner registry; no runtime, runner or action."""
import unittest
from services.system.msc_local_fault_router import OWNER_ROUTES, OWNER_SCOPE_SCHEMA, route_local_fault

class LocalFaultOwnerScopeTests(unittest.TestCase):
    def route(self,subsystem,fault="PERSISTENCE_FAILURE"):
        return route_local_fault({"subsystem":subsystem,"fault_kind":fault,"reproduction":"REPRODUCED"})

    def test_exact_fixed_registered_owner_and_declared_dependency_scope(self):
        for name,route in OWNER_ROUTES.items():
            response=self.route(name)
            obs=response["owner_scope_observation"]
            self.assertEqual(obs["schema"],OWNER_SCOPE_SCHEMA)
            self.assertEqual(obs["status"],"fixed_local_registry_match")
            self.assertEqual(obs["registered_owner"],route[0])
            self.assertEqual(obs["declared_subsystem"],name)
            self.assertEqual(obs["declared_dependency_scopes"],list(route[2]))
            self.assertFalse(obs["dependency_impact_verified"])
            self.assertFalse(obs["runtime_owner_verified"])
            self.assertFalse(obs["grants_authority"])
            self.assertTrue(response["owner_review_required"])
            self.assertFalse(response["repair_executed"])

    def test_unknown_owner_and_unknown_fault_have_no_invented_scope(self):
        for subsystem,fault in (("unknown","PERSISTENCE_FAILURE"),("INGEST","unknown")):
            response=self.route(subsystem,fault)
            observation=response["owner_scope_observation"]
            self.assertEqual(response["status"],"MANUAL_TRIAGE_REQUIRED")
            self.assertEqual(observation["status"],"manual_triage")
            self.assertIsNone(observation["registered_owner"])
            self.assertIsNone(observation["declared_subsystem"])
            self.assertEqual(observation["declared_dependency_scopes"],[])
            self.assertFalse(observation["grants_authority"])

    def test_registry_is_immutable_and_returned_scope_cannot_mutate_it(self):
        with self.assertRaises(TypeError):
            OWNER_ROUTES["INGEST"]=("other","other",("other",))
        response=self.route("INGEST")
        scope=response["owner_scope_observation"]["declared_dependency_scopes"]
        scope.append("not-reviewed")
        response["cross_regression_scope"].clear()
        again=self.route("INGEST")
        self.assertEqual(again["owner_scope_observation"]["declared_dependency_scopes"],list(OWNER_ROUTES["INGEST"][2]))
        self.assertNotIn("not-reviewed",again["cross_regression_scope"])
