"""PR37-008: local non-authorizing compatibility metadata and denial tests."""
import copy
import unittest
from services.system.msc_master_compatibility import ADAPTERS, CompatibilityError, compatibility_report, negotiate
from services.system.msc_master_ownership import ENTRYPOINTS


class CompatibilityBoundaryClosureTests(unittest.TestCase):
    def test_malformed_route_has_static_typed_denial(self):
        for route in ([],{},None,1,["fixture"],"/api/fixture"):
            with self.subTest(route=route):
                with self.assertRaisesRegex(CompatibilityError,"unsupported_contract_route_or_body") as caught:
                    negotiate(route,"server_runtime",{})
                self.assertFalse(caught.exception.receipt()["dispatch_performed"])

    def test_invalid_profile_is_not_reported_as_valid_empty_inventory(self):
        for profile in ("fixture",[],{},None,1):
            with self.subTest(profile=profile),self.assertRaisesRegex(ValueError,"unknown_master_entrypoint"):
                compatibility_report(profile)
        self.assertEqual(compatibility_report("server")["items"],[])

    def test_adapter_map_cannot_be_replaced_by_item_update(self):
        capability=next(iter(ADAPTERS))
        old=ADAPTERS[capability]
        try:
            with self.assertRaises(TypeError):
                ADAPTERS[capability]="fixture.invalid"
        finally:
            if ADAPTERS[capability]!=old:
                ADAPTERS[capability]=old

    def test_reports_are_detached_and_do_not_grant_authority(self):
        for profile in ENTRYPOINTS:
            first=compatibility_report(profile)
            expected=copy.deepcopy(first)
            self.assertFalse(first["grants_authority"])
            self.assertFalse(first["automatic_mutation_retry"])
            first["items"].clear()
            self.assertEqual(compatibility_report(profile),expected)

    def test_invalid_profile_negotiation_is_denied_before_schema_check(self):
        for profile in ([],{},None,"fixture"):
            with self.subTest(profile=profile),self.assertRaisesRegex(CompatibilityError,"unknown_master_entrypoint") as caught:
                negotiate("/api/brain/cycle",profile,{"contract_revision":1})
            self.assertFalse(caught.exception.receipt()["dispatch_performed"])
            self.assertFalse(caught.exception.receipt()["grants_authority"])

    def test_wrong_adapter_revision_retains_non_authorizing_denial(self):
        for body in ({"contract_revision":2}, {"contract_revision":True},
                     {"adapter_revision":"fixture.invalid"},
                     {"contract_revision":1,"adapter_revision":"fixture.invalid","goal":"fixture"}):
            with self.subTest(body=body),self.assertRaises(CompatibilityError) as caught:
                negotiate("/api/brain/cycle","server_runtime",body)
            self.assertFalse(caught.exception.receipt()["dispatch_performed"])
            self.assertFalse(caught.exception.receipt()["grants_authority"])
