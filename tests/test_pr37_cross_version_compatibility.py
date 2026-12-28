"""PR37-040: mixed client contract compatibility and fail-closed dispatch."""
import unittest

from services.system.msc_master_compatibility import CompatibilityError, negotiate, compatibility_report
from services.system.msc_component_contracts import validate_explicit_request


class CrossVersionTests(unittest.TestCase):
    def test_old_client_and_new_client_across_profiles(self):
        for profile in ("server_integrated","server_attention_integrated","server_runtime"):
            for route,capability,body in (
                ("/api/brain/cycle","brain.cycle",{"goal":"fixture"}),
                ("/api/brain/feedback","brain.feedback",{"cycle_id":"fixture","outcome":"observed"}),
            ):
                with self.subTest(profile=profile,route=route):
                    old=negotiate(route,profile,body)
                    new=negotiate(route,profile,{**body,"contract_revision":1,
                        "capability_id":capability,"adapter_revision":old["adapter_revision"]})
                    self.assertEqual(old["mode"],"legacy_unversioned")
                    self.assertEqual(new["mode"],"explicit")
                    self.assertEqual(old["adapter_revision"],new["adapter_revision"])
                    self.assertFalse(new["grants_authority"])
                    report=compatibility_report(profile)
                    self.assertFalse(report["automatic_mutation_retry"])
                    self.assertIn(1,next(x for x in report["items"] if x["route"]==route)["accepted_revisions"])

    def test_partial_or_future_metadata_cannot_downgrade(self):
        for body in ({"capability_id":"brain.cycle"},{"adapter_revision":"native-brain-cycle-v1"},
                     {"contract_revision":2,"goal":"fixture"},{"contract_revision":True,"goal":"fixture"},
                     {"contract_revision":1,"adapter_revision":"future","goal":"fixture"}):
            with self.subTest(body=body),self.assertRaises(CompatibilityError) as exc:
                negotiate("/api/brain/cycle","server_runtime",body)
            self.assertFalse(exc.exception.receipt()["dispatch_performed"])

    def test_explicit_shapes_reject_overflow_and_unknown_fields(self):
        for body in ({"contract_revision":1,"cycle_id":"a","outcome":"b","score":10**400},
                     {"contract_revision":1,"cycle_id":"a","outcome":"b","score":True},
                     {"contract_revision":1,"cycle_id":"a","outcome":"b","future_field":1},
                     {"contract_revision":True,"cycle_id":"a","outcome":"b"}):
            with self.assertRaises(ValueError):
                validate_explicit_request("brain.feedback",body)

    def test_unwired_profile_never_negotiates(self):
        self.assertEqual(compatibility_report("server")["items"],[])
        with self.assertRaises(CompatibilityError):
            negotiate("/api/brain/cycle","server",{"contract_revision":1,"goal":"fixture"})
