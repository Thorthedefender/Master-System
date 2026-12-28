"""PR37-066: provenance checks for structured native hypotheses, not factual proof."""
import hashlib
import json
import re
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_rule_applicability import check_condition, truth

SCHEMA="MSC-MATERIAL-CLAIM-VERIFICATION-1.0"
MAX_CLAIMS=512
MAX_LINKS=4096
MAX_BYTES=262144
HEX=re.compile(r"[0-9a-f]{64}")

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def matches(actual,op,expected):
    return truth(actual,op,expected) is True

def verify_claims(*,manifest,observations,runtime_facts,seed,logical,graph):
    """Resolve exact local references; no caller-supplied citation is trusted.

    A premise can be a retained reported observation, a native declaration,
    or an earlier provenance-linked hypothesis. None establishes external truth.
    """
    if any(type(value) is not dict for value in (manifest,observations,runtime_facts,seed,logical,graph)):
        raise ValueError("invalid_claim_projection")
    if (type(manifest.get("items")) is not list or len(manifest["items"])>MAX_LINKS
            or type(graph.get("disagreements")) is not list or len(graph["disagreements"])>MAX_CLAIMS
            or type(logical.get("facts")) is not dict or type(logical.get("contradiction_guard")) is not dict
            or type(logical["contradiction_guard"].get("all_rule_derivations_held")) is not bool):
        raise ValueError("invalid_claim_projection")
    if any(type(row) is not dict or type(row.get("lane")) is not str
           or type(row.get("reference")) is not str for row in manifest["items"]):
        raise ValueError("invalid_claim_projection")
    if any(type(row) is not dict or type(row.get("address")) is not list
           or not all(type(value) is str for value in row["address"]) for row in graph["disagreements"]):
        raise ValueError("invalid_claim_projection")
    trace=logical.get("trace")
    if type(trace) is not list or len(trace)>MAX_CLAIMS:
        raise ValueError("claim_trace_budget")
    if any(type(row) is not dict for row in trace):
        raise ValueError("invalid_claim_projection")
    rows={}
    for row in manifest["items"]:
        key=(row["lane"],row["reference"])
        rows.setdefault(key,[]).append(row)
    conflicts={g["address"][1] for g in graph["disagreements"]
               if len(g["address"])==2 and g["address"][0]=="cycle"}
    projection=logical.get("rule_set_projection") or {}
    evaluation=logical.get("evaluation_id")
    rule_rows=rows.get(("logic_evaluation",evaluation),[])
    rule_bound=(type(evaluation) is str and projection.get("complete") is True
                and type(projection.get("sha256")) is str and HEX.fullmatch(projection["sha256"]) is not None
                and len(rule_rows)==1 and rule_rows[0]["observed_projection_sha256"]==digest(projection))
    sources={}
    for key,value in seed.items():
        if key in conflicts or value is None:
            continue
        if key in runtime_facts and digest(value)==digest(runtime_facts[key]):
            sources[key]=(value,{"lane":"runtime_declaration","reference":key,"value_sha256":digest(value)})
        elif key in observations and digest(value)==digest(observations[key]):
            hits=rows.get(("observation",key),[])
            if len(hits)==1 and hits[0].get("origin")=="caller_report" and hits[0].get("observed_projection_sha256")==digest(value):
                sources[key]=(value,{"lane":"reported_observation","reference":key,"value_sha256":digest(value)})
    claims=[]
    admitted={}
    unsupported=set()
    pending={}
    previous_round=0
    links=0
    for row in trace:
        round_no=row.get("round")
        if type(round_no) is not int or not 1<=round_no<=16 or round_no<previous_round:
            raise ValueError("invalid_claim_round")
        if round_no!=previous_round:
            sources.update({key:value for key,value in pending.items() if key not in unsupported})
            pending={}
            previous_round=round_no
        checks=row.get("checks")
        reasons=set()
        refs=[]
        if not rule_bound or type(row.get("rule_id")) is not str or not row["rule_id"]:
            reasons.add("rule_projection_unbound")
        if type(checks) is not list or not 1<=len(checks)<=32:
            reasons.add("missing_or_invalid_premises")
            checks=[]
        if not any(type(x) is dict and x.get("kind","premise")=="premise" for x in checks):
            reasons.add("missing_positive_premise")
        for check in checks:
            if type(check) is not dict or type(check.get("fact")) is not str:
                reasons.add("invalid_premise")
                continue
            key=check["fact"]
            source=sources.get(key)
            if source is None:
                reasons.add("premise_missing_contested_or_unlinked")
                continue
            value,ref=source
            if ("actual" not in check or check.get("passed") is not True
                    or digest(value)!=digest(check["actual"])
                    or not check_condition({key:value},check)["passed"]):
                reasons.add("premise_value_or_condition_mismatch")
                continue
            refs.append(ref)
        proposed=row.get("proposed")
        derived=row.get("derived")
        held=row.get("held")
        if any(type(x) is not dict for x in (proposed,derived,held)):
            raise ValueError("invalid_claim_trace")
        for key,value in proposed.items():
            issue=set(reasons)
            applied=key in derived
            if key in held or key in conflicts or logical["contradiction_guard"]["all_rule_derivations_held"]:
                issue.add("derivation_held_or_contested")
            if not applied:
                issue.add("not_applied_as_derivation")
            if applied and (key not in logical["facts"] or digest(derived[key])!=digest(value)
                            or digest(logical["facts"][key])!=digest(value) or key in seed or value is None):
                issue.add("derived_value_not_admissible")
            claim_id=digest([manifest["run_id"],evaluation,row.get("rule_id"),round_no,key,value])
            linked=not issue
            claim={"claim_id":claim_id,"key":key,"value_sha256":digest(value),
                   "rule_id":row.get("rule_id"),"round":round_no,"status":"provenance_linked_hypothesis" if linked else "unverified_hypothesis",
                   "premise_refs":refs,"reasons":sorted(issue),"applied_in_raw_logic":applied,
                   "externally_verified":False}
            claims.append(claim)
            links+=len(refs)
            if len(claims)>MAX_CLAIMS or links>MAX_LINKS:
                raise ValueError("claim_verification_budget")
            if linked:
                admitted[key]=digest(value)
                pending[key]=(value,{"lane":"earlier_hypothesis","reference":claim_id,"value_sha256":digest(value)})
            elif applied:
                unsupported.add(key)
    # No trace-less added fact, even if the trace claimed to be complete.
    for key,value in logical["facts"].items():
        if key not in seed and admitted.get(key)!=digest(value):
            unsupported.add(key)
        if key in seed and digest(seed[key])!=digest(value):
            unsupported.add(key)
    for key in unsupported:
        admitted.pop(key,None)
    result={"schema":SCHEMA,"run_id":manifest["run_id"],"evaluation_id":evaluation,
            "logic_sha256":digest(logical),"manifest_sha256":digest(manifest),
            "rule_projection_bound":rule_bound,"claims":claims,
            "admitted_derivation_digests":admitted,"unsupported_applied_keys":sorted(unsupported),
            "unverified_hypothesis_count":sum(x["status"]=="unverified_hypothesis" for x in claims),
            "externally_verified_claim_count":0,"source_grants_verified":False,
            "free_text_verified":False,"grants_authority":False}
    if len(canonical(result))>MAX_BYTES:
        raise ValueError("claim_verification_byte_budget")
    return result

def candidate_facts(logical,receipt):
    """Return a downstream candidate projection; preserve raw audit trace."""
    if (type(receipt) is not dict or receipt.get("schema")!=SCHEMA
            or receipt.get("logic_sha256")!=digest(logical)
            or receipt.get("grants_authority") is not False
            or receipt.get("source_grants_verified") is not False
            or receipt.get("free_text_verified") is not False
            or type(receipt.get("externally_verified_claim_count")) is not int
            or receipt["externally_verified_claim_count"]!=0
            or type(receipt.get("unsupported_applied_keys")) is not list
            or len(receipt["unsupported_applied_keys"])>MAX_LINKS
            or any(type(key) is not str for key in receipt["unsupported_applied_keys"])):
        raise ValueError("claim_verification_receipt_mismatch")
    excluded=set(receipt["unsupported_applied_keys"])
    if len(excluded)!=len(receipt["unsupported_applied_keys"]):
        raise ValueError("claim_verification_receipt_mismatch")
    return json.loads(canonical({key:value for key,value in logical["facts"].items() if key not in excluded}))
