"""PR37-045: bounded native source/ownership coverage audit.

Quoted API references include selectors, prefixes, and call sites; this is
not a live route enumeration. New references are never silently approved
by their family mapping. Dynamic dispatch requires independent review.
"""
from collections import Counter
from pathlib import Path
import json
import re
from urllib.parse import parse_qs

from services.system.msc_master_ownership import ENTRYPOINTS, STORES, validate_inventory
from services.system.msc_master_capabilities import REGISTRY

COVERAGE_PATH="/api/master/operational-coverage"
SCHEMA="MSC-MASTER-OPERATIONAL-COVERAGE-1.0"
MAX_SOURCE_BYTES=2*1024*1024
MAX_REFS=3000
MAX_LIMIT=100
BASELINE_SCOPE="exact_quoted_api_literals_not_route_execution"
_BASELINE_ROUTE=re.compile(r"/api/[A-Za-z0-9_./-]{1,512}")
_BASELINE_HOLD="review_baseline_invalid_or_unavailable"
_SOURCE_RE=re.compile(r"""["'](/api/[A-Za-z0-9_./-]+)["']""")
# Candidate effect domains, not authorization or proof of call paths.
_DOMAINS={
    "health":("server",("master.db",)), "master":("server",("master.db",)),
    "fabric":("server_integrated",("cognitive-fabric.sqlite3",)),
    "logic":("server_integrated",("logic-fabric.sqlite3",)),
    "brain":("server_integrated",("cognitive-cycles.sqlite3","memory-fabric.sqlite3","world-model.sqlite3","logic-fabric.sqlite3","cognitive-fabric.sqlite3")),
    "memory":("server_integrated",("memory-fabric.sqlite3","cognitive-fabric.sqlite3")),
    "world":("server_integrated",("world-model.sqlite3","memory-fabric.sqlite3","cognitive-fabric.sqlite3")),
    "attention":("server_attention_integrated",("attention-fabric.sqlite3",)),
    "curiosity":("server_attention_integrated",("curiosity-fabric.sqlite3","attention-fabric.sqlite3")),
    "conflicts":("server_attention_integrated",("conflict-resolution.sqlite3",)),
    "decision":("server_attention_integrated",("decision-evidence.sqlite3",)),
    "homeostasis":("server_attention_integrated",("homeostasis-resource.sqlite3",)),
    "skills":("server_attention_integrated",("skill-selection.sqlite3",)),
    "identity":("server_runtime",("human-identity.sqlite3",)),
    "learning":("server_runtime",("learning-fabric.sqlite3",)),
    "medical":("server_runtime",("medical-node.sqlite3",)),
    "financial":("server_runtime",("financial-node.sqlite3",)),
    "calendar":("server_runtime",("calendar-node.sqlite3",)),
    "generation":("server_runtime",("generation-jobs.sqlite3",)),
    "projects":("server_runtime",("projects.sqlite3",)),
    "migrations":("server_runtime",("migration-plans.sqlite3",)),
    "relational":("server_runtime",("relational-calibration.sqlite3",)),
    "native-ingest":("server_runtime",("ingest-projections.sqlite3",)),
    "systems":("server_runtime",("system-registry.sqlite3",)),
    "repair":("server_runtime",("repair-pending-live-validation.sqlite3","repair-migration-freeze-defects.sqlite3")),
    "ingest":("msc-ingest-node",()), "sandbox":("msc-receipt-sandbox",()),
    "connector-admin":("msc-secure-connector",()),
    "remote":("server_runtime",()), "storage":("server_runtime",()),
    "runtime":("server_runtime",()), "update":("external_host_updater",()),
}
# Imported fixed path constants wired in the base handler. The native catalog
# is cross-checked independently, not considered evidence of invocation.
_CONSTANT_ROUTES={
    "CONTRACT_PATH":"/api/master/runtime-contract",
    "INVENTORY_PATH":"/api/master/component-inventory",
    "TOPOLOGY_PATH":"/api/master/topology",
    "CATALOG_PATH":"/api/master/capability-catalog",
    "COMPATIBILITY_PATH":"/api/master/compatibility",
    "READINESS_PATH":"/api/master/boot-readiness",
    "LIFECYCLE_PATH":"/api/master/lifecycle",
    "HEALTH_MATRIX_PATH":"/api/master/capability-health",
    "POLICY_PATH":"/api/master/degraded-policy",
    "PROVENANCE_PATH":"/api/master/configuration-provenance",
    "ROLLOUT_PATH":"/api/master/configuration-rollout",
    "FEATURE_PATH":"/api/master/feature-matrix",
    "COMPONENT_CONTRACT_PATH":"/api/master/component-contracts",
    "INSPECTION_PATH":"/api/master/inspection",
    "EXPORT_PATH":"/api/master/state-export",
    "INTEGRITY_PATH":"/api/master/record-integrity",
    "RECONSTRUCTION_PATH":"/api/master/reconstruction-preview",
    "LAB_REGISTRY_PATH":"/api/master/lab-interface-registry",
    "LAB_REQUEST_PATH":"/api/master/lab-request-preview",
    "LAB_RESULT_PATH":"/api/master/lab-result-review-preview",
    "COVERAGE_PATH":COVERAGE_PATH,
    "PR36_MAP_PATH":"/api/master/pr36-integration-map",
    "ARCHITECTURE_PATH":"/api/master/architecture-acceptance",
}


