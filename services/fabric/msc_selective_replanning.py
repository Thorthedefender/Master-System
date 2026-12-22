"""PR37-135: selective revision diff and conservative checkpoint inheritance.

Native candidates have no authenticated execution-effect receipts. Never
promote a review checkpoint to completed, or silently discard uncertainty.
"""
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_plan_checkpoints import load,recovery

SCHEMA="MSC-SELECTIVE-REPLAN-1.0"

def dependency_material(cycle):
    source=cycle["evidence"]["source_dependencies"]
    dependencies=source["dependencies"]
    if type(dependencies) is not list or len(dependencies)>30:
        raise ValueError("selective_replan_dependency_inventory")
    keys=[(d["lane"],d["reference"]) for d in dependencies]
    if len(keys)!=len(set(keys)):
        raise ValueError("selective_replan_duplicate_dependency")
    if "world_context" in cycle:
        entities=cycle["world_context"]["relevant_entities"]
        expected={(d["reference"],d["projection_sha256"]) for d in dependencies if d["lane"]=="world"}
        if len(entities)>10 or len(entities)!=len(expected) or {(r["entity_id"],digest(r)) for r in entities}!=expected:
            raise ValueError("selective_replan_world_dependency_mismatch")
    if all(k in cycle for k in ("goal","memory_recall","world_context","associative_reasoning","logic")):
        from services.fabric.msc_source_dependencies import index,cycle_args
        if source!=index(**cycle_args(cycle)):
            raise ValueError("selective_replan_source_dependency_mismatch")
    material={k:source[k] for k in ("dependencies","world_revision","rule_revision")}
    # Domain evidence is a separate native dependency lane. Ignore no
    # revision/grant change just because the memory/world index is unchanged.
    domain=cycle["evidence"].get("domain_adapter",{})
    if domain.get("typed") is True:
        material["domain_adapter"]=domain
    return digest(material)

def downstream(graph,seeds):
    affected=set(seeds)
    steps={s["id"]:s for s in graph["steps"]}
    order=graph["order"]
    if len(steps)!=len(graph["steps"]) or len(order)!=len(steps) or set(order)!=set(steps) or len(order)>32:
        raise ValueError("replan_graph_inventory_invalid")
    preceding=set()
    for step_id in order:
        step=steps[step_id]
        deps=step["depends_on"]
        if type(deps) is not list or len(deps)!=len(set(deps)) or not set(deps)<=preceding:
            raise ValueError("replan_graph_dependency_order_invalid")
        preceding.add(step_id)
        if affected.intersection(step["depends_on"]):
            affected.add(step_id)
    return affected

def compare(old_graph,new_graph,*,global_change,protected=()):
    if type(global_change) is not bool:
        raise ValueError("replan_global_change_invalid")
    old={s["id"]:s for s in old_graph["steps"]}
    new={s["id"]:s for s in new_graph["steps"]}
    removed=set(old)-set(new)
    added=set(new)-set(old)
    changed={k for k in old.keys()&new.keys() if old[k]!=new[k]}
    # A change in mandatory membership changes the review obligations even
    # when a retained step's declaration is byte-for-byte unchanged.
    for graph,steps in ((old_graph,old),(new_graph,new)):
        required=graph.get("required_closure",[])
        if type(required) is not list or len(required)!=len(set(required)) or not set(required)<=set(steps):
            raise ValueError("replan_required_closure_invalid")
        if any(not set(steps[k]["depends_on"])<=set(required) for k in required):
            raise ValueError("replan_required_closure_incomplete")
    membership=set(old_graph.get("required_closure",[]))^set(new_graph.get("required_closure",[]))
    changed.update(membership & old.keys() & new.keys())
    seeds=removed|added|changed
    if global_change:
        seeds.update(old)
        seeds.update(new)
    # A dependency may have moved between revisions. Propagate across both
    # graphs to a fixed point rather than losing a cross-revision descendant.
    affected=set(seeds)
    for _ in range(len(old)+len(new)+1):
        expanded=downstream(old_graph,affected)|downstream(new_graph,affected)
        if expanded==affected:
            break
        affected=expanded
    else:
        raise ValueError("replan_dependency_closure_unstable")
    if len(protected)>32 or len(protected)!=len(set(protected)):
        raise ValueError("replan_checkpoint_inventory_invalid")
    protected=set(protected)
    if not protected<=set(old):
        raise ValueError("replan_unknown_checkpoint")
    # A protected step may have taken effect. Neither changing its identity nor
    # rerunning an unchanged step is safe without a native reconciliation.
    return {"added_steps":sorted(added),"removed_steps":sorted(removed),
        "changed_steps":sorted(changed),"affected_steps":sorted(affected),
        "unaffected_retained_steps":sorted((old.keys()&new.keys())-affected),
        "protected_steps":sorted(protected),"protected_affected_steps":sorted(protected&affected),
        "review_hold":bool(protected),"native_completed_effects_verified":False,
        "automatic_retry_allowed":False,"execution_allowed":False}

