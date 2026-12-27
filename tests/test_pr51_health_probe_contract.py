"""Scoped local health evidence tests, with no service or peer requests."""
import ast
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from services.system.msc_master_readiness import (
    BootReadiness, liveness_probe_contract, unmanaged_snapshot, PROBE_SCHEMA,
)


class HealthProbeContractTests(unittest.TestCase):
    def test_actual_missing_store_liveness_does_not_open_write_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            gate=BootReadiness("server",tmp)
            gate.start()
            report=liveness_probe_contract(gate.snapshot(),True)
            self.assertEqual(report["schema"],PROBE_SCHEMA)
            self.assertEqual(report["liveness"],"responding")
            self.assertEqual(report["boot_stage"],"degraded")
            self.assertEqual(report["local_readiness"],"held_or_unmanaged")
            self.assertFalse(gate.allows_local_mutation())
            self.assertFalse(report["local_mutation_boot_gate_open"])
            self.assertFalse((Path(tmp)/"master.db").exists())
            self.assertEqual(report["dependency_status"],"not_probed_by_liveness_endpoint")

    def test_completed_probe_age_and_deadline_are_historical(self):
        with tempfile.TemporaryDirectory() as tmp:
            with sqlite3.connect(Path(tmp)/"master.db") as conn:
                conn.execute("CREATE TABLE fixture(id INTEGER)")
            gate=BootReadiness("server",tmp)
            gate.start(timeout=.5)
            state=gate.snapshot()
            self.assertEqual(state["local_check_deadline_seconds"],.5)
            self.assertIsNotNone(state["local_check_completed_at"])
            self.assertGreaterEqual(state["local_check_duration_seconds"],0)
            self.assertGreaterEqual(state["local_check_age_seconds"],0)
            with patch("services.system.msc_master_readiness.time.monotonic",return_value=gate._observed_monotonic+31):
                result=liveness_probe_contract(gate.snapshot(),True)
            self.assertEqual(result["boot_check_age_seconds"],31)
            self.assertEqual(result["local_readiness"],"boot_gate_open_not_continuous")
            self.assertFalse(result["continuous_readiness_verified"])
            self.assertFalse(result["host_acceptance_verified"])
            self.assertFalse(result["grants_authority"])

    def test_invalid_deadlines_and_expired_probe_remain_held(self):
        called=[]
        gate=BootReadiness("server",".",checker=lambda *_:called.append(True))
        for invalid in (True,0,-1,6,float("inf"),float("nan"),"1",10**400):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(ValueError,"deadline"):
                    gate.start(timeout=invalid)
        self.assertEqual(called,[])
        release=threading.Event()
        def checker(*_):
            release.wait(1)
            return [{"store":"master.db","status":"schema_readable"}]
        gate=BootReadiness("server",".",checker=checker)
        try:
            gate.start(timeout=.02)
            state=gate.snapshot()
            self.assertEqual(state["reason"],"local_store_check_timeout")
            self.assertIsNone(state["local_check_age_seconds"])
            self.assertIsNone(state["local_check_completed_at"])
            self.assertEqual(state["local_check_deadline_seconds"],.02)
            self.assertFalse(liveness_probe_contract(state,True)["local_mutation_boot_gate_open"])
        finally:
            release.set()

    def test_dependency_report_is_independent_and_never_a_grant(self):
        gate=BootReadiness("server_integrated",".",checker=lambda *_:[])
        gate.start()
        with patch("services.system.msc_master_readiness.component_inventory",return_value={"components":[]}):
            report=gate.report(environ={})
        self.assertEqual(report["dependency_probe_contract"]["required_count"],2)
        self.assertEqual(report["dependency_probe_contract"]["required_observation_status"],"held")
        self.assertFalse(report["dependency_probe_contract"]["grants_authority"])
        self.assertFalse(report["required_dependencies_healthy"])
        self.assertFalse(report["external_dispatch_verified"])
        self.assertEqual(report["degraded_capability_observations"]["local_mutation_boot_gate"],"held")
        self.assertEqual(report["degraded_capability_observations"]["required_peer_operations"],"held")
        self.assertTrue(report["degraded_capability_observations"]["additional_policy_checks_required"])
        base=BootReadiness("server",".",checker=lambda *_:[])
        base.start()
        with patch("services.system.msc_master_readiness.component_inventory",return_value={"components":[]}):
            report=base.report(environ={})
        self.assertEqual(report["dependency_probe_contract"]["required_observation_status"],"not_required_by_profile")

    def test_unmanaged_and_malformed_projection_are_held(self):
        boot=unmanaged_snapshot("server")
        for bad in (None,{},boot,{**boot,"local_check_age_seconds":10**400,"local_check_deadline_seconds":"5"}):
            result=liveness_probe_contract(bad,False)
            self.assertEqual(result["liveness"],"unknown")
            self.assertFalse(result["local_mutation_boot_gate_open"])
            self.assertIsNone(result["boot_check_age_seconds"])
            self.assertIsNone(result["boot_check_deadline_seconds"])

    def test_real_health_route_branch_without_importing_server(self):
        source=Path(__file__).resolve().parents[1]/"server.py"
        candidates=[n for n in ast.walk(ast.parse(source.read_text()))
                    if isinstance(n,ast.If) and ast.unparse(n.test)=="u.path == '/api/health'"]
        self.assertEqual(len(candidates),1)
        func=ast.parse("def branch(self,u):\n    pass").body[0]
        func.body=candidates[0].body
        namespace={"api":lambda *_:(200,{"ok":True}),"runtime_contract":lambda _: {},
                   "liveness_probe_contract":liveness_probe_contract}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[func],type_ignores=[])),"fixture-route","exec"),namespace)
        gate=BootReadiness("server",".",checker=lambda *_:[])
        gate.start()
        stub=SimpleNamespace(_boot_snapshot=gate.snapshot,runtime_entrypoint="server",json=lambda status,body:(status,body))
        status,body=namespace["branch"](stub,SimpleNamespace(path="/api/health"))
        self.assertEqual(status,200)
        self.assertTrue(body["health_is_liveness"])
        self.assertEqual(body["probe_contract"]["liveness"],"responding")
        self.assertFalse(body["probe_contract"]["local_mutation_boot_gate_open"])
        for name in ("server_integrated","server_attention_integrated","server_runtime"):
            tree=ast.parse((source.parent/(name+".py")).read_text())
            self.assertTrue(any(isinstance(n,ast.Return) and n.value and ast.unparse(n.value)=="super().do_GET()" for n in ast.walk(tree)))
