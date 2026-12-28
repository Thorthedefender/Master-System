"""Declared local boot-readiness state machine; no service start or HTTP."""
import ast
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

from services.system.msc_master_readiness import BootReadiness, unmanaged_snapshot
from services.system.msc_master_ownership import ENTRYPOINTS, STORES


class ReadinessClosureTests(unittest.TestCase):
    def test_incomplete_duplicate_and_malformed_evidence_never_open_local_gate(self):
        good = {"store":"master.db", "status":"schema_readable"}
        for evidence in (None, {}, [None], [], [good,good],
                         [{"store":"different.db","status":"schema_readable"}],
                         [{"store":"master.db","status":True}],
                         [{"store":"master.db","status":"unknown"}]):
            with self.subTest(evidence=evidence):
                gate=BootReadiness("server", ".", checker=lambda *_: evidence)
                self.assertEqual(gate.snapshot()["stage"], "booting")
                gate.start()
                state=gate.snapshot()
                self.assertEqual(state["stage"], "degraded")
                self.assertFalse(gate.allows_local_mutation())
                self.assertFalse(state["full_readiness_verified"])
                self.assertFalse(state["grants_authority"])
                with self.assertRaisesRegex(RuntimeError,"already_started"):
                    gate.start()

    def test_checker_exception_remains_held(self):
        def fail(*args):
            raise ValueError("synthetic fixture fault")
        gate=BootReadiness("server", ".", checker=fail)
        gate.start()
        self.assertEqual(gate.snapshot()["reason"], "local_store_check_failed")
        self.assertFalse(gate.allows_local_mutation())

    def test_each_profile_requires_complete_declared_store_list(self):
        for i, profile in enumerate(ENTRYPOINTS):
            rows=[{"store":name, "status":"schema_readable"}
                  for owner in ENTRYPOINTS[:i+1] for name in STORES[owner]]
            with self.subTest(profile=profile):
                gate=BootReadiness(profile, ".", checker=lambda *_: rows[:-1])
                gate.start()
                self.assertFalse(gate.allows_local_mutation())
                full=BootReadiness(profile, ".", checker=lambda *_: rows)
                full.start()
                s=full.snapshot()
                self.assertEqual(s["stage"], "ready_local")
                self.assertFalse(s["full_readiness_verified"])
                self.assertFalse(s["grants_authority"])
                self.assertEqual(len(s["stores"]),len(rows))
                full.stop()
                self.assertEqual(full.snapshot()["stage"],"stopping")
                self.assertFalse(full.allows_local_mutation())

    def test_stop_during_check_holds_late_completion(self):
        entered, release, complete=threading.Event(),threading.Event(),threading.Event()
        def check(*args):
            entered.set()
            release.wait(2)
            return [{"store":"master.db","status":"schema_readable"}]
        gate=BootReadiness("server", ".", checker=check)
        def begin():
            try: gate.start(timeout=2)
            finally: complete.set()
        worker=threading.Thread(target=begin)
        worker.start()
        try:
            self.assertTrue(entered.wait(1))
            self.assertEqual(gate.snapshot()["stage"],"checking")
            gate.stop()
        finally:
            release.set()
            worker.join(3)
        self.assertTrue(complete.is_set())
        self.assertEqual(gate.snapshot()["stage"],"stopping")
        self.assertFalse(gate.allows_local_mutation())

    def test_injected_healthy_labels_do_not_establish_actual_dependency_readiness(self):
        rows=[{"store":name,"status":"schema_readable"} for p in ENTRYPOINTS[:2] for name in STORES[p]]
        gate=BootReadiness("server_integrated", ".", checker=lambda *_: rows)
        gate.start()
        evidence={"components":[{"id":name,"kind":"native_service","configured":True,
                                "reachability":"reachable","health":"healthy",
                                "evidence":"synthetic_fixture","freshness":"current"}
                               for name in ("msc-ingest-node","msc-receipt-sandbox")]}
        with patch("services.system.msc_master_readiness.component_inventory", return_value=evidence):
            report=gate.report(environ={})
        self.assertFalse(report["required_dependencies_healthy"])
        self.assertFalse(report["external_dispatch_verified"])
        self.assertFalse(report["full_readiness_verified"])
        self.assertFalse(report["grants_authority"])

    def test_native_handlers_are_guarded_in_source_and_unmanaged_is_not_verified(self):
        root=Path(__file__).resolve().parents[1]
        for entrypoint in ENTRYPOINTS:
            self.assertFalse(unmanaged_snapshot(entrypoint)["local_mutation_boot_gate_open"])
            self.assertFalse(unmanaged_snapshot(entrypoint)["boot_managed"])
            tree=ast.parse((root/(entrypoint+".py")).read_text())
            for method, guard in (("do_GET","_boot_read_held"),("do_POST","_boot_write_held")):
                candidates=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==method
                            and n.body and guard in ast.unparse(n.body[0])]
                self.assertTrue(candidates,(entrypoint,method))
            if entrypoint=="server_runtime":
                self.assertTrue(any(isinstance(n,ast.FunctionDef) and n.name=="do_DELETE"
                                    and n.body and "_boot_write_held" in ast.unparse(n.body[0])
                                    for n in ast.walk(tree)))


if __name__ == "__main__":
    unittest.main()
