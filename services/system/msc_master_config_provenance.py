"""PR37-022: redacted startup configuration provenance and drift preview.

Never hash or serialize private values. The public fingerprint describes
only the redacted projection. An opaque per-process activation identifier
distinguishes managed boots; it is not a durable configuration revision.
"""
from __future__ import annotations

import hashlib
import json

from services.system.msc_master_config import ConfigError, parse_master_config, startup_snapshot

SCHEMA = "MSC-MASTER-CONFIG-PROVENANCE-1.0"
PROVENANCE_PATH = "/api/master/configuration-provenance"
_PUBLIC = frozenset({"MASTER_CONFIG_SCHEMA_VERSION", "MASTER_PORT",
                     "MASTER_INGEST_PROXY_MAX_BODY", "MASTER_INGEST_UPLOAD_MAX_BODY",
                     "MASTER_INGEST_PROXY_TIMEOUT_SECONDS", "MSC_REQUIRE_CONNECTOR_ADMIN_ROLE",
                     "MSC_REQUIRE_PERSON_AUTH", "MSC_REMOTE_PUBLIC"})


def projection(config):
    rows = []
    for key in sorted(config.values):
        value = config.values[key]
        item = {"key": key, "source": config.sources[key], "redacted": key not in _PUBLIC}
        if key in _PUBLIC:
            item["value"] = value
        else:
            # No raw value, length, suffix, digest, hostname or path.
            item["configured"] = bool(value)
        rows.append(item)
    return rows


def fingerprint(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def configuration_provenance(entrypoint, root, *, environ=None, startup=None):
    active, revision = startup_snapshot() if startup is None else startup
    if active is not None and active.entrypoint != entrypoint:
        active, revision = None, None
    rows = projection(active) if active is not None else []
    report = {"schema": SCHEMA, "entrypoint": entrypoint,
              "managed_startup": active is not None, "activation_revision": revision,
              "active": rows, "public_fingerprint": fingerprint(rows) if active else None,
              "fingerprint_covers_private_values": False, "durable_revision": False,
              "activation_performed": False, "complete_project_configuration": False,
              "grants_authority": False}
    try:
        candidate = parse_master_config(entrypoint, root, environ)
    except ConfigError as exc:
        return {**report, "candidate_valid": False,
                "candidate_error": {"code": exc.code, "key": exc.key},
                "changes": [], "drift_known": False}
    proposed = projection(candidate)
    changes = []
    if active is not None:
        old_rows = {row["key"]: row for row in rows}
        for row in proposed:
            key = row["key"]
            if (active.values[key] != candidate.values[key]
                    or active.sources[key] != candidate.sources[key]):
                changes.append({"key": key, "before": old_rows[key], "after": row,
                                "value_changed": active.values[key] != candidate.values[key],
                                "source_changed": active.sources[key] != candidate.sources[key]})
    return {**report, "candidate_valid": True, "candidate": proposed,
            "candidate_public_fingerprint": fingerprint(proposed), "changes": changes,
            "drift_known": active is not None,
            "restart_required_for_declared_subset": bool(changes) if active else None}
