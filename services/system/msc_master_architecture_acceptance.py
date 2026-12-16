"""PR37-050: architecture evidence matrix and explicit release blockers.

Static source and declaration evidence only. No user-supplied acceptance,
no runtime writes, no test or host verification claimed by this report.
"""
from services.system.msc_master_capabilities import REGISTRY
from services.system.msc_master_ownership import ENTRYPOINTS
from services.system.msc_master_coverage import collect_coverage
from services.system.msc_component_contracts import CONTRACTS

ARCHITECTURE_PATH="/api/master/architecture-acceptance"
SCHEMA="MSC-MASTER-ARCHITECTURE-ACCEPTANCE-1.0"
RELEASE_BLOCKERS=(
    ("A01","executable_validation_pending","run PR37-001–050 regression and full compatibility suite"),
    ("A02","native_call_paths_unverified","trace dynamic dispatch, actual effects and recovery ownership"),
    ("A03","historical_volume_rollback_unverified","test full canonical runtime with authorized isolated historical volumes and rollback"),
    ("A04","cross_store_and_namespace_limits","verify native multi-store consistency and enforce scoped data access"),
    ("A05","pr36_automatic_bridges_unverified","validate opt-in coordinator and native producer/consumer boundaries"),
    ("A06","host_readiness_unverified","collect owner-authorized live dependency and migration evidence"),
    ("A07","owner_acceptance_pending","obtain explicit release decision after evidence review"),
)


def evidence_matrix(entrypoint, coverage):
    if entrypoint not in ENTRYPOINTS:
        raise ValueError("unknown_master_entrypoint")
    refs,gaps,catalog,stores=coverage
    by_route={}
    for row in refs:
        by_route.setdefault(row["route"],[]).append(row)
    known_stores={row["store"]:row["invocation_owner"] for row in stores}
    layer=ENTRYPOINTS.index(entrypoint)
    items=[]
    for d in sorted(REGISTRY.by_id.values(),key=lambda x:x.capability_id):
        if d.lifecycle!="active" or d.minimum_layer>layer:
            continue
        candidates=by_route.get(d.route,[])
        mapped=[r for r in candidates if r["mapping_status"]=="reviewed_reference_domain_only"]
        owner_set={r["invocation_owner_candidate"] for r in mapped if r["invocation_owner_candidate"]}
        blockers=[]
        if not mapped:
            blockers.append("source_owner_mapping_missing")
        if len(owner_set)!=1:
            blockers.append("invocation_owner_unresolved")
        if any(r["mapping_status"]!="reviewed_reference_domain_only" for r in candidates):
            blockers.append("unmapped_source_reference")
        if any(name not in known_stores for name in d.prerequisites):
            blockers.append("prerequisite_owner_missing")
        contract=CONTRACTS.get(d.capability_id)
        if contract is None:
            blockers.append("full_wire_contract_not_cataloged")
        elif contract.revision!=d.revision:
            blockers.append("wire_contract_revision_drift")
        blockers.extend(("native_invocation_unverified","recovery_unverified","executable_validation_pending"))
        items.append({"capability_id":d.capability_id,"method":d.method,"route":d.route,
                      "revision":d.revision,"awareness_owner":"master-system",
                      "candidate_invocation_owner":next(iter(owner_set)) if len(owner_set)==1 else None,
                      "candidate_recovery_owner":next(iter(owner_set)) if len(owner_set)==1 else None,
                      "declared_store_owners":[{"store":n,"owner":known_stores.get(n)} for n in d.prerequisites],
                      "source_reference_found":bool(mapped),"wire_contract_declared":contract is not None,
                      "wire_contract_tested":False,"native_invocation_verified":False,
                      "recovery_verified":False,"permission_requirement":d.permission_requirement,
                      "status":"release_blocked","gaps":blockers})
    return items


def acceptance_report(entrypoint,root):
    coverage=collect_coverage(entrypoint,root)
    items=evidence_matrix(entrypoint,coverage)
    return {"schema":SCHEMA,"entrypoint":entrypoint,"status":"release_blocked",
            "items":items,"active_catalog_count":len(items),
            "with_candidate_owner":sum(r["candidate_invocation_owner"] is not None for r in items),
            "source_gap_count":len(coverage[1]),"source_gap_sample":coverage[1][:50],
            "source_gap_sample_truncated":len(coverage[1])>50,
            "declared_stores":coverage[3],
            "release_blockers":[{"id":i,"reason":r,"remediation":m} for i,r,m in RELEASE_BLOCKERS],
            "lab_runtime_available":False,"architecture_accepted":False,
            "complete_project_catalog":False,"executable_validation_verified":False,
            "host_acceptance_verified":False,"owner_approval_verified":False,"grants_authority":False}
