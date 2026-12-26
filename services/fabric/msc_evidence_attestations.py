"""PR37-113: current signed corroboration of exact retained native projections.

Configured trust groups are administrative assertions, not proof of factual
independence. No attestation clears immutable candidate holds or grants access.
"""
import hashlib
import hmac
import json
import os
from datetime import datetime
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_approval import ID,HEX,expiry,unique
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_evidence_sufficiency import verify_cycle_sufficiency

ENV="MSC_MASTER_EVIDENCE_AUTHORITY_KEYS"
SCHEMA="MSC-EVIDENCE-ATTESTATION-1.0"
LANES={"memory","world","association"}
FIELDS={"schema","authority","cycle_id","revision_sha256","scope_sha256","lane","reference_sha256","projection_sha256","expires_at"}

def policy(environ=None):
    raw=(os.environ if environ is None else environ).get(ENV,"[]")
    try:
        if type(raw) is not str or len(raw)>32768:
            raise ValueError()
        rows=json.loads(raw,object_pairs_hook=unique)
        if type(rows) is not list or len(rows)>32:
            raise ValueError()
        result={};keys=set()
        for r in rows:
            if (type(r) is not dict or set(r)!={"authority","trust_group","key_hex","lanes"}
                or any(type(r[k]) is not str or not ID.fullmatch(r[k]) for k in ("authority","trust_group"))
                or type(r["key_hex"]) is not str or not HEX.fullmatch(r["key_hex"])
                or r["authority"] in result or r["key_hex"] in keys
                or type(r["lanes"]) is not list or not r["lanes"] or len(r["lanes"])>3
                or any(type(l) is not str or l not in LANES for l in r["lanes"]) or len(set(r["lanes"]))!=len(r["lanes"])):
                raise ValueError()
            result[r["authority"]]=r;keys.add(r["key_hex"])
        return result
    except (ValueError,TypeError,KeyError,RecursionError):
        raise PermissionError("evidence_authority_policy_invalid") from None

def count_disjoint(edges):
    """Maximum matching of configured trust groups to distinct source IDs."""
    assigned={}
    def visit(group,seen):
        for source in sorted(edges[group]):
            if source in seen: continue
            seen.add(source)
            if source not in assigned or visit(assigned[source],seen):
                assigned[source]=group
                return True
        return False
    for group in sorted(edges):
        visit(group,set())
    return len(assigned)

def inspect(cycle,review,attestations,now,*,environ=None):
    if not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise PermissionError("evidence_attestation_clock_unverified")
    if type(attestations) is not list or len(attestations)>32:
        raise ValueError("evidence_attestation_budget")
    rev=verify_cycle_plan_revision(cycle)
    gate=verify_cycle_sufficiency(cycle)
    if (rev["scope_admitted"] is not True or review["cycle_id"]!=cycle["cycle_id"]
        or review["revision_sha256"]!=rev["revision_sha256"] or review["scope_sha256"]!=rev["scope_sha256"]
        or review["operator_review_attested"] is not True or review["execution_approval"] is not False
        or expiry(review["expires_at"])<=now):
        raise PermissionError("evidence_attestation_review_binding")
    authorities=policy(environ)
    rows=cycle["evidence"]["source_dependencies"]["dependencies"]
    if type(rows) is not list or len(rows)>30:
        raise ValueError("evidence_attestation_dependency_budget")
    deps={(r["lane"],digest(r["reference"]),r["projection_sha256"]) for r in rows}
    if len(deps)!=len(rows):
        raise ValueError("evidence_attestation_dependency_duplicate")
    # Join retained native manifest provenance to exact dependency projections.
    # Distinct memory IDs from the same declared source must not inflate the
    # count. These are correlation exclusions, never authentication of origin.
    parent={ref:ref for _,ref,_ in deps}
    def find(ref):
        while parent[ref]!=ref:
            ref=parent[ref]
        return ref
    def join(a,b):
        a,b=find(a),find(b)
        if a!=b: parent[max(a,b)]=min(a,b)
    origins={}
    manifest=cycle.get("context_manifest",{}).get("items",[])
    if type(manifest) is not list or len(manifest)>320:
        raise ValueError("evidence_attestation_manifest_budget")
    for item in manifest:
        lane={"memory":"memory","world_entity":"world","association":"association"}.get(item.get("lane"))
        if lane is None: continue
        ref=digest(item.get("reference"))
        if (lane,ref,item.get("observed_projection_sha256")) not in deps: continue
        origin,source=item.get("origin"),item.get("source_reference_sha256")
        if type(origin) is str and origin and type(source) is str and HEX.fullmatch(source):
            group=(origin,source)
            if group in origins: join(ref,origins[group])
            else: origins[group]=ref
    edges={};pins=set()
    for signed in attestations:
        if type(signed) is not dict or set(signed)!=FIELDS|{"signature"}:
            raise ValueError("evidence_attestation_shape")
        m={k:signed[k] for k in FIELDS}
        if (m["schema"]!=SCHEMA or type(m["authority"]) is not str or m["authority"] not in authorities
            or m["cycle_id"]!=cycle["cycle_id"] or m["revision_sha256"]!=rev["revision_sha256"]
            or m["scope_sha256"]!=rev["scope_sha256"] or type(m["lane"]) is not str
            or any(type(m[k]) is not str or not HEX.fullmatch(m[k]) for k in ("reference_sha256","projection_sha256"))
            or (m["lane"],m["reference_sha256"],m["projection_sha256"]) not in deps
            or not now<expiry(m["expires_at"])<=expiry(review["expires_at"])
            or type(signed["signature"]) is not str or not HEX.fullmatch(signed["signature"])):
            raise PermissionError("evidence_attestation_binding_denied")
        authority=authorities[m["authority"]]
        if m["lane"] not in authority["lanes"] or not hmac.compare_digest(signed["signature"],hmac.new(bytes.fromhex(authority["key_hex"]),canonical(m),hashlib.sha256).hexdigest()):
            raise PermissionError("evidence_attestation_signature_denied")
        pin=digest(signed)
        if pin in pins: raise ValueError("evidence_attestation_duplicate")
        pins.add(pin)
        # Memory and association can reference the same native record. Count
        # its reference once even across lanes and authority credentials.
        edges.setdefault(authority["trust_group"],set()).add(find(m["reference_sha256"]))
    count=count_disjoint(edges)
    material={"schema":"MSC-LIVE-EVIDENCE-CORROBORATION-1.0","cycle_id":cycle["cycle_id"],
        "revision_sha256":rev["revision_sha256"],"review_receipt_sha256":review["receipt_sha256"],
        "candidate_gate_sha256":gate["receipt_sha256"],"attestation_sha256s":sorted(pins),
        "configured_disjoint_corroboration_count":count,"minimum_configured_groups":gate["threshold"]["minimum_authenticated_sources"],
        "configured_threshold_met":count>=gate["threshold"]["minimum_authenticated_sources"],
        "source_truth_verified":False,"factual_independence_verified":False,"calibration_validated":False,
        "candidate_hold_unchanged":True,"execution_allowed":False,"grants_authority":False}
    return {**material,"corroboration_sha256":digest(material)}
