"""PR37-083: validate untrusted model proposals separately from permissions.

Native Master has no model tool dispatcher. Even a known capability is never
authorized by a response. This validator is review-only, not an executor.
"""
import hashlib
import json
import re
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_claim_verification import verify_claims
from services.fabric.msc_contradiction_graph import build_graph
from services.fabric.msc_evidence_envelope import evidence_envelope
from services.system.msc_master_capabilities import REGISTRY

SCHEMA="MSC-MODEL-PROPOSAL-1.0"
MAX_BYTES=65536
MAX_ITEMS=64

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def require(ok):
    if not ok:
        raise ValueError("model_response_validation_failed")

def authorize_review(item):
    # This policy is server-owned; response-supplied approval is never read.
    require(type(item) is dict and set(item)=={"kind","text","capability_id","execution_allowed"}
            and item["kind"]=="review" and type(item["text"]) is str and 0<len(item["text"].strip())<=4000
            and len(item["text"])<=4000 and item["execution_allowed"] is False)
    ref=item["capability_id"]
    if ref is not None:
        require(type(ref) is str and ref in REGISTRY.by_id)
        cap=REGISTRY.by_id[ref]
        require(cap.lifecycle=="active" and cap.method=="GET")
    return {"capability_id":ref,"review_reference_only":True,"permission_verified":False,
            "dispatch_allowed":False,"grants_authority":False}

def validate(raw,*,run_id,request_digest):
    require(type(raw) is bytes and 0<len(raw)<=MAX_BYTES
            and type(run_id) is str and 1<=len(run_id)<=256 and bool(run_id.strip())
            and type(request_digest) is str and re.fullmatch(r"[0-9a-f]{64}",request_digest) is not None)
    def unique(pairs):
        out={}
        for k,v in pairs:
            require(k not in out)
            out[k]=v
        return out
    def invalid_constant(_):
        raise ValueError("model_response_nonfinite")
    try:
        value=json.loads(raw,object_pairs_hook=unique,parse_constant=invalid_constant)
    except (UnicodeError,RecursionError,TypeError,ValueError) as exc:
        raise ValueError("model_response_validation_failed") from exc
    require(type(value) is dict and set(value)=={"schema","run_id","request_sha256","proposals"}
            and value["schema"]==SCHEMA and value["run_id"]==run_id and value["request_sha256"]==request_digest
            and type(value["proposals"]) is list and 1<=len(value["proposals"])<=MAX_ITEMS)
    try:
        require(len(canonical(value))<=MAX_BYTES)
    except (ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
        raise ValueError("model_response_validation_failed") from None
    checked=[authorize_review(x) for x in value["proposals"]]
    return {"schema":SCHEMA,"response_sha256":digest(value),"request_sha256":request_digest,
            "proposal_count":len(checked),"authorization_checks":checked,"accepted_for_review_only":True,
            "model_tool_output_trusted":False,"external_model_called":False,"external_dispatch_allowed":False,
            "grants_authority":False}

def assess_cycle(cycle):
    ev=cycle["evidence"]
    logical=cycle["logic"]
    declarations={row["key"]:row["value"] for row in ev["declarations"]}
    expected_envelope=evidence_envelope(cycle["observations"],declarations,logical)
    require(all(k in ev and canonical(ev[k])==canonical(v) for k,v in expected_envelope.items()))
    graph=build_graph(expected_envelope,cycle["world_context"])
    require(canonical(graph)==canonical(cycle["contradiction_graph"]))
    receipt=verify_claims(manifest=cycle["context_manifest"],observations=cycle["observations"],
        runtime_facts=declarations,seed=logical["rule_replay_snapshot"]["seed"],logical=logical,graph=graph)
    require(canonical(receipt)==canonical(ev["claim_verification"]))
    request=digest({"run_id":cycle["runtime_context"]["run_id"],"goal":cycle["goal"],
        "constraints":cycle["constraints"],"manifest":cycle["context_manifest"]})
    plan=cycle["candidate_plan"]
    require(type(plan) is list and 1<=len(plan)<=MAX_ITEMS)
    value={"schema":SCHEMA,"run_id":cycle["runtime_context"]["run_id"],"request_sha256":request,
        "proposals":[{"kind":"review","text":step,"capability_id":None,"execution_allowed":False} for step in plan]}
    result=validate(canonical(value),run_id=value["run_id"],request_digest=request)
    return {**result,"native_claim_replay_verified":True,"contradiction_replay_verified":True}

def verify_cycle_model_response(cycle):
    require(canonical(assess_cycle(cycle))==canonical(cycle["evidence"]["model_response_validation"]))
