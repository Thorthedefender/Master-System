"""PR37-103: bounded explicit plan graph validation; never schedule or execute."""
import re
import heapq
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest,normalize
from services.fabric.msc_goal_decomposition import normalize_tree

SCHEMA="MSC-PLAN-GRAPH-1.0"
FIELD="plan_graph"
MAX_STEPS=32
MAX_EDGES=128
ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
CAP=re.compile(r"[a-z][a-z0-9.-]{0,79}")
FACT=re.compile(r"[A-Za-z0-9_.-]{1,120}")

def valid_id(value):
    return type(value) is str and ID.fullmatch(value) is not None

def validate(goal,observations,constraints,scoped):
    base={"schema":SCHEMA,"request_sha256":digest({"goal":goal,"observations":observations,"constraints":constraints}),
          "constraints_sha256":digest(constraints),"scope_admission_checked":scoped,
          "graph_valid":False,"execution_allowed":False,"grants_authority":False}
    if FIELD not in observations:
        return {**base,"declared":False,"steps":[],"order":[],"required_closure":[],"review_hold":False}
    root=normalize(goal,observations,constraints,scoped)
    if not root["explicit"]:
        raise ValueError("plan_graph_requires_goal_contract")
    hierarchy=normalize_tree(goal,observations,constraints,scoped) or {}
    raw=observations[FIELD]
    if type(raw) is not dict or set(raw)!={"schema","entry_steps","steps"} or raw["schema"]!=SCHEMA:
        raise ValueError("invalid_plan_graph")
    entries,rows=raw["entry_steps"],raw["steps"]
    if type(rows) is not list or not 1<=len(rows)<=MAX_STEPS:
        raise ValueError("plan_graph_step_budget")
    if (type(entries) is not list or not 1<=len(entries)<=MAX_STEPS
            or any(not valid_id(k) for k in entries) or len(entries)!=len(set(entries))):
        raise ValueError("invalid_plan_entry_steps")
    steps={}
    edge_count=0
    for row in rows:
        if type(row) is not dict or set(row)!={"id","goal_ref","required","depends_on","capability_id","capability_revision","cost_ref","risk_ref"}:
            raise ValueError("invalid_plan_step")
        key,ref,required,deps,cap,rev,cost,risk=(row[k] for k in ("id","goal_ref","required","depends_on","capability_id","capability_revision","cost_ref","risk_ref"))
        if (not valid_id(key) or key in steps or not valid_id(ref) or ref not in {"root",*hierarchy}
                or type(required) is not bool or type(deps) is not list or len(deps)>MAX_STEPS
                or any(not valid_id(x) for x in deps) or len(deps)!=len(set(deps)) or key in deps):
            raise ValueError("invalid_plan_step_reference")
        if cap is None:
            if rev is not None:
                raise ValueError("invalid_plan_capability_reference")
        elif type(cap) is not str or not CAP.fullmatch(cap) or type(rev) is not int or not 1<=rev<=1000:
            raise ValueError("invalid_plan_capability_reference")
        if any(x is not None and (type(x) is not str or not FACT.fullmatch(x)) for x in (cost,risk)):
            raise ValueError("invalid_plan_estimate_reference")
        steps[key]={**row,"depends_on":sorted(deps)}
        edge_count+=len(deps)
    if edge_count>MAX_EDGES:
        raise ValueError("plan_graph_edge_budget")
    if any(x not in steps for x in entries) or any(dep not in steps for row in steps.values() for dep in row["depends_on"]):
        raise ValueError("missing_plan_prerequisite")
    if any(steps[x]["depends_on"] for x in entries):
        raise ValueError("plan_entry_has_prerequisites")
    successors={x:[] for x in steps}
    indegree={x:len(row["depends_on"]) for x,row in steps.items()}
    for x,row in steps.items():
        for dep in row["depends_on"]:
            successors[dep].append(x)
    queue=[x for x,n in indegree.items() if n==0]
    heapq.heapify(queue)
    order=[]
    while queue:
        x=heapq.heappop(queue)
        order.append(x)
        for child in sorted(successors[x]):
            indegree[child]-=1
            if indegree[child]==0:
                heapq.heappush(queue,child)
    if len(order)!=len(steps):
        raise ValueError("cyclic_plan_graph")
    reachable=set()
    admitted=set(entries)
    for x in order:
        deps=steps[x]["depends_on"]
        if (not deps and x in admitted) or (deps and set(deps)<=reachable):
            reachable.add(x)
    if reachable!=set(steps):
        raise ValueError("unreachable_plan_step")
    required={x for x,row in steps.items() if row["required"]}
    if not required:
        raise ValueError("plan_required_step_missing")
    # Required prerequisites cannot be omitted even if marked optional.
    closure=set(required)
    for x in reversed(order):
        if x in closure:
            closure.update(steps[x]["depends_on"])
    required_goals={"root"}
    for key in hierarchy:
        node=hierarchy[key]
        while node["required"] and node["parent"]!="root":
            node=hierarchy[node["parent"]]
        if node["required"] and node["parent"]=="root":
            required_goals.add(key)
    if not required_goals<={steps[x]["goal_ref"] for x in closure}:
        raise ValueError("required_goal_plan_step_missing")
    normalized={"entry_steps":sorted(entries),"steps":[steps[x] for x in sorted(steps)]}
    return {**base,"declared":True,"graph_valid":True,"graph_sha256":digest(normalized),
            **normalized,"order":order,"required_closure":[x for x in order if x in closure],
            "review_hold":scoped is not True or root["review_hold"],
            "feasibility_verified":False,"actual_completion_verified":False}

def verify_cycle_plan_graph(cycle):
    expected=validate(cycle["goal"],cycle["observations"],cycle["constraints"],cycle["context_manifest"]["scope_admission_checked"])
    if canonical(expected)!=canonical(cycle["evidence"]["plan_graph"]):
        raise ValueError("plan_graph_receipt_mismatch")
    return expected
