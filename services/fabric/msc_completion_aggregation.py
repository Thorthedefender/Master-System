"""PR37-140: mandatory completion rollup; projection is not execution proof."""
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-COMPLETION-AGGREGATION-1.0"

def aggregate(graph,decomposition,goal,branches,*,uncertainties=(),model_completed=(),isolated_model=False):
    if type(isolated_model) is not bool:
        raise ValueError("invalid_completion_model")
    steps={r["id"]:r for r in graph["steps"]}
    order=graph["order"]
    def unique_ids(values):
        values=list(values)
        if len(values)>32 or any(type(k) is not str or not k for k in values) or len(values)!=len(set(values)):
            raise ValueError("completion_disposition_invalid")
        return set(values)
    required=unique_ids(graph["required_closure"])
    completed=unique_ids(model_completed)
    uncertain=unique_ids(uncertainties)
    excluded=unique_ids(branches.get("excluded_steps",[]))
    held=unique_ids(branches.get("held_steps",[]))
    # An unresolved exclusion must never erase uncertainty.
    excluded-=uncertain|held
    if (len(steps)>32 or len(steps)!=len(graph["steps"]) or len(order)!=len(steps)
        or set(order)!=set(steps) or not (required|completed|uncertain|excluded|held)<=set(steps)
        or (graph["declared"] and not required)):
        raise ValueError("invalid_completion_graph")
    if completed and not isolated_model:
        raise PermissionError("native_completion_evidence_unavailable")
    if completed & (uncertain|excluded|held) or required & excluded:
        raise ValueError("completion_disposition_conflict")
    states={}
    for key in order:
        deps=unique_ids(steps[key]["depends_on"])
        if not deps<=set(states) or (key in required and not deps<=required):
            raise ValueError("completion_dependency_invalid")
        if key in completed and not deps<=completed:
            raise ValueError("completion_prerequisites_unverified")
        if key in uncertain or key in held:
            status="uncertain"
        elif key in excluded:
            status="conditionally_excluded"
        elif key in completed:
            status="model_completed"
        elif any(states[d] in ("uncertain","dependency_held","conditionally_excluded") for d in deps):
            status="dependency_held"
        else:
            status="unverified"
        states[key]=status
    nodes={r["id"]:r for r in decomposition["nodes"]} if decomposition["declared"] else {}
    if len(nodes)>32 or "root" in nodes or len(nodes)!=len(decomposition["nodes"]):
        raise ValueError("completion_goal_tree_invalid")
    children={k:[] for k in ["root",*nodes]}
    assigned={k:[] for k in children}
    for key,node in nodes.items():
        if type(node.get("required")) is not bool or type(node.get("own_conditions_matched")) is not bool:
            raise ValueError("completion_goal_disposition_invalid")
        if node["parent"] not in children:
            raise ValueError("completion_goal_parent_missing")
        children[node["parent"]].append(key)
    for key in order:
        ref=steps[key]["goal_ref"]
        if ref not in assigned:
            raise ValueError("completion_goal_step_unbound")
        assigned[ref].append(key)
    visiting=set()
    rollups={}
    def rollup(key,depth=0):
        if depth>8 or key in visiting:
            raise ValueError("completion_goal_tree_invalid")
        visiting.add(key)
        for child in sorted(children[key]):
            rollup(child,depth+1)
        visiting.remove(key)
        mandatory_children=sorted(c for c in children[key] if nodes[c]["required"])
        blocked_children=[c for c in mandatory_children if not rollups[c]["model_completion_matched"]]
        mandatory_steps=[s for s in assigned[key] if s in required]
        blocked_steps=[s for s in mandatory_steps if states[s]!="model_completed"]
        own=(decomposition["root"]["own_conditions_matched"] if decomposition["declared"]
             else goal.get("completion_receipt",{}).get("review_hold") is False and goal.get("review_hold") is False) if key=="root" else nodes[key]["own_conditions_matched"]
        projected=own is True
        model_matched=bool(isolated_model and projected and (mandatory_steps or mandatory_children) and not blocked_steps and not blocked_children)
        rollups[key]={"goal_id":key,"projected_conditions_matched":projected,
            "mandatory_children":mandatory_children,"unverified_mandatory_children":blocked_children,
            "mandatory_steps":mandatory_steps,"unverified_mandatory_steps":blocked_steps,
            "model_completion_matched":model_matched,"actual_completion_verified":False}
    rollup("root")
    if set(rollups)!=set(children):
        raise ValueError("completion_goal_tree_disconnected")
    exceptions=[{"step_id":k,"mandatory":k in required,"reason":states[k],"waives_requirement":False}
                for k in order if states[k]!="model_completed"]
    missing=sorted(required-completed)
    root=rollups["root"]
    declared=bool(graph["declared"] or decomposition["declared"] or goal.get("explicit"))
    model_done=bool(isolated_model and graph["declared"] and not missing and root["model_completion_matched"])
    result={"schema":SCHEMA,"declared":declared,"graph_sha256":graph.get("graph_sha256"),
        "goals":[rollups[k] for k in sorted(nodes)],"root":root,
        "mandatory_step_count":len(required),"unverified_mandatory_steps":missing,
        "verified_native_step_count":0,"model_completed_steps":sorted(completed),
        "exceptions":exceptions,"model_parent_complete":model_done,
        "model_partial_completion":bool(isolated_model and completed and not model_done),
        "isolated_model":isolated_model,"review_hold":declared,
        "parent_completion_verified":False,"native_completion_adapter_available":False,
        "execution_allowed":False,"grants_authority":False}
    return {**result,"completion_sha256":digest(result)}

