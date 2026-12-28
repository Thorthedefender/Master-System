"""PR37-017: operation-level health evidence, never a permission grant."""
from __future__ import annotations

from services.system.msc_master_capabilities import REGISTRY
from services.system.msc_master_ownership import ENTRYPOINTS
from services.system.msc_master_inventory import component_inventory

SCHEMA = "MSC-CAPABILITY-HEALTH-1.0"
HEALTH_MATRIX_PATH = "/api/master/capability-health"
_EXECUTIVE_STORES = ("attention-fabric.sqlite3", "curiosity-fabric.sqlite3",
                     "conflict-resolution.sqlite3", "decision-matrix.sqlite3",
                     "homeostasis.sqlite3", "skill-fabric.sqlite3")


def capability_health(entrypoint, root, boot, *, inventory=None):
    if entrypoint not in ENTRYPOINTS:
        raise ValueError("unknown_master_entrypoint")
    evidence = inventory if inventory is not None else component_inventory(entrypoint, root)
    components = {row["id"]: row for row in evidence["components"]}
    boot_stores = {row["store"]: row["status"] for row in boot.get("stores", [])}
    layer = ENTRYPOINTS.index(entrypoint)
    rows = []
    for descriptor in REGISTRY.by_id.values():
        wired = layer >= descriptor.minimum_layer
        retired = descriptor.lifecycle == "retired"
        dependencies = list(descriptor.prerequisites)
        # Executive cognitive calls have additional runtime-dependent stores.
        # Obtain exact native filenames from ownership registry, not guesses.
        if layer >= 2 and descriptor.capability_id.startswith("brain."):
            from services.system.msc_master_ownership import STORES
            dependencies.extend(STORES["server_attention_integrated"])
        stores = [{"id": name, "storage": components.get(name, {}).get("storage", "unknown"),
                   "boot_schema": boot_stores.get(name, "unknown"),
                   "evidence": "path_inspection_and_boot_snapshot"} for name in dict.fromkeys(dependencies)]
        missing = any(row["storage"] != "present" for row in stores)
        verified_at_boot = all(row["boot_schema"] == "schema_readable" for row in stores)
        if retired:
            readiness = "disabled"
        elif not wired:
            readiness = "not_wired"
        elif missing:
            readiness = "dependency_unavailable"
        elif descriptor.method == "POST" and boot.get("local_mutation_boot_gate_open") is not True:
            readiness = "write_held"
        elif not verified_at_boot:
            readiness = "unverified"
        else:
            readiness = "boot_evidence_available"
        rows.append({"capability_id": descriptor.capability_id,
                     "operation": descriptor.method, "route": descriptor.route,
                     "availability": "retired" if retired else "wired" if wired else "not_wired",
                     "permission_requirement": descriptor.permission_requirement,
                     "permission": "denied" if retired else "not_evaluated",
                     "readiness": readiness, "dependencies": stores,
                     "live_operation_verified": False, "invocation_authorized": False})
    return {"schema": SCHEMA, "entrypoint": entrypoint, "items": rows,
            "external_service_evidence": [row for row in evidence["components"] if row["kind"] == "native_service"],
            "complete_project_matrix": False, "grants_authority": False}
