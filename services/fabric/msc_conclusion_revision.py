"""PR37-089: immutable revision receipts and explicit material differences."""
import hashlib
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_assumption_ledger import validate as validate_ledger, compare_revisions

SCHEMA="MSC-CONCLUSION-REVISION-1.0"
MAX_BYTES=262144

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def snapshot(cycle):
    ev=cycle["evidence"]
    ledger=validate_ledger(ev["assumption_ledger"])
    manifest=cycle["context_manifest"]
    ctx=cycle["runtime_context"]
    if type(manifest.get("scope_admission_checked")) is not bool or ledger.get("run_id")!=ctx.get("run_id"):
        raise ValueError("invalid_conclusion_revision_binding")
    # Stable lane/reference addresses, not run-specific evaluation identifiers.
    sources={}
    for row in manifest["items"]:
        if row["lane"]=="logic_evaluation":
            continue
        address=digest([row["lane"],row["reference"]])
        if address in sources:
            raise ValueError("ambiguous_revision_source")
        sources[address]=digest({k:row.get(k) for k in ("origin","revision","observed_projection_sha256","source_reference_sha256","freshness","authorization")})
    claim_slots={}
    for row in ev["claim_verification"]["claims"]:
        slot=digest([row["rule_id"],row["round"],row["key"]])
        if slot in claim_slots:
            raise ValueError("ambiguous_revision_claim")
        claim_slots[slot]={"value_sha256":row["value_sha256"],"status":row["status"],
            "applied":row["applied_in_raw_logic"],"dependency":ledger["claims"][slot]["assumption_ids"]}
    result={"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"run_id":ctx["run_id"],
        "scope_sha256":digest({"project":ctx["project"],"principal":ctx["principal"],"policy_revision":ctx["policy_revision"],
            "scope_admission_checked":manifest["scope_admission_checked"],"scope":manifest["scope"]}),
        "objective_sha256":digest(cycle["goal"]),"constraints_sha256":digest(cycle["constraints"]),
        "sources":sources,"rule_revision":cycle["logic"]["rule_set_projection"]["sha256"],
        "engine_revision":cycle["logic"]["rule_replay_snapshot"]["engine"],
        "claims":claim_slots,"assumption_revision":ledger["revision"],
        "outcome":{"disposition":ev["abstention"]["disposition"],"planning_score_ceiling":cycle["confidence"],
            "candidate_plan_sha256":digest(cycle["candidate_plan"]),"conflict_count":cycle["contradiction_graph"]["count"],
            "held_keys_sha256":digest(ev["step_consistency"]["invalidated_keys"])},
        "external_truth_verified":False,"grants_authority":False}
    result["revision_sha256"]=digest(result)
    if len(canonical(result))>MAX_BYTES:
        raise ValueError("conclusion_revision_budget")
    return result

def verify_cycle_revision(cycle):
    expected=snapshot(cycle)
    if canonical(expected)!=canonical(cycle["evidence"]["conclusion_revision"]):
        raise ValueError("conclusion_revision_stale")
    return expected

def changed(a,b):
    return sorted(k for k in a.keys()|b.keys() if canonical(a.get(k))!=canonical(b.get(k)))

def compare(previous,current):
    # No automatic discovery or retrieval of historical records.
    a,b=verify_cycle_revision(previous),verify_cycle_revision(current)
    if any(c["context_manifest"]["scope_admission_checked"] is not True for c in (previous,current)):
        raise ValueError("conclusion_comparison_not_admitted")
    if a["cycle_id"]==b["cycle_id"] or a["scope_sha256"]!=b["scope_sha256"] or a["objective_sha256"]!=b["objective_sha256"]:
        raise ValueError("incompatible_conclusion_revisions")
    ledger=compare_revisions(previous["evidence"]["assumption_ledger"],current["evidence"]["assumption_ledger"])
    sources=changed(a["sources"],b["sources"])
    claims=changed(a["claims"],b["claims"])
    outcome=changed(a["outcome"],b["outcome"])
    rule_changed=a["rule_revision"]!=b["rule_revision"] or a["engine_revision"]!=b["engine_revision"]
    constraint_changed=a["constraints_sha256"]!=b["constraints_sha256"]
    factors=[]
    if sources: factors.append("retained_evidence_revision_changed")
    if ledger["changed_assumption_ids"]: factors.append("assumption_revision_changed")
    if rule_changed: factors.append("rule_or_engine_revision_changed")
    if constraint_changed: factors.append("constraints_changed")
    if claims: factors.append("candidate_claims_changed")
    if outcome and not factors: factors.append("outcome_change_unexplained_by_compared_inputs")
    result={"schema":"MSC-CONCLUSION-COMPARISON-1.0","previous_cycle_id":a["cycle_id"],"current_cycle_id":b["cycle_id"],
        "previous_revision":a["revision_sha256"],"current_revision":b["revision_sha256"],
        "changed_source_addresses":sources,"changed_claim_slots":claims,"changed_outcome_fields":outcome,
        "changed_assumption_ids":ledger["changed_assumption_ids"],"invalidated_claim_ids":ledger["invalidated_claim_ids"],
        "rule_revision_changed":rule_changed,"constraints_changed":constraint_changed,
        "material_outcome_changed":bool(outcome or claims),"observed_change_factors":factors,
        "causal_attribution_verified":False,"historical_result_rewritten":False,"prior_plan_reuse_allowed":False,
        "grants_authority":False}
    result["comparison_sha256"]=digest(result)
    if len(canonical(result))>MAX_BYTES:
        raise ValueError("conclusion_comparison_budget")
    return result