def constant_route_refs(text):
    # Require a source-level path comparison, not just an import or a
    # degraded allowlist mention. The names/values remain reviewed declarations.
    return {route for name,route in _CONSTANT_ROUTES.items()
            if re.search(r"\b(?:path|u\.path)\s*==\s*"+re.escape(name)+r"\b",text)}



def _bounded_text(path, max_bytes):
    with path.open("rb") as stream:
        raw=stream.read(max_bytes+1)
    if len(raw)>max_bytes:
        raise ValueError("coverage_input_too_large")
    return raw.decode("utf-8")


def source_refs(text):
    refs=set(_SOURCE_RE.findall(text))
    if len(refs)>MAX_REFS:
        raise ValueError("coverage_reference_limit")
    return refs


def _page(query):
    if type(query) is not str or len(query)>128:
        raise ValueError("invalid_coverage_query")
    args=parse_qs(query,keep_blank_values=True,strict_parsing=True,max_num_fields=2)
    if set(args)-{"limit","offset"} or any(len(v)!=1 for v in args.values()):
        raise ValueError("invalid_coverage_query")
    def number(key,default,low,high):
        raw=args.get(key,[str(default)])[0]
        if not raw.isascii() or not raw.isdecimal() or len(raw)>5 or not low<=int(raw)<=high:
            raise ValueError("invalid_coverage_page")
        return int(raw)
    return number("limit",50,1,MAX_LIMIT),number("offset",0,0,MAX_REFS*len(ENTRYPOINTS))


def audit_sources(entrypoint, sources, baseline):
    if entrypoint not in ENTRYPOINTS:
        raise ValueError("unknown_master_entrypoint")
    active=ENTRYPOINTS[:ENTRYPOINTS.index(entrypoint)+1]
    owners=validate_inventory()
    rows=[]
    gaps=[]
    observed=set()
    for profile in active:
        file=profile+".py"
        if file not in sources or file not in baseline:
            gaps.append({"source":file,"reason":"source_or_review_baseline_unavailable"})
            continue
        try:
            refs=source_refs(sources[file])
        except ValueError:
            gaps.append({'source':file,'reason':'source_reference_budget_exceeded'})
            continue
        reviewed=set(baseline[file])
        if profile=="server":
            refs|=constant_route_refs(sources[file])
            reviewed|=set(_CONSTANT_ROUTES.values())
        observed|=refs
        for route in sorted(refs):
            family=route.split("/")[2]
            mapping=_DOMAINS.get(family)
            known=route in reviewed and mapping is not None
            owner,stores=mapping if known else (None,())
            if stores and any(name.casefold() not in owners or owners[name.casefold()] not in active for name in stores):
                known=False
            reason=None if known else "unmapped_route_reference"
            if reason:
                gaps.append({"source":file,"route":route,"reason":reason})
            rows.append({"source":file,"route":route,
                         "awareness_owner":"master-system" if known else None,
                         "invocation_owner_candidate":owner if known else None,
                         "effect_store_candidates":list(stores) if known else [],
                         "recovery_owner_candidate":owner if known else None,
                         "mapping_status":"reviewed_reference_domain_only" if known else "unmapped",
                         "route_execution_verified":False,"recovery_verified":False})
        for route in sorted(reviewed-refs):
            gaps.append({"source":file,"route":route,"reason":"reviewed_reference_missing"})
    registry=[]
    for d in REGISTRY.by_id.values():
        if d.minimum_layer>ENTRYPOINTS.index(entrypoint):
            continue
        mapped=d.route in observed
        registry.append({"capability_id":d.capability_id,"route":d.route,"method":d.method,
                         "lifecycle":d.lifecycle,"source_reference_found":mapped,
                         "invocation_verified":False})
        if not mapped:
            gaps.append({"route":d.route,"reason":"catalog_route_reference_missing"})
    stores=[{"store":name,"invocation_owner":owner,"awareness_owner":"master-system",
             "recovery_owner_candidate":owner,"recovery_verified":False}
            for owner in active for name in STORES[owner]]
    return rows,gaps,registry,stores


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_coverage_baseline_key")
        result[key] = value
    return result


