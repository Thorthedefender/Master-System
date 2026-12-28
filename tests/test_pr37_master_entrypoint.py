import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from services.system.msc_master_entrypoint import runtime_contract, serve_master, SCHEMA
from services.system.msc_master_ownership import ENTRYPOINTS


class MasterEntrypointTests(unittest.TestCase):
    def test_contract_preserves_distinct_profiles_without_false_health(self):
        for mode in ENTRYPOINTS:
            result = runtime_contract(mode)
            self.assertEqual(result["schema"], SCHEMA)
            self.assertEqual(result["health_route"], "/api/health")
            self.assertFalse(result["grants_authority"])
            self.assertFalse(result["route_inventory_is_live_readiness"])
            self.assertFalse(result["candidate_cycle_external_execution"])
            self.assertEqual(bool(result["candidate_brain_routes"]), mode != "server")
        self.assertTrue(runtime_contract("server_runtime")["portable_runtime_wired"])
        with self.assertRaises(ValueError):
            runtime_contract("lab")

    def test_bootstrap_closes_on_failure_and_stops_monitor(self):
        class Handler:
            runtime_entrypoint = "server_runtime"
        started = threading.Event()
        stopped = threading.Event()
        closed = []
        def monitor(stop):
            started.set()
            stop.wait(5)
            stopped.set()
        class FakeServer:
            def __init__(self, addr, handler):
                self.addr = addr
            def __enter__(self):
                return self
            def __exit__(self, *_):
                closed.append(True)
            def serve_forever(self):
                if not started.wait(2):
                    raise AssertionError("monitor did not start")
                raise RuntimeError("fixture")
        with self.assertRaisesRegex(RuntimeError, "fixture"):
            serve_master("127.0.0.1", 0, Handler, server_factory=FakeServer, monitor=monitor)
        self.assertTrue(stopped.is_set())
        self.assertEqual(closed, [True])

    def test_bind_failure_never_starts_monitor(self):
        class Handler:
            runtime_entrypoint = "server_runtime"
        started = []
        def broken(*_):
            raise OSError("bind fixture")
        with self.assertRaises(OSError):
            serve_master("127.0.0.1", 0, Handler, server_factory=broken,
                         monitor=lambda stop: started.append(True))
        self.assertEqual(started, [])

    def test_real_http_handler_profiles(self):
        # One disposable process imports all four layers, then serves each
        # actual handler sequentially on an ephemeral local port. No live
        # endpoint, real corpus, or host monitor is used.
        code = """
import importlib, json, threading, tempfile, urllib.request, urllib.error
import socket
_original_getaddrinfo = socket.getaddrinfo
def fixture_getaddrinfo(host, *args, **kwargs):
    if host not in ("127.0.0.1", "::1", "localhost", None):
        raise OSError("nonfixture_network_denied")
    return _original_getaddrinfo(host, *args, **kwargs)
socket.getaddrinfo = fixture_getaddrinfo
from http.server import ThreadingHTTPServer
from services.system.msc_master_ownership import ENTRYPOINTS
out = []
for mode in ENTRYPOINTS:
    module = importlib.import_module(mode)
    server = ThreadingHTTPServer(("127.0.0.1", 0), module.H)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = "http://127.0.0.1:" + str(server.server_port)
        def get(path):
            with urllib.request.urlopen(base + path, timeout=5) as response:
                return json.load(response)
        health = get("/api/health")
        contract = get("/api/master/runtime-contract")
        assert health["ok"] and health["service"] == "master-system", health
        assert health["runtime_contract"] == contract, (health, contract)
        assert contract["entrypoint"] == mode, contract
        assert get("/api/master/boot-readiness")["stage"] == "unmanaged"
        assert get("/api/master/configuration-rollout")["status"] == "unavailable_or_unmanaged"
        assert health["boot_readiness"]["boot_managed"] is False
        inventory = get("/api/master/component-inventory")
        topology = get("/api/master/topology")
        catalog = get("/api/master/capability-catalog")
        compatibility = get("/api/master/compatibility")
        assert get("/api/master/component-contracts")["entrypoint"] == mode
        assert catalog["entrypoint"] == compatibility["entrypoint"] == mode
        assert not catalog["grants_authority"] and not compatibility["grants_authority"]
        assert inventory["entrypoint"] == topology["entrypoint"] == mode
        assert not inventory["grants_authority"] and not topology["grants_authority"]
        assert any(row["id"] == "master.db" for row in inventory["components"])
        if mode != "server":
            brain = get("/api/brain/state")
            assert brain["ok"], brain
            assert brain["snapshot_consistency"]["cross_store_atomic"] is False
            assert brain["snapshot_consistency"]["stores"]
            def post(path, payload):
                req = urllib.request.Request(base + path, data=json.dumps(payload).encode(),
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=15) as response:
                    return json.load(response)
            before = get("/api/brain/state")
            try:
                post("/api/brain/cycle", {"goal": "fixture", "contract_revision": 1, "observations": []})
            except urllib.error.HTTPError as exc:
                assert exc.code == 400, exc.code
                exc.close()
            else:
                raise AssertionError("invalid explicit request accepted")
            assert get("/api/brain/state").get("summary") == before.get("summary")
            try:
                post("/api/brain/cycle", {"goal": "Must not dispatch", "contract_revision": 99})
            except urllib.error.HTTPError as exc:
                assert exc.code == 409, exc.code
                assert json.load(exc)["dispatch_performed"] is False
                exc.close()
            else:
                raise AssertionError("unsupported contract accepted")
            after = get("/api/brain/state")
            assert before.get("summary") == after.get("summary"), (before, after)
            result = post("/api/brain/cycle", {"goal": "Synthetic entrypoint parity", "contract_revision": 1})
            assert result["compatibility"]["mode"] == "explicit"
            from services.system.msc_component_contracts import validate_success
            validate_success("brain.cycle", result)
            cycle = result["cycle"]
            assert cycle["action"]["may_execute"] is False, cycle["action"]
            assert cycle["lineage"]["correlation_id"] == cycle["runtime_context"]["run_id"]
            assert all(row["correlation_id"] == cycle["lineage"]["correlation_id"] for row in cycle["trace"])
            assert [row["parent_effect_id"] for row in cycle["trace"]] == [None] + [row["effect_id"] for row in cycle["trace"][:-1]]
            assert cycle["runtime_context"]["grants_authority"] is False
            try:
                post("/api/brain/cycle", {"goal": "forged", "runtime_context": {"principal": "owner"}})
            except urllib.error.HTTPError as exc:
                assert exc.code == 400, exc.code
                exc.close()
            else:
                raise AssertionError("client-supplied context was accepted")
        # Attach an actual failed barrier to the same handler and ensure POST is held.
        from services.system.msc_master_readiness import BootReadiness
        failed = BootReadiness(mode, tempfile.gettempdir(), checker=lambda *_: [])
        failed.start()
        server.master_readiness = failed
        request = urllib.request.Request(base + '/api/master/tasks', data=b'{"title":"held fixture"}', headers={'Content-Type':'application/json'})
        try:
            urllib.request.urlopen(request, timeout=5)
        except urllib.error.HTTPError as exc:
            assert exc.code == 503, exc.code
            assert json.load(exc)['error'] == 'boot_write_unavailable'
            exc.close()
        else:
            raise AssertionError('degraded boot admitted mutation')
        assert get('/api/health')['boot_readiness']['stage'] == 'degraded'
        assert get('/api/master/boot-readiness')['local_mutation_boot_gate_open'] is False
        try:
            get('/api/master/work')
        except urllib.error.HTTPError as exc:
            assert exc.code == 503 and json.load(exc)['error'] == 'boot_diagnostic_only'
            exc.close()
        else:
            raise AssertionError('legacy write-on-read route admitted in degraded boot')
        out.append(mode)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
print(json.dumps(out))
"""
        with tempfile.TemporaryDirectory() as tmp:
            # Never forward ambient MSC credentials, provider destinations or proxy settings.
            env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG") if key in os.environ}
            env.update(MASTER_DATA_DIR=tmp, MASTER_INGEST_URL="http://127.0.0.1:9",
                       MASTER_SANDBOX_URL="http://127.0.0.1:9", MSC_CONNECTOR_INTERNAL_URL="")
            result = subprocess.run([sys.executable, "-c", code], env=env,
                                    capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout.splitlines()[-1]), list(ENTRYPOINTS))
