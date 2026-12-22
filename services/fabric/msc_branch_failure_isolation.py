"""PR37-130: dependency-aware review isolation; never certifies execution."""
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-BRANCH-FAILURE-ISOLATION-1.0"
STATES=frozenset({"failed","uncertain","verified_completed","not_started","excluded"})

def classify(graph,outcomes,*,isolated_model=False):
    """Pure graph projection. Verified completion is accepted only in synthetic models."""
    if type(isolated_model) is not bool or type(graph) is not dict:
        raise ValueError("invalid_branch_failure_projection")
    order=graph["order"]
    rows=graph["steps"]
    steps={r["id"]:r for r in rows}
    closure=graph["required_closure"]
    if type(closure) is not list or len(closure)!=len(set(closure)):
        raise ValueError("invalid_branch_failure_mandatory_closure")
    required=set(closure)
    if (type(order) is not list or not 1<=len(order)<=32 or len(order)!=len(set(order))
        or len(rows)!=len(steps) or set(order)!=set(steps) or not required or not required<=set(steps)
        or type(outcomes) is not dict or not set(outcomes)<=set(steps)
        or any(type(v) is not str or v not in STATES for v in outcomes.values())):
        raise ValueError("invalid_branch_failure_projection")
    if not isolated_model and "verified_completed" in outcomes.values():
        raise PermissionError("native_step_completion_unverified")
    effective={}
    reasons={}
    for key in order:
        deps=steps[key]["depends_on"]
        if type(deps) is not list or len(set(deps))!=len(deps) or any(d not in effective for d in deps):
            raise ValueError("branch_failure_dependency_order_invalid")
        if key in required and not set(deps)<=required:
            raise ValueError("branch_failure_mandatory_closure_invalid")
        reported=outcomes.get(key,"not_started")
        blocked=[d for d in deps if effective[d] in ("failed","uncertain","excluded","dependency_held")]
        incomplete=[d for d in deps if effective[d]!="verified_completed"]
        if reported=="verified_completed" and incomplete:
            raise ValueError("branch_completion_prerequisite_unverified")
        if key in required and reported=="excluded":
            raise ValueError("mandatory_branch_exclusion_denied")
        if reported in ("failed","uncertain","excluded"):
            status=reported
        elif blocked:
            status="dependency_held"
        elif incomplete:
            status="prerequisites_pending"
        else:
            status="review_ready" if reported=="not_started" else reported
        effective[key]=status
        reasons[key]=blocked or incomplete
    adverse={"failed","uncertain","dependency_held"}
    held=[k for k in order if effective[k] in adverse]
    mandatory_held=[k for k in held if k in required]
    optional_held=[k for k in held if k not in required]
    complete=[k for k in order if effective[k]=="verified_completed"]
    required_complete=required<=set(complete)
    all_selected_complete=all(v in ("verified_completed","excluded") for v in effective.values())
    if mandatory_held:
        disposition="mandatory_held"
    elif required_complete and all_selected_complete:
        disposition="model_complete"
    elif required_complete and optional_held:
        disposition="model_partial_completion"
    elif optional_held:
        disposition="optional_failure_isolated"
    else:
        disposition="pending_review"
    result={"schema":SCHEMA,"graph_sha256":graph.get("graph_sha256"),
        "steps":[{"step_id":k,"mandatory":k in required,"state":effective[k],
            "unresolved_dependencies":reasons[k],"dispatch_allowed":False} for k in order],
        "mandatory_held_steps":mandatory_held,"optional_held_steps":optional_held,
        "independent_review_ready_steps":[k for k in order if effective[k]=="review_ready"],
        "model_completed_steps":complete if isolated_model else [],
        "disposition":disposition,"isolated_model":isolated_model is True,
        "native_completion_verified":False,"native_partial_completion_verified":False,
        "automatic_retry_allowed":False,"execution_allowed":False,"grants_authority":False}
    return {**result,"isolation_sha256":digest(result)}

