"""PR37-018: explicit degraded policy, not an authorization bypass."""
from __future__ import annotations

from services.system.msc_master_ownership import ENTRYPOINTS, owned_path, OwnershipError
from services.system.msc_master_inventory import TTL_SECONDS
from services.system.msc_clock_integrity import utc_timestamp

SCHEMA = "MSC-MASTER-DEGRADED-POLICY-1.0"
POLICY_PATH = "/api/master/degraded-policy"
WORLD_READ = "/api/world/state"


_BOOT_STAGES = frozenset({"booting", "checking", "degraded", "ready_local", "stopping"})
_MAX_STORE_OBSERVATIONS = 128


def _boot_stage(boot):
    value = boot.get("stage") if type(boot) is dict else None
    return value if type(value) is str and value in _BOOT_STAGES else "unknown"


def _world_read_observation(entrypoint, root, boot):
    """Conservative classification of the existing local read eligibility.

    A recorded schema observation and present path are not live health or
    authorization. Malformed or contradictory receipts cannot be positive.
    """
    if type(entrypoint) is not str or entrypoint not in ENTRYPOINTS or ENTRYPOINTS.index(entrypoint) < 1:
        return False, "world_not_owned_by_entrypoint"
    if _boot_stage(boot) != "degraded":
        return False, "boot_not_confirmed_degraded"
    rows = boot.get("stores")
    if type(rows) is not list or len(rows) > _MAX_STORE_OBSERVATIONS:
        return False, "invalid_store_observations"
    observations = {}
    for row in rows:
        if (type(row) is not dict or type(row.get("store")) is not str
                or type(row.get("status")) is not str):
            return False, "invalid_store_observations"
        if row["store"] in observations:
            return False, "conflicting_store_observations"
        observations[row["store"]] = row["status"]
    if observations.get("world-model.sqlite3") != "schema_readable":
        return False, "world_schema_not_observed_readable"
    try:
        if not owned_path(root, "server_integrated", "world-model.sqlite3").is_file():
            return False, "world_path_unavailable"
    except (OSError, OwnershipError, RuntimeError):
        return False, "world_path_unavailable"
    return True, "recorded_schema_readable_path_present"


def independent_world_read(entrypoint, root, boot):
    return _world_read_observation(entrypoint, root, boot)[0]


def degraded_policy(entrypoint, root, boot):
    available, reason = _world_read_observation(entrypoint, root, boot)
    return {"schema": SCHEMA,
            "entrypoint": entrypoint if type(entrypoint) is str and entrypoint in ENTRYPOINTS else "unknown",
            "boot_stage": _boot_stage(boot),
            "independent_world_read_available": available,
            "independent_world_read_reason": reason,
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
    if (type(row.get("source_revision")) is not str or not 1<=len(row["source_revision"])<=128
            or type(row.get("last_observation_at")) is not str or not row["last_observation_at"]):
        return "dependency_evidence_identity_missing"
    try:
        utc_timestamp(row["last_observation_at"])
    except ValueError:
        return "dependency_observation_time_invalid"
    return None


def proxy_write_held(method, label, evidence):
    if type(method) is str and method=="GET":
        return False
    if type(method) is not str or method not in {"POST","DELETE"}:
        return True
    name={"ingest":"msc-ingest-node","sandbox":"msc-receipt-sandbox"}.get(label)
    return name is None or peer_health_hold(name,evidence) is not None
