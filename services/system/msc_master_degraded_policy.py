"""PR37-018: explicit degraded policy, not an authorization bypass."""
from __future__ import annotations

from services.system.msc_master_ownership import ENTRYPOINTS, owned_path, OwnershipError

SCHEMA = "MSC-MASTER-DEGRADED-POLICY-1.0"
POLICY_PATH = "/api/master/degraded-policy"
WORLD_READ = "/api/world/state"


def independent_world_read(entrypoint, root, boot):
    if (entrypoint not in ENTRYPOINTS or ENTRYPOINTS.index(entrypoint) < 1
            or boot.get("stage") != "degraded"):
        return False
    if not any(row.get("store") == "world-model.sqlite3" and row.get("status") == "schema_readable"
               for row in boot.get("stores", [])):
        return False
    try:
        return owned_path(root, "server_integrated", "world-model.sqlite3").is_file()
    except (OSError, OwnershipError, RuntimeError):
        return False


def degraded_policy(entrypoint, root, boot):
    return {"schema": SCHEMA, "entrypoint": entrypoint, "boot_stage": boot.get("stage"),
            "independent_world_read_available": independent_world_read(entrypoint, root, boot),
            "unclassified_get": "hold_during_degraded_boot",
            "local_mutation": "hold_during_degraded_boot",
            "proxy_mutation": "hold_when_explicit_dependency_failure_observed",
            "unknown_peer_health": "existing_transport_boundary_not_verified",
            "automatic_retry_or_fallback_write": False, "grants_authority": False}


def proxy_write_held(method, label, evidence):
    if method not in {"POST", "DELETE"} or label not in {"ingest", "sandbox"}:
        return False
    name = {"ingest": "msc-ingest-node", "sandbox": "msc-receipt-sandbox"}[label]
    for row in evidence.get("components", []):
        if row.get("id") == name:
            return (row.get("reachability") in {"disabled", "unreachable", "invalid_configuration"}
                    or row.get("health") == "unhealthy")
    return False