def from_recovery(cycle,uncertainties,*,native_review_holds=()):
    graph=cycle["evidence"]["plan_graph"]
    if type(uncertainties) not in (list,tuple) or len(uncertainties)>32 or any(type(r) is not dict or type(r.get("step_id")) is not str for r in uncertainties):
        raise ValueError("branch_uncertainty_inventory_invalid")
    outcomes={r["step_id"]:"uncertain" for r in uncertainties}
    if len(outcomes)!=len(uncertainties):
        raise ValueError("duplicate_branch_uncertainty")
    if len(native_review_holds)>32 or len(set(native_review_holds))!=len(native_review_holds):
        raise ValueError("duplicate_native_review_hold")
    for key in native_review_holds:
        outcomes.setdefault(key,"uncertain")
    # Only the stored conditional receipt may describe excluded branches.
    # It is a projection, not external predicate verification.
    branch=cycle["evidence"].get("plan_branches",{})
    excluded=branch.get("excluded_steps",[])
    held=branch.get("held_steps",[])
    if (type(excluded) is not list or type(held) is not list or len(excluded)!=len(set(excluded))
        or len(held)!=len(set(held))):
        raise ValueError("invalid_branch_failure_conditional_projection")
    # The native conditional classifier can legitimately mark a step both
    # excluded and held. Uncertainty must take precedence, never disappear.
    for key in held:
        outcomes.setdefault(key,"uncertain")
    for key in excluded:
        outcomes.setdefault(key,"excluded")
    return classify(graph,outcomes)


def live_review(cycle,review,feasibility,impact,uncertainties):
    """Isolate actual native probe holds, not completed or failed effects."""
    from services.fabric.msc_plan_revision import verify_cycle_plan_revision
    rev=verify_cycle_plan_revision(cycle)
    graph=cycle["evidence"]["plan_graph"]
    if not graph["declared"]:
        return None
    held=set()
    causes={}
    if (review.get("cycle_id")!=cycle["cycle_id"] or review.get("revision_sha256")!=rev["revision_sha256"]
        or review.get("operator_review_attested") is not True or review.get("execution_approval") is not False or review.get("grants_authority") is not False):
        raise PermissionError("native_branch_operator_binding")
    for report,pin,field,flag in ((feasibility,"live_feasibility_sha256","step_checks","native_read_preflight_passed"),(impact,"live_impact_sha256","steps","native_footprint_available")):
        if (report.get(pin)!=digest({k:v for k,v in report.items() if k!=pin})
            or report.get("cycle_id")!=cycle["cycle_id"] or report.get("revision_sha256")!=rev["revision_sha256"]
            or report.get("review_receipt_sha256")!=review["receipt_sha256"] or report.get("execution_allowed") is not False
            or report.get("grants_authority") is not False):
            raise ValueError("native_branch_review_binding")
        rows=report[field]
        if type(rows) is not list or [r["step_id"] for r in rows]!=graph["order"]:
            raise ValueError("native_branch_review_inventory")
        for r in rows:
            if (type(r.get(flag)) is not bool or type(r.get("blockers")) is not list
                or len(r["blockers"])>64 or any(type(b) is not str or not 1<=len(b)<=160 for b in r["blockers"])
                or len(set(r["blockers"]))!=len(r["blockers"]) or any(r.get(k,False) is not False for k in ("dispatch_allowed","execution_allowed","grants_authority","execution_grant_verified","actual_effect_verified"))):
                raise ValueError("native_branch_probe_row_invalid")
            if r[flag] is not True or r["blockers"]:
                held.add(r["step_id"])
                causes.setdefault(r["step_id"],set()).update([*r["blockers"],flag+"_held"] if r[flag] is not True else r["blockers"])
    if type(uncertainties) is not list or len(uncertainties)>32:
        raise ValueError("native_branch_checkpoint_uncertainty_inventory")
    if uncertainties:
        from services.fabric.msc_plan_checkpoints import baseline,uncertainty_receipt
        allowed={r["step_id"]:uncertainty_receipt(r) for r in baseline(cycle)}
        if type(uncertainties) is not list or any(type(r) is not dict or r.get("step_id") not in allowed or r!=allowed[r["step_id"]] for r in uncertainties):
            raise ValueError("native_branch_checkpoint_uncertainty_binding")
        for row in uncertainties:
            causes.setdefault(row["step_id"],set()).add("checkpoint_reconciliation_required")
    # A deliberately excluded branch does not become uncertain solely because
    # it was not probed. Retained checkpoint uncertainty still wins.
    held-=set(cycle["evidence"].get("plan_branches",{}).get("excluded_steps",[]))
    result=from_recovery(cycle,uncertainties,native_review_holds=sorted(held))
    material={"schema":"MSC-NATIVE-BRANCH-REVIEW-1.0","cycle_id":cycle["cycle_id"],"revision_sha256":rev["revision_sha256"],
        "review_receipt_sha256":review["receipt_sha256"],
        "feasibility_sha256":feasibility["live_feasibility_sha256"],"impact_sha256":impact["live_impact_sha256"],
        "native_probe_held_steps":sorted(held),"direct_hold_reasons":[{"step_id":k,"blockers":sorted(causes[k])} for k in graph["order"] if k in causes and (k in held or "checkpoint_reconciliation_required" in causes[k])],"isolation":result,"execution_allowed":False,"grants_authority":False}
    return {**material,"native_isolation_sha256":digest(material)}
