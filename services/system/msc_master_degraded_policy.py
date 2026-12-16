"""PR37-018: explicit degraded policy, not an authorization bypass."""
from __future__ import annotations

from services.system.msc_master_ownership import ENTRYPOINTS, owned_path, OwnershipError
from services.system.msc_master_inventory import TTL_SECONDS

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
            "proxy_mutation": "hold_without_fresh_native_dependency_health",
            "unknown_peer_health": "hold_proxy_mutation",
            "automatic_retry_or_fallback_write": False, "grants_authority": False}


def peer_health_hold(name, evidence):
    """A positive, unique, fresh native sample is necessary, not authorization."""
    if type(evidence) is not dict or type(evidence.get("components")) is not list:
        return "missing_dependency_evidence"
    rows=evidence["components"]
    if len(rows)>128 or any(type(row) is not dict for row in rows):
        return "invalid_dependency_evidence"
    matches=[row for row in rows if row.get("id")==name]
    if len(matches)!=1:
        return "missing_or_conflicting_dependency"
    row=matches[0]
    if (row.get("configured") is not True or row.get("reachability")!="reachable"
            or row.get("health")!="healthy"):
        return "dependency_unavailable_or_unknown"
    if row.get("evidence")!="native_health_http" or row.get("freshness")!="current":
        return "dependency_evidence_unverified"
    age,ttl=row.get("evidence_age_seconds"),row.get("freshness_ttl_seconds")
    if (type(age) not in (int,float) or type(ttl) not in (int,float)
            or not 0<=age<ttl<=TTL_SECONDS):
        return "dependency_evidence_expired"
    if (type(row.get("source_revision")) is not str or not row["source_revision"]
            or type(row.get("last_observation_at")) is not str or not row["last_observation_at"]):
        return "dependency_evidence_identity_missing"
    return None


def proxy_write_held(method, label, evidence):
    if method not in {"POST","DELETE"}:
        return False
    name={"ingest":"msc-ingest-node","sandbox":"msc-receipt-sandbox"}.get(label)
    return name is None or peer_health_hold(name,evidence) is not None