def assess(previous,current,checkpoint_state=None):
    a,b=verify_cycle_plan_revision(previous),verify_cycle_plan_revision(current)
    if (not a["declared"] or not b["declared"] or a["cycle_id"]==b["cycle_id"]
        or a["scope_admitted"] is not True or b["scope_admitted"] is not True
        or a["scope_sha256"]!=b["scope_sha256"] or a["objective_sha256"]!=b["objective_sha256"]):
        raise PermissionError("selective_replan_binding_denied")
    old_source,new_source=dependency_material(previous),dependency_material(current)
    # Except graph syntax, any changed input may affect any step. No exact
    # per-step native source attribution is presently available.
    def inputs(c):
        return digest({"observations":{k:v for k,v in c["observations"].items() if k!="plan_graph"},
                       "constraints":c["constraints"]})
    global_change=old_source!=new_source or inputs(previous)!=inputs(current)
    protected=[]
    if checkpoint_state is not None:
        if (checkpoint_state.get("cycle_id")!=a["cycle_id"] or checkpoint_state.get("revision_sha256")!=a["revision_sha256"]
            or checkpoint_state.get("execution_allowed") is not False or checkpoint_state.get("grants_authority") is not False
            or checkpoint_state.get("automatic_retry_allowed") is not False):
            raise ValueError("selective_replan_checkpoint_binding_invalid")
        if checkpoint_state.get("verified_completed_steps")!=[]:
            raise PermissionError("native_completed_effect_adapter_unavailable")
        if type(checkpoint_state.get("uncertainties")) is not list or len(checkpoint_state["uncertainties"])>32:
            raise ValueError("selective_replan_checkpoint_inventory_invalid")
        if "checkpoints" in checkpoint_state:
            from services.fabric.msc_plan_checkpoints import baseline,uncertainty_receipt
            bases=baseline(previous);hold={r["step_id"]:uncertainty_receipt(r) for r in bases}
            if checkpoint_state["checkpoints"]!=bases or any(hold.get(r["step_id"])!=r for r in checkpoint_state["uncertainties"]):
                raise ValueError("selective_replan_checkpoint_inventory_invalid")
        protected=[r["step_id"] for r in checkpoint_state["uncertainties"]]
        if len(protected)!=len(set(protected)):
            raise ValueError("selective_replan_duplicate_uncertainty")
        expected_held=downstream(previous["evidence"]["plan_graph"],protected)
        if checkpoint_state["reconciliation_held_steps"]!=sorted(expected_held):
            raise ValueError("selective_replan_checkpoint_hold_missing")
    comparison=compare(previous["evidence"]["plan_graph"],current["evidence"]["plan_graph"],
                       global_change=global_change,protected=protected)
    result={"schema":SCHEMA,"previous_cycle_id":a["cycle_id"],"current_cycle_id":b["cycle_id"],
        "previous_revision_sha256":a["revision_sha256"],"current_revision_sha256":b["revision_sha256"],
        "previous_source_sha256":old_source,"current_source_sha256":new_source,
        "global_input_or_source_change":global_change,"checkpoint_present":checkpoint_state is not None,
        "prior_checkpoint_sha256":digest(checkpoint_state) if checkpoint_state is not None else None,
        **comparison,"historical_checkpoints_rewritten":False,"fresh_review_required":True,"grants_authority":False}
    return {**result,"replan_sha256":digest(result)}

def checked(con,previous,current):
    if not con.in_transaction:
        raise RuntimeError("selective_replan_transaction_required")
    state=recovery(con,previous) if load(con,previous) is not None else None
    receipt=assess(previous,current,state)
    if receipt["review_hold"]:
        raise PermissionError("selective_replan_reconciliation_required")
    return receipt
