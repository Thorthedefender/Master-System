"""PR37-023: pure dry-run preview for the live proxy resource envelope.

Only resource limits can be proposed here, and never above the validated
startup ceilings. No secret, destination, identity or permission edits.
"""
from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Mapping
import math
import time
from types import MappingProxyType

SCHEMA = "MSC-CONFIG-ROLLOUT-PREVIEW-1.0"
KEYS = ("MASTER_INGEST_PROXY_MAX_BODY", "MASTER_INGEST_UPLOAD_MAX_BODY",
        "MASTER_INGEST_PROXY_TIMEOUT_SECONDS")
PREVIEW_TTL_SECONDS = 30
_REQUIRED_PEERS = ("msc-ingest-node", "msc-receipt-sandbox")


class RolloutConflict(RuntimeError):
    pass


def validated_limits(values, ceilings):
    if not isinstance(values, Mapping) or set(values) != set(KEYS):
        raise ValueError("invalid_rollout_keys")
    result = {}
    for key in KEYS:
        value = values[key]
        if key == KEYS[2]:
            if type(value) not in (int, float) or not math.isfinite(value) or not .1 <= value <= ceilings[key]:
                raise ValueError("invalid_rollout_timeout")
            result[key] = float(value)
        else:
            if type(value) is not int or not 1 <= value <= ceilings[key]:
                raise ValueError("invalid_rollout_body_limit")
            result[key] = value
    if result[KEYS[0]] > result[KEYS[1]]:
        raise ValueError("conflicting_rollout_limits")
    return result


def dependency_signature(boot, inventory):
    """Compare stable evidence semantics, not timestamps or raw peer URLs."""
    peers = {r["id"]: r for r in inventory.get("components", []) if r.get("id") in _REQUIRED_PEERS}
    master = next((r for r in inventory.get("components", []) if r.get("id") == "master.db"), {})
    signature = (boot.get("stage"), boot.get("local_mutation_boot_gate_open"),
                 master.get("storage"),
                 tuple((name, peers.get(name, {}).get("configured"),
                        peers.get(name, {}).get("reachability"),
                        peers.get(name, {}).get("health")) for name in _REQUIRED_PEERS))
    ready = (signature[:3] == ("ready_local", True, "present")
             and all(row[1:] == (True, "reachable", "healthy") for row in signature[3]))
    return signature, ready


@dataclass(frozen=True, repr=False)
class RolloutPreview:
    revision: int
    candidate: object
    dependency_signature: tuple
    issued: float
    startup_identity: str
    action: str = "activate"
    rollback_target: int | None = None

    def report(self):
        return {"schema": SCHEMA, "expected_revision": self.revision,
                "candidate": dict(self.candidate), "action": self.action,
                "rollback_target": self.rollback_target,
                "impact": ["ordinary_proxy_body_limit", "streaming_upload_limit", "proxy_socket_timeout"],
                "expires_in_seconds": PREVIEW_TTL_SECONDS,
                "activation_performed": False, "host_compatibility_verified": False,
                "grants_authority": False}


def prepare_preview(active, revision, patch, ceilings, dependencies, startup_identity,
                    *, now=time.monotonic, action="activate", rollback_target=None):
    if type(revision) is not int or revision < 1:
        raise ValueError("invalid_rollout_revision")
    if type(patch) is not dict or not patch or not set(patch) <= set(KEYS):
        raise ValueError("invalid_rollout_patch")
    candidate = validated_limits({**active, **patch}, ceilings)
    signature, ready = dependencies
    if not ready:
        raise RolloutConflict("rollout_dependencies_unverified")
    return RolloutPreview(revision, MappingProxyType(candidate), signature, now(),
                          startup_identity, action, rollback_target)


def revalidate_preview(preview, active_revision, ceilings, dependencies, startup_identity,
                       *, now=time.monotonic):
    if type(preview) is not RolloutPreview or preview.startup_identity != startup_identity:
        raise RolloutConflict("rollout_startup_changed")
    age = now() - preview.issued
    if not math.isfinite(age) or not 0 <= age <= PREVIEW_TTL_SECONDS:
        raise RolloutConflict("rollout_preview_expired")
    if active_revision != preview.revision:
        raise RolloutConflict("rollout_revision_changed")
    signature, ready = dependencies
    if not ready or signature != preview.dependency_signature:
        raise RolloutConflict("rollout_dependency_changed")
    return validated_limits(preview.candidate, ceilings)