def _review_baseline(raw):
    manifest = json.loads(raw, object_pairs_hook=_unique_json_object)
    if (type(manifest) is not dict or
            set(manifest) != {"schema", "source_reference_scope", "source_refs"} or
            manifest["schema"] != "MSC-MASTER-COVERAGE-BASELINE-1.0" or
            manifest["source_reference_scope"] != BASELINE_SCOPE):
        raise ValueError("invalid_coverage_baseline")
    baseline = manifest["source_refs"]
    if type(baseline) is not dict or set(baseline) != {name+".py" for name in ENTRYPOINTS}:
        raise ValueError("invalid_coverage_baseline_sources")
    for refs in baseline.values():
        if (type(refs) is not list or len(refs) > MAX_REFS or
                any(type(ref) is not str or not _BASELINE_ROUTE.fullmatch(ref) for ref in refs) or
                len(set(refs)) != len(refs)):
            raise ValueError("invalid_coverage_baseline_reference")
    return baseline


def collect_coverage(entrypoint, root):
    if entrypoint not in ENTRYPOINTS:
        raise ValueError("unknown_master_entrypoint")
    root=Path(root)
    sources={}
    active=ENTRYPOINTS[:ENTRYPOINTS.index(entrypoint)+1]
    for profile in active:
        name=profile+".py"
        try:
            sources[name]=_bounded_text(root/name,MAX_SOURCE_BYTES)
        except (OSError,ValueError,UnicodeError):
            pass
    try:
        baseline=_review_baseline(_bounded_text(root/"docs/planning/pr37/operational-coverage-baseline.json",MAX_SOURCE_BYTES))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError):
        rows,gaps,registry,stores=audit_sources(entrypoint,sources,{})
        gaps.insert(0,{"reason":_BASELINE_HOLD})
        return rows,gaps,registry,stores
    return audit_sources(entrypoint,sources,baseline)


def coverage_report(entrypoint, root, query=""):
    limit,offset=_page(query)
    rows,gaps,registry,stores=collect_coverage(entrypoint,root)
    page=rows[offset:offset+limit]
    gap_reason_counts=dict(sorted(Counter(gap["reason"] for gap in gaps).items()))
    baseline_status="invalid_or_unavailable" if _BASELINE_HOLD in gap_reason_counts else "format_valid_not_execution_verified"
    return {"schema":SCHEMA,"entrypoint":entrypoint,
            "status":"gaps_detected" if gaps else "source_reference_mapping_only",
            "route_references":page,"reference_count":len(rows),"limit":limit,"offset":offset,
            "next_offset":offset+len(page) if offset+len(page)<len(rows) else None,
            "gap_count":len(gaps),"gap_reason_counts":gap_reason_counts,
            "review_baseline_status":baseline_status,"gaps":gaps[:MAX_LIMIT],"gaps_truncated":len(gaps)>MAX_LIMIT,
            "catalog_crosscheck":registry,"store_owners":stores,
            "dynamic_dispatch_unverified":True,"external_effect_owners_unverified":True,
            "complete_project_coverage":False,"live_invocation_verified":False,
            "recovery_verified":False,"grants_authority":False}
