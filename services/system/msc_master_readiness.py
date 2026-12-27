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
import time
import math
from datetime import datetime, timezone

from services.system.msc_master_ownership import ENTRYPOINTS, STORES, owned_path, OwnershipError
from services.system.msc_master_inventory import component_inventory
from services.system.msc_master_record_integrity import startup_record_review

SCHEMA = "MSC-MASTER-BOOT-READINESS-1.0"
READINESS_PATH = "/api/master/boot-readiness"
PROBE_SCHEMA = "MSC-MASTER-HEALTH-PROBE-1.0"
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
                        if filename == "master.db" and table:
                            # A bounded sample is diagnostic, not a whole-store
                            # integrity claim. A positively observed malformed
                            # row holds this store without deleting or repairing it.
                            connection.execute("PRAGMA query_only=ON")
                            connection.execute("BEGIN")
                            review = startup_record_review(connection)
                            if review["malformed_sample_observed"]:
                                status = "record_integrity_held"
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
        self._deadline = None
        self._observed_monotonic = None
        self._observed_wall = None
        self._duration = None

    def start(self, timeout=STARTUP_TIMEOUT_SECONDS):
        if type(timeout) not in (int,float) or not 0<timeout<=STARTUP_TIMEOUT_SECONDS or not math.isfinite(timeout):
            raise ValueError("invalid_boot_probe_deadline")
        started=time.monotonic()
        with self._lock:
            if self._stage != "booting":
                raise RuntimeError("boot_already_started")
            self._stage = "checking"
            self._reason = "local_store_check_pending"
            self._deadline = timeout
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
            elapsed=time.monotonic()-started
            self._duration=elapsed if math.isfinite(elapsed) and elapsed>=0 else None
            if not finished:
                self._stage, self._reason = "degraded", "local_store_check_timeout"
                return
            self._observed_monotonic=time.monotonic()
            self._observed_wall=datetime.now(timezone.utc).isoformat()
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
            age=time.monotonic()-self._observed_monotonic if self._observed_monotonic is not None else None
            age=age if age is not None and math.isfinite(age) and age>=0 else None
            return {"schema": SCHEMA, "entrypoint": self.entrypoint, "boot_managed": True,
                    "local_check_deadline_seconds":self._deadline,"local_check_duration_seconds":self._duration,
                    "local_check_completed_at":self._observed_wall,"local_check_age_seconds":age,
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
                "external_dispatch_verified": False, "boot_evidence_is_not_continuous": True,
                "dependency_probe_contract":{"schema":PROBE_SCHEMA,"scope":"separate_dependency_observations",
                    "required_count":len(required),"required_observation_status":
                    ("not_required_by_profile" if not required else "observed" if required_healthy else "held"),
                    "grants_authority":False},
                "degraded_capability_observations":{
                    "local_mutation_boot_gate":"open_not_authorization" if result["local_mutation_boot_gate_open"] else "held",
                    "required_peer_operations":"dependency_observation_only" if required_healthy and required else "held" if required else "not_required_by_profile",
                    "optional_peer_concerns":[row["id"] for row in concerns if not row["required"]],
                    "additional_policy_checks_required":True,"grants_authority":False}}


def liveness_probe_contract(boot, responding):
    """Describe separate liveness/boot-gate evidence without probing peers."""
    valid=type(boot) is dict and boot.get("schema")==SCHEMA
    stage=boot.get("stage") if valid else "unknown"
    gate=bool(valid and boot.get("boot_managed") is True and stage=="ready_local"
              and boot.get("local_mutation_boot_gate_open") is True)
    age=boot.get("local_check_age_seconds") if valid else None
    if type(age) not in (int,float) or not 0<=age<=1e308:
        age=None
    deadline=boot.get("local_check_deadline_seconds") if valid else None
    if type(deadline) not in (int,float) or not 0<deadline<=STARTUP_TIMEOUT_SECONDS:
        deadline=None
    return {"schema":PROBE_SCHEMA,"liveness":"responding" if responding is True else "unknown",
            "local_readiness":"boot_gate_open_not_continuous" if gate else "held_or_unmanaged",
            "boot_stage":stage if stage in ("booting","checking","ready_local","degraded","stopping","unmanaged") else "unknown",
            "boot_check_age_seconds":age,"boot_check_deadline_seconds":deadline,
            "dependency_status":"not_probed_by_liveness_endpoint","continuous_readiness_verified":False,
            "local_mutation_boot_gate_open":gate,"degraded_capabilities":"separate_readiness_and_policy_report",
            "grants_authority":False,"host_acceptance_verified":False}


def unmanaged_snapshot(entrypoint):
    return {"schema": SCHEMA, "entrypoint": entrypoint, "boot_managed": False,
            "stage": "unmanaged", "reason": "script_boot_barrier_not_exercised",
            "local_check_deadline_seconds":None,"local_check_duration_seconds":None,
            "local_check_completed_at":None,"local_check_age_seconds":None,
            "stores": [], "local_mutation_boot_gate_open": False,
            "full_readiness_verified": False, "grants_authority": False}
