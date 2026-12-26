"""PR37-009: bounded startup evidence and fail-closed local mutation gate.

Checks occur after native initialization/migrations, before script HTTP serving.
Read-only schema access is not full integrity, migration or host acceptance.
Liveness stays distinct from readiness. External dependencies are reported
separately: local store readiness does not certify external dispatch.
"""
from __future__ import annotations

from pathlib import Path
import sqlite3
import threading

from services.system.msc_master_ownership import ENTRYPOINTS, STORES, owned_path, OwnershipError
from services.system.msc_master_inventory import component_inventory

SCHEMA = "MSC-MASTER-BOOT-READINESS-1.0"
READINESS_PATH = "/api/master/boot-readiness"
STARTUP_TIMEOUT_SECONDS = 5.0


def check_local_stores(entrypoint, root):
    rows = []
    for owner in ENTRYPOINTS[:ENTRYPOINTS.index(entrypoint) + 1]:
        for filename in STORES[owner]:
            status = "unavailable"
            try:
                path = owned_path(Path(root), owner, filename)
                if not path.is_file():
                    status = "missing"
                else:
                    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=.25)
                    try:
                        connection.execute("PRAGMA schema_version").fetchone()
                        table = connection.execute(
                            "SELECT name FROM sqlite_master WHERE type='table' LIMIT 1").fetchone()
                        status = "schema_readable" if table else "empty_schema"
                    finally:
                        connection.close()
            except (OSError, sqlite3.Error, OwnershipError, RuntimeError):
                status = "unavailable"
            rows.append({"store": filename, "status": status})
    return rows


class BootReadiness:
    def __init__(self, entrypoint, root, *, checker=check_local_stores):
        if entrypoint not in ENTRYPOINTS:
            raise ValueError("unknown_master_entrypoint")
        self.entrypoint = entrypoint
        self.root = Path(root)
        self.checker = checker
        self._lock = threading.Lock()
        self._stage = "booting"
        self._reason = "not_checked"
        self._rows = []

    def start(self, timeout=STARTUP_TIMEOUT_SECONDS):
        with self._lock:
            if self._stage != "booting":
                raise RuntimeError("boot_already_started")
            self._stage = "checking"
            self._reason = "local_store_check_pending"
        complete = threading.Event()
        outcome = []
        def inspect():
            try:
                outcome.append(self.checker(self.entrypoint, self.root))
            except Exception:
                outcome.append(None)
            finally:
                complete.set()
        try:
            threading.Thread(target=inspect, daemon=True, name="msc-boot-local-check").start()
            finished = complete.wait(timeout)
        except Exception:
            finished = False
        with self._lock:
            if self._stage != "checking":
                return
            if not finished:
                self._stage, self._reason = "degraded", "local_store_check_timeout"
                return
            rows = outcome[0] if outcome else None
            required = {name for owner in ENTRYPOINTS[:ENTRYPOINTS.index(self.entrypoint) + 1]
                        for name in STORES[owner]}
            if (not isinstance(rows, list) or any(not isinstance(row, dict)
                    or type(row.get("store")) is not str or type(row.get("status")) is not str for row in rows)):
                self._stage, self._reason = "degraded", "local_store_check_failed"
                return
            self._rows = [{"store": row.get("store"), "status": row.get("status")} for row in rows]
            if (len(self._rows) == len(required)
                    and {row["store"] for row in self._rows} == required
                    and all(row["status"] == "schema_readable" for row in self._rows)):
                self._stage, self._reason = "ready_local", "local_schema_access_verified"
            else:
                self._stage, self._reason = "degraded", "required_local_store_unavailable"

    def allows_local_mutation(self):
        with self._lock:
            return self._stage == "ready_local"

    def stop(self):
        with self._lock:
            self._stage, self._reason = "stopping", "server_shutdown"

    def snapshot(self):
        with self._lock:
            return {"schema": SCHEMA, "entrypoint": self.entrypoint, "boot_managed": True,
                    "stage": self._stage, "reason": self._reason,
                    "stores": [dict(row) for row in self._rows],
                    "local_mutation_boot_gate_open": self._stage == "ready_local",
                    "full_readiness_verified": False, "grants_authority": False}

    def report(self, *, environ=None, cache=None):
        result = self.snapshot()
        inventory = component_inventory(self.entrypoint, self.root, environ=environ, cache=cache)
        dependencies = [row for row in inventory["components"] if row["kind"] == "native_service"]
        # Ingest/sandbox are dependencies of the integrated profile; connector
        # is optional. Unknown evidence must never imply global readiness.
        required = {"msc-ingest-node", "msc-receipt-sandbox"} if ENTRYPOINTS.index(self.entrypoint) >= 1 else set()
        from services.system.msc_master_degraded_policy import peer_health_hold
        relevant = required | {row["id"] for row in dependencies if row.get("configured") is True}
        concerns = []
        for name in sorted(relevant):
            reason = peer_health_hold(name, inventory)
            if reason is not None:
                concerns.append({"id": name, "required": name in required, "reason": reason})
        required_healthy = not any(row["required"] for row in concerns)
        operational_stage = ("degraded_local" if not result["local_mutation_boot_gate_open"]
                             else "local_ready_dependency_unverified" if not required_healthy
                             else "local_ready_dependencies_observed")
        return {**result, "external_dependencies": dependencies, "dependency_concerns": concerns,
                "operational_stage": operational_stage, "required_dependencies_healthy": required_healthy,
                "external_dispatch_verified": False, "boot_evidence_is_not_continuous": True}


def unmanaged_snapshot(entrypoint):
    return {"schema": SCHEMA, "entrypoint": entrypoint, "boot_managed": False,
            "stage": "unmanaged", "reason": "script_boot_barrier_not_exercised",
            "stores": [], "local_mutation_boot_gate_open": False,
            "full_readiness_verified": False, "grants_authority": False}
