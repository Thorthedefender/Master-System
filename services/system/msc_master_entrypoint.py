"""Shared Master entrypoint bootstrap and truthful capability contract.

The older scripts remain supported compatibility profiles, not four separate
Master AIs. They share one ownership fence and HTTP startup lifecycle, while
the portable runtime retains its additional service and monitoring routes.
The contract describes wired routes, not observed health or authorization.
"""
from __future__ import annotations

import threading
import sqlite3
from http.server import ThreadingHTTPServer

from services.system.msc_master_ownership import ENTRYPOINTS, STORES
from services.system.msc_master_readiness import BootReadiness
from services.system.msc_master_lifecycle import LifecycleCoordinator
from services.system.msc_master_config import startup_snapshot
from services.system.msc_master_inventory import component_inventory
from services.system.msc_config_rollout_preview import dependency_signature
from services.system.msc_master_config_rollout import ConfigRolloutStore

SCHEMA = "MSC-MASTER-ENTRYPOINT-1.0"
CONTRACT_PATH = "/api/master/runtime-contract"
_BRAIN = ("/api/brain/state", "/api/brain/cycle", "/api/brain/feedback")


def runtime_contract(entrypoint: str) -> dict:
    if entrypoint not in ENTRYPOINTS:
        raise ValueError("unknown_master_entrypoint")
    layer = ENTRYPOINTS.index(entrypoint)
    active = ENTRYPOINTS[:layer + 1]
    config, _ = startup_snapshot()
    managed = config is not None and config.entrypoint == entrypoint
    return {
        "schema": SCHEMA,
        "environment": config.values.get("MSC_MASTER_ENVIRONMENT", "production") if managed else "unmanaged",
        "environment_root_bound": managed,
        "lab_runtime_available": False,
        "lab_interface_registry_route": "/api/master/lab-interface-registry",
        "lab_dispatch_allowed": False,
        "lab_request_preview_route": "/api/master/lab-request-preview",
        "lab_result_review_route": "/api/master/lab-result-review-preview",
        "lab_result_auto_apply": False,
        "operational_coverage_route": "/api/master/operational-coverage",
        "pr36_integration_map_route": "/api/master/pr36-integration-map",
        "architecture_acceptance_route": "/api/master/architecture-acceptance",
        "entrypoint": entrypoint,
        "profile": "canonical" if entrypoint == "server_runtime" else "compatibility",
        "health_route": "/api/health",
        "contract_route": CONTRACT_PATH,
        "store_owner_layers": list(active),
        "declared_store_count": sum(len(STORES[owner]) for owner in active),
        "candidate_brain_routes": list(_BRAIN) if layer >= 1 else [],
        "executive_fabrics_wired": layer >= 2,
        "portable_runtime_wired": layer >= 3,
        "candidate_cycle_external_execution": False,
        "route_inventory_is_live_readiness": False,
        "grants_authority": False,
    }


def serve_master(host, port, handler, *, server_factory=ThreadingHTTPServer, monitor=None, state_dir=None):
    """Bind before starting optional background monitor; close on every exit."""
    runtime_contract(handler.runtime_entrypoint)
    stop = threading.Event()
    worker = None
    # Binding failures must not leave a monitor running.
    lifecycle = LifecycleCoordinator(state_dir, handler.runtime_entrypoint) if state_dir is not None else None
    readiness = None
    fault = "bind_failed"
    try:
      with server_factory((host, port), handler) as server:
        fault = "startup_failed"
        try:
            if lifecycle is not None:
                server.master_lifecycle = lifecycle
            if state_dir is not None:
                readiness = BootReadiness(handler.runtime_entrypoint, state_dir)
                server.master_readiness = readiness
                readiness.start()
                lifecycle.start(readiness.allows_local_mutation(), reason=readiness.snapshot()["reason"])
                config, identity = startup_snapshot()
                if config is not None and handler.runtime_entrypoint != 'server':
                    server.master_config_rollout_required = True
                    if readiness.allows_local_mutation():
                        try:
                            server.master_config_rollout = ConfigRolloutStore(
                                state_dir, config, identity,
                                lambda: dependency_signature(readiness.snapshot(), component_inventory(handler.runtime_entrypoint, state_dir)))
                        except (OSError, ValueError, RuntimeError, sqlite3.Error):
                            # Hold managed proxies rather than silently ignoring a damaged envelope.
                            server.master_config_rollout = None
            if monitor is not None and (readiness is None or readiness.allows_local_mutation()):
                worker = threading.Thread(target=monitor, args=(stop,),
                                          name="msc-host-notification-monitor", daemon=True)
                worker.start()
            fault = "serve_failed"
            server.serve_forever()
            fault = None
        except KeyboardInterrupt:
            # An operator interrupt while serving is a normal cooperative stop.
            if fault == "serve_failed":
                fault = None
            raise
        finally:
            # Signal the local worker even if another shutdown hook faults.
            # Never skip its bounded join or manufacture a successful drain.
            stop.set()
            try:
                if readiness is not None:
                    readiness.stop()
            except BaseException:
                fault = fault or "shutdown_failed"
                raise
            finally:
                try:
                    if lifecycle is not None:
                        lifecycle.begin_drain(fault=fault)
                finally:
                    if worker is not None and worker.ident is not None:
                        worker.join(timeout=2.0)
                # Reaching here means the drain was actually recorded.
                if lifecycle is not None:
                    lifecycle.finish(worker_stopped=worker is None or not worker.is_alive(), fault=fault)
    finally:
        # Bind failure precedes worker creation but still closes the generation.
        if lifecycle is not None and lifecycle.stage == "booting":
            lifecycle.begin_drain(fault=fault)
            lifecycle.finish(worker_stopped=True, fault=fault)
