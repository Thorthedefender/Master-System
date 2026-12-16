"""Shared Master entrypoint bootstrap and truthful capability contract.

The older scripts remain supported compatibility profiles, not four separate
Master AIs. They share one ownership fence and HTTP startup lifecycle, while
the portable runtime retains its additional service and monitoring routes.
The contract describes wired routes, not observed health or authorization.
"""
from __future__ import annotations

import threading
from http.server import ThreadingHTTPServer

from services.system.msc_master_ownership import ENTRYPOINTS, STORES
from services.system.msc_master_readiness import BootReadiness

SCHEMA = "MSC-MASTER-ENTRYPOINT-1.0"
CONTRACT_PATH = "/api/master/runtime-contract"
_BRAIN = ("/api/brain/state", "/api/brain/cycle", "/api/brain/feedback")


def runtime_contract(entrypoint: str) -> dict:
    if entrypoint not in ENTRYPOINTS:
        raise ValueError("unknown_master_entrypoint")
    layer = ENTRYPOINTS.index(entrypoint)
    active = ENTRYPOINTS[:layer + 1]
    return {
        "schema": SCHEMA,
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
    with server_factory((host, port), handler) as server:
        readiness = None
        try:
            if state_dir is not None:
                readiness = BootReadiness(handler.runtime_entrypoint, state_dir)
                server.master_readiness = readiness
                readiness.start()
            if monitor is not None and (readiness is None or readiness.allows_local_mutation()):
                worker = threading.Thread(target=monitor, args=(stop,),
                                          name="msc-host-notification-monitor", daemon=True)
                worker.start()
            server.serve_forever()
        finally:
            if readiness is not None:
                readiness.stop()
            stop.set()
            if worker is not None and worker.ident is not None:
                worker.join(timeout=2.0)
