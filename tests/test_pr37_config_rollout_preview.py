import unittest
from services.system.msc_config_rollout_preview import (
    KEYS, dependency_signature, prepare_preview, revalidate_preview, RolloutConflict)


class RolloutPreviewTests(unittest.TestCase):
    def setUp(self):
        self.ceilings = dict(zip(KEYS, (100, 1000, 60.0)))
        self.boot = {"stage":"ready_local", "local_mutation_boot_gate_open":True}
        self.inventory = {"components":[{"id":"master.db","storage":"present"},
            *[{"id":name,"configured":True,"reachability":"reachable","health":"healthy"}
              for name in ("msc-ingest-node","msc-receipt-sandbox")]]}

    def test_preview_does_not_mutate_and_changed_dependency_holds(self):
        deps = dependency_signature(self.boot, self.inventory)
        preview = prepare_preview(self.ceilings, 1, {KEYS[0]:50}, self.ceilings, deps,
                                  "fixture", now=lambda:0)
        self.assertEqual(self.ceilings[KEYS[0]], 100)
        self.assertFalse(preview.report()["activation_performed"])
        self.assertEqual(revalidate_preview(preview, 1, self.ceilings, deps,
                                            "fixture", now=lambda:1)[KEYS[0]],50)
        self.inventory["components"][1]["health"] = "unhealthy"
        with self.assertRaisesRegex(RolloutConflict,"dependency_changed"):
            revalidate_preview(preview,1,self.ceilings,dependency_signature(self.boot,self.inventory),
                               "fixture",now=lambda:1)
        with self.assertRaises(RolloutConflict):
            revalidate_preview(preview,2,self.ceilings,deps,"fixture",now=lambda:1)
        with self.assertRaises(RolloutConflict):
            revalidate_preview(preview,1,self.ceilings,deps,"fixture",now=lambda:31)

    def test_reject_non_resource_changes_and_over_ceiling(self):
        deps = dependency_signature(self.boot,self.inventory)
        for patch in ({"MSC_REQUIRE_PERSON_AUTH":False},{KEYS[0]:101},
                      {KEYS[1]:10},{KEYS[2]:float("nan")},{KEYS[0]:True}):
            with self.assertRaises(ValueError):
                prepare_preview(self.ceilings,1,patch,self.ceilings,deps,"fixture")