def from_evidence(ev,uncertainties=()):
    return aggregate(ev["plan_graph"],ev["goal_decomposition"],ev["normalized_goal"],
        ev.get("plan_branches",{}),uncertainties=uncertainties)

def current_review(cycle,state,isolation=None,*,parallel=None,deadline=None):
    """Recompute a live rollup from durable checkpoint uncertainty and
    authenticated native probe holds. A probe is not a completed effect."""
    ev=cycle["evidence"]
    if not ev["plan_graph"]["declared"]:
        return None
    from services.fabric.msc_plan_revision import verify_cycle_plan_revision
    rev=verify_cycle_plan_revision(cycle)
    held=set()
    blockers={}
    order=ev["plan_graph"]["order"]
    def add(keys,reason):
        if type(keys) is not list or len(keys)>32 or len(keys)!=len(set(keys)) or not set(keys)<=set(order):
            raise ValueError("completion_live_hold_inventory_invalid")
        for key in keys:
            blockers.setdefault(key,set()).add(reason)
            held.add(key)
    def verify_live(report,pin):
        if (report.get(pin)!=digest({k:v for k,v in report.items() if k!=pin})
            or report.get("cycle_id")!=cycle["cycle_id"] or report.get("revision_sha256")!=rev["revision_sha256"]
            or report.get("execution_allowed") is not False or report.get("grants_authority") is not False):
            raise ValueError("completion_live_review_binding_invalid")
    if state is not None:
        if (state["cycle_id"]!=cycle["cycle_id"] or state["revision_sha256"]!=rev["revision_sha256"]
            or state["execution_allowed"] is not False or state["grants_authority"] is not False
            or state["verified_completed_steps"]!=[]):
            raise ValueError("completion_checkpoint_binding_invalid")
        if "checkpoints" in state:
            from services.fabric.msc_plan_checkpoints import baseline,uncertainty_receipt
            expected=baseline(cycle)
            holds={r["step_id"]:uncertainty_receipt(r) for r in expected}
            if state["checkpoints"]!=expected or any(holds.get(r["step_id"])!=r for r in state["uncertainties"]):
                raise ValueError("completion_checkpoint_inventory_changed")
        seeds=[r["step_id"] for r in state["uncertainties"]]
        add(seeds,"checkpoint_uncertainty")
        if "reconciliation_held_steps" in state:
            from services.fabric.msc_selective_replanning import downstream
            if state["reconciliation_held_steps"]!=sorted(downstream(ev["plan_graph"],seeds)):
                raise ValueError("completion_checkpoint_hold_mismatch")
    if isolation is not None:
        if (isolation.get("native_isolation_sha256")!=digest({k:v for k,v in isolation.items() if k!="native_isolation_sha256"})
            or isolation["cycle_id"]!=cycle["cycle_id"] or isolation["revision_sha256"]!=rev["revision_sha256"]
            or isolation["execution_allowed"] is not False or isolation["grants_authority"] is not False):
            raise ValueError("completion_isolation_binding_invalid")
        if "isolation" in isolation:
            classified=isolation["isolation"]
            if classified.get("isolation_sha256")!=digest({k:v for k,v in classified.items() if k!="isolation_sha256"}) or classified.get("graph_sha256")!=ev["plan_graph"].get("graph_sha256") or classified.get("native_completion_verified") is not False:
                raise ValueError("completion_isolation_classification_invalid")
            held_rows={r["step_id"] for r in classified["steps"] if r["state"] in ("failed","uncertain","dependency_held")}
            if not set(isolation["native_probe_held_steps"])<=held_rows:
                raise ValueError("completion_isolation_hold_mismatch")
            add(sorted(held_rows),"native_classification_hold")
        add(isolation["native_probe_held_steps"],"native_probe_hold")
    if parallel is not None:
        verify_live(parallel,"native_parallel_sha256")
        if (isolation is None or parallel.get("isolation_sha256")!=isolation["native_isolation_sha256"]
            or parallel.get("review_receipt_sha256")!=isolation.get("review_receipt_sha256")
            or parallel.get("impact_sha256")!=isolation.get("impact_sha256")
            or parallel.get("parallel_dispatch_allowed") is not False):
            raise ValueError("completion_parallel_binding_invalid")
        add(parallel["held_steps"],"parallel_review_hold")
    if deadline is not None:
        verify_live(deadline,"live_deadline_sha256")
        if (parallel is None or deadline.get("native_parallel_sha256")!=parallel["native_parallel_sha256"]
            or deadline.get("review_receipt_sha256")!=parallel.get("review_receipt_sha256")
            or deadline.get("completion_guaranteed") is not False):
            raise ValueError("completion_deadline_binding_invalid")
        rows=deadline["rows"]
        if type(rows) is not list or len(rows)>32 or len({r["step_id"] for r in rows})!=len(rows) or not {r["step_id"] for r in rows}<=set(order):
            raise ValueError("completion_deadline_inventory_invalid")
        risks=[r["step_id"] for r in rows if r["status"]!="fits_reported_projection_only"]
        if risks!=deadline["miss_risk_steps"]:
            raise ValueError("completion_deadline_risk_mismatch")
        excluded=set(ev.get("plan_branches",{}).get("excluded_steps",[]))-held
        add([k for k in risks if k not in excluded],"deadline_review_risk")
    result=from_evidence(ev,uncertainties=sorted(held))
    material={"schema":"MSC-CURRENT-COMPLETION-REVIEW-1.0","cycle_id":cycle["cycle_id"],"revision_sha256":rev["revision_sha256"],
        "checkpoint_sha256":digest(state) if state is not None else None,
        "native_isolation_sha256":isolation["native_isolation_sha256"] if isolation else None,
        "native_parallel_sha256":parallel["native_parallel_sha256"] if parallel else None,
        "live_deadline_sha256":deadline["live_deadline_sha256"] if deadline else None,
        "live_review_blockers":[{"step_id":k,"reasons":sorted(blockers[k])} for k in order if k in blockers],
        "rollup":result,"execution_allowed":False,"grants_authority":False}
    return {**material,"current_completion_sha256":digest(material)}

def verify_cycle_completion(cycle):
    ev=cycle["evidence"]
    expected=from_evidence(ev)
    if canonical(expected)!=canonical(ev["completion_aggregation"]):
        raise ValueError("completion_aggregation_receipt_mismatch")
    if expected["review_hold"] and ev["missing_information"]["prerequisites_unresolved"] is not True:
        raise ValueError("completion_aggregation_hold_missing")
    return expected
