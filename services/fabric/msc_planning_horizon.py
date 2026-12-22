"""PR37-134: bounded planning horizon and immutable continuation checkpoints."""
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_plan_graph import validate
from services.fabric.msc_goal_decomposition import normalize_tree
from services.fabric.msc_plan_resources import parse as resource_contract

SCHEMA="MSC-PLANNING-HORIZON-1.0"
FIELD="planning_horizon"
HARD_LIMITS={"max_goal_depth":8,"max_goal_nodes":32,"max_steps":32,
             "max_dependency_depth":32,"max_edges":128,"max_elapsed_ms":86400000}

def limits(observations,graph):
    if FIELD not in observations:
        return dict(HARD_LIMITS)
    raw=observations[FIELD]
    if (not graph["declared"] or type(raw) is not dict or set(raw)!={"schema",*HARD_LIMITS}
        or raw["schema"]!=SCHEMA
        or any(type(raw[k]) is not int or not 1<=raw[k]<=n for k,n in HARD_LIMITS.items())):
        raise ValueError("invalid_planning_horizon")
    return {k:raw[k] for k in HARD_LIMITS}

def measures(graph,nodes,resources):
    goal_depth=0
    for key in nodes:
        depth=0
        seen=set()
        while key!="root":
            if key in seen or key not in nodes or depth>=HARD_LIMITS["max_goal_depth"]:
                raise ValueError("planning_horizon_goal_lineage_invalid")
            seen.add(key)
            depth+=1
            key=nodes[key]["parent"]
        goal_depth=max(goal_depth,depth)
    steps={s["id"]:s for s in graph["steps"]}
    depths={}
    if len(steps)!=len(graph["steps"]) or len(steps)!=len(graph["order"]) or set(steps)!=set(graph["order"]):
        raise ValueError("planning_horizon_graph_binding_invalid")
    for key in graph["order"]:
        deps=steps[key]["depends_on"]
        if type(deps) is not list or len(deps)!=len(set(deps)) or not set(deps)<=set(depths):
            raise ValueError("planning_horizon_dependency_order_invalid")
        depths[key]=1+max((depths[d] for d in deps),default=0)
    demands=resources[1] if resources is not None else {}
    elapsed=None
    if steps and all(k in demands and demands[k]["elapsed_ms"]>0 for k in steps):
        elapsed=sum(demands[k]["elapsed_ms"] for k in steps)
    return {"max_goal_depth":goal_depth,"max_goal_nodes":len(nodes),"max_steps":len(steps),
            "max_dependency_depth":max(depths.values(),default=0),
            "max_edges":sum(len(s["depends_on"]) for s in steps.values()),"max_elapsed_ms":elapsed}

def assess(goal,observations,constraints,scoped):
    graph=validate(goal,observations,constraints,scoped)
    nodes=normalize_tree(goal,observations,constraints,scoped) or {}
    cap=limits(observations,graph)
    actual=measures(graph,nodes,resource_contract(observations,graph))
    exceeded=sorted(k for k,v in actual.items() if v is not None and v>cap[k])
    missing=["max_elapsed_ms"] if graph["declared"] and actual["max_elapsed_ms"] is None else []
    reasons=[]
    if exceeded: reasons.append("planning_horizon_exceeded")
    if missing: reasons.append("planning_horizon_duration_unknown")
    if (graph["declared"] or nodes) and scoped is not True: reasons.append("planning_horizon_scope_unadmitted")
    receipt={"schema":SCHEMA,"declared":graph["declared"] or bool(nodes),
        "graph_sha256":graph.get("graph_sha256"),"goal_tree_sha256":digest(nodes),
        "constraints_sha256":digest(constraints),"scope_admitted":scoped is True,
        "limits":cap,"measures":actual,"exceeded_dimensions":exceeded,"unknown_dimensions":missing,
        "review_hold":bool(reasons),"blockers":reasons,
        "checkpoint_required_before_expansion":True,"recursive_expansion_performed":False,
        "mandatory_steps_truncated":False,"actual_runtime_verified":False,
        "execution_allowed":False,"grants_authority":False}
    return {**receipt,"horizon_sha256":digest(receipt)}

def verify_cycle_horizon(cycle):
    expected=assess(cycle["goal"],cycle["observations"],cycle["constraints"],
        cycle["context_manifest"]["scope_admission_checked"])
    if canonical(expected)!=canonical(cycle["evidence"]["planning_horizon"]):
        raise ValueError("planning_horizon_receipt_mismatch")
    return expected

