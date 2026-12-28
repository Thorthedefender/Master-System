import unittest
from dataclasses import replace
from unittest.mock import patch
from services.system import msc_master_compatibility as compat

class MixedVersionDriftTests(unittest.TestCase):
    def test_registry_drift_is_not_advertised_or_negotiated(self):
        actual=compat.REGISTRY.resolve("brain.cycle","server_runtime")
        future=replace(actual,revision=2)
        class RegistryFixture:
            def resolve(self,capability,mode):
                if capability=="brain.cycle":return future
                return original.resolve(capability,mode)
            def for_route(self,*args):return future
        original=compat.REGISTRY
        with patch.object(compat,"REGISTRY",RegistryFixture()):
            item=next(row for row in compat.compatibility_report("server_runtime")["items"] if row["capability_id"]=="brain.cycle")
            self.assertEqual(item["accepted_revisions"],[])
            self.assertEqual(item["status"],"held")
            self.assertFalse(item["legacy_unversioned_supported"])
            for body in ({},{"contract_revision":1},{"contract_revision":2}):
                with self.subTest(body=body),self.assertRaises(compat.CompatibilityError) as exc:
                    compat.negotiate("/api/brain/cycle","server_runtime",body)
                self.assertFalse(exc.exception.receipt()["dispatch_performed"])
    def test_registry_and_shape_agreement_still_needs_reviewed_adapter(self):
        actual=compat.REGISTRY.resolve("brain.cycle","server_runtime")
        future=replace(actual,revision=2)
        contract=replace(compat.CONTRACTS["brain.cycle"],revision=2)
        with patch.object(compat,"CONTRACTS",{**compat.CONTRACTS,"brain.cycle":contract}):
            self.assertFalse(compat._adapter_matches(future))
    def test_current_adapters_preserve_expected_legacy_contract(self):
        for profile in ("server_integrated","server_attention_integrated","server_runtime"):
            for item in compat.compatibility_report(profile)["items"]:
                self.assertEqual(item["accepted_revisions"],[1])
                self.assertTrue(item["legacy_unversioned_supported"])
