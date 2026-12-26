"""PR37-026: isolated native diagnostic dependency fixture.

Explicit Python test harness only. No environment toggle, HTTP input,
production credentials, network fallback or authenticated identity grant.
"""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import MappingProxyType
from threading import Lock
import sqlite3

from services.system.msc_master_ownership import ENTRYPOINTS, STORES, owned_path
from services.system.msc_master_inventory import ProbeCache, component_inventory
from services.system.msc_master_readiness import BootReadiness
from services.system.msc_master_topology import topology_report
from services.system.msc_master_runtime_context import RuntimeContext
from services.system.msc_master_config import parse_master_config

_ENDPOINTS = MappingProxyType({
    "MASTER_INGEST_URL": "http://fixture-ingest.invalid",
    "MASTER_SANDBOX_URL": "http://fixture-sandbox.invalid",
    "MSC_CONNECTOR_INTERNAL_URL": "",
})
_FAKE_RUN_ID = "00000000-0000-4000-8000-000000000001"


class SyntheticDependencies:
    def __init__(self, entrypoint, root):
        self.entrypoint = entrypoint
        self.root = Path(root)
        self.environ = MappingProxyType({**_ENDPOINTS, "MASTER_DATA_DIR": str(root),
                                        "MASTER_HOST": "127.0.0.1", "MASTER_PORT": "0"})
        self.config = parse_master_config(entrypoint, self.root, self.environ)
        self._lock = Lock()
        self._now = 0.0
        self._responses = {url: ("reachable", "healthy") for url in _ENDPOINTS.values() if url}
        self.calls = []
        self.cache = ProbeCache(probe=self._probe, clock=self.clock, evidence_source="synthetic_fixture")
        self.readiness = BootReadiness(entrypoint, self.root)
        self._closed = False

    def _check(self):
        if self._closed:
            raise RuntimeError("synthetic_fixture_closed")

    def clock(self):
        with self._lock:
            return self._now

    def advance_clock(self, seconds):
        if type(seconds) not in (float, int) or not 0 <= seconds <= 3600:
            raise ValueError("invalid_fixture_clock_step")
        with self._lock:
            self._now += seconds

    def set_peer(self, endpoint, reachability, health):
        self._check()
        if endpoint not in self._responses or reachability not in {"reachable", "unreachable"} or health not in {"healthy", "unhealthy", "unknown"}:
            raise ValueError("unknown_synthetic_peer_or_status")
        with self._lock:
            self._responses[endpoint] = (reachability, health)

    def _probe(self, base):
        with self._lock:
            self.calls.append(base)
            # Unknown target cannot cause a real network call.
            return self._responses.get(base, ("invalid_configuration", "unknown"))

    def seed_schema(self):
        self._check()
        for owner in ENTRYPOINTS[:ENTRYPOINTS.index(self.entrypoint)+1]:
            for name in STORES[owner]:
                path = owned_path(self.root, owner, name)
                con = sqlite3.connect(path)
                try:
                    with con:
                        con.execute("CREATE TABLE IF NOT EXISTS synthetic_fixture_marker(id INTEGER PRIMARY KEY)")
                finally:
                    con.close()

    def inventory(self):
        self._check()
        return component_inventory(self.entrypoint, self.root, environ=self.environ, cache=self.cache)

    def topology(self):
        self._check()
        return topology_report(self.entrypoint, self.root, environ=self.environ, cache=self.cache)

    def readiness_report(self):
        self._check()
        return self.readiness.report(environ=self.environ, cache=self.cache)

    def context(self, operation):
        self._check()
        # Still explicitly unattributed and legacy shared; never a forged user.
        return RuntimeContext(_FAKE_RUN_ID, operation)

    def close(self):
        self.readiness.stop()
        self._closed = True


@contextmanager
def synthetic_dependencies(entrypoint):
    if entrypoint not in ENTRYPOINTS:
        raise ValueError("unknown_master_entrypoint")
    with TemporaryDirectory(prefix="msc-synthetic-") as directory:
        fixture = SyntheticDependencies(entrypoint, Path(directory))
        try:
            yield fixture
        finally:
            fixture.close()