class ReviewBudget:
    """Cooperative monotonic budget for actual native preflight phases.

    A phase already in progress cannot be interrupted here. No execution
    budget or recursive worker authority is issued.
    """
    def __init__(self,cycle,started_ns,*,clock=None):
        from time import monotonic_ns
        if type(started_ns) is not int or started_ns<0:
            raise ValueError("planning_review_start_invalid")
        self.clock=monotonic_ns if clock is None else clock
        self.started=started_ns
        self.last=started_ns
        self.horizon=verify_cycle_horizon(cycle)
        self.stages=[]
    def check(self,stage):
        if type(stage) is not str or not stage or len(stage)>80 or len(self.stages)>=32:
            raise ValueError("planning_review_stage_budget")
        now=self.clock()
        if type(now) is not int or now<self.last:
            raise ValueError("planning_review_clock_regressed")
        self.last=now
        elapsed=(now-self.started+999999)//1000000
        self.stages.append({"stage":stage,"elapsed_ms":elapsed})
        if self.horizon["declared"] and elapsed>self.horizon["limits"]["max_elapsed_ms"]:
            raise PermissionError("planning_review_horizon_exhausted")
        return now-self.started
    def deadline_seconds(self):
        """Absolute monotonic deadline for cooperative native SQL progress handlers."""
        if not self.horizon["declared"]:
            return None
        return (self.started+self.horizon["limits"]["max_elapsed_ms"]*1000000)/1000000000
    def finish(self,cycle):
        if verify_cycle_horizon(cycle)!=self.horizon:
            raise ValueError("planning_review_horizon_changed")
        elapsed=self.check("final_budget_verification")
        result=live_budget(cycle,elapsed)
        elapsed=self.check("return")
        if verify_cycle_horizon(cycle)!=self.horizon or (result is not None and result["horizon_sha256"]!=self.horizon["horizon_sha256"]):
            raise ValueError("planning_review_horizon_changed")
        if result is None:
            return None
        material={k:v for k,v in result.items() if k!="live_budget_sha256"}
        material.update({"measured_review_elapsed_ms":(elapsed+999999)//1000000,
            "cooperative_stage_checks":list(self.stages),
            "in_progress_phase_preemptible":False})
        return {**material,"live_budget_sha256":digest(material)}

def live_budget(cycle,elapsed_ns):
    """Measure actual elapsed native review time separately from the
    declared plan execution horizon. Never reinterpret one as the other.
    """
    if type(elapsed_ns) is not int or elapsed_ns<0:
        raise ValueError("planning_review_elapsed_invalid")
    receipt=verify_cycle_horizon(cycle)
    if not receipt["declared"]:
        return None
    elapsed_ms=(elapsed_ns+999999)//1000000
    over=elapsed_ms>receipt["limits"]["max_elapsed_ms"]
    material={"schema":"MSC-LIVE-PLANNING-REVIEW-BUDGET-1.0","cycle_id":cycle["cycle_id"],
        "horizon_sha256":receipt["horizon_sha256"],"measured_review_elapsed_ms":elapsed_ms,
        "review_elapsed_limit_ms":receipt["limits"]["max_elapsed_ms"],"review_elapsed_limit_exceeded":over,
        "review_hold":over or receipt["review_hold"],"actual_review_runtime_measured":True,
        "actual_execution_runtime_verified":False,"automatic_continuation_allowed":False,
        "execution_allowed":False,"grants_authority":False}
    return {**material,"live_budget_sha256":digest(material)}

def expansion(previous,current):
    """Require a fresh reviewed revision rather than silently widening a checkpoint."""
    a,b=verify_cycle_horizon(previous),verify_cycle_horizon(current)
    from services.fabric.msc_plan_revision import verify_cycle_plan_revision
    old,new=verify_cycle_plan_revision(previous),verify_cycle_plan_revision(current)
    if (not a["declared"] or not b["declared"] or old["cycle_id"]==new["cycle_id"]
        or old["scope_admitted"] is not True or new["scope_admitted"] is not True
        or old["scope_sha256"]!=new["scope_sha256"] or old["objective_sha256"]!=new["objective_sha256"]):
        raise PermissionError("planning_continuation_binding_denied")
    wider=[k for k in HARD_LIMITS if b["limits"][k]>a["limits"][k]]
    growth=[k for k in HARD_LIMITS if b["measures"][k] is not None
            and (a["measures"][k] is None or b["measures"][k]>a["measures"][k])]
    changed=(a["graph_sha256"]!=b["graph_sha256"] or a["goal_tree_sha256"]!=b["goal_tree_sha256"]
             or a["constraints_sha256"]!=b["constraints_sha256"] or a["limits"]!=b["limits"]
             or a["measures"]!=b["measures"] or a["review_hold"]!=b["review_hold"]
             or a["horizon_sha256"]!=b["horizon_sha256"])
    receipt={"schema":SCHEMA,"previous_cycle_id":old["cycle_id"],"current_cycle_id":new["cycle_id"],
        "previous_revision_sha256":old["revision_sha256"],"current_revision_sha256":new["revision_sha256"],
        "previous_horizon_sha256":a["horizon_sha256"],"current_horizon_sha256":b["horizon_sha256"],
        "expanded_limits":sorted(wider),"expanded_measures":sorted(growth),"material_changed":changed,
        "fresh_review_required":changed,"current_budget_held":b["review_hold"],
        "automatic_continuation_allowed":False,"execution_allowed":False,"grants_authority":False}
    return {**receipt,"continuation_sha256":digest(receipt)}
