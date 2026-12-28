import unittest
from services.system.msc_capability_health import capability_health


class CapabilityHealthTests(unittest.TestCase):
    def test_wired_is_not_permission_or_readiness(self):
        evidence = {"components": [{"id": "world-model.sqlite3", "storage": "present",
                                     "kind": "native_store"}]}
        boot = {"stores": [{"store": "world-model.sqlite3", "status": "schema_readable"}],
                "local_mutation_boot_gate_open": False}
        report = capability_health("server_integrated", ".", boot, inventory=evidence)
        rows = {row["capability_id"]: row for row in report["items"]}
        self.assertEqual(rows["world.state"]["availability"], "wired")
        self.assertEqual(rows["world.state"]["permission"], "not_evaluated")
        self.assertEqual(rows["world.observe"]["readiness"], "write_held")
        self.assertEqual(rows["master.runs"]["permission"], "denied")
        self.assertFalse(any(row["invocation_authorized"] for row in rows.values()))
        self.assertFalse(report["grants_authority"])
