"""PR37-102: bounded hierarchical goal contracts and deterministic review rollup."""
import re
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import normalize,completion_specs,assess as assess_goal,digest
from services.fabric.msc_constraint_verification import check,projection
from services.fabric.msc_reasoning_intent import inspect as inspect_intent

SCHEMA="MSC-GOAL-DECOMPOSITION-1.0"
FIELD="goal_decomposition"
ROOT="root"
MAX_NODES=32
MAX_DEPTH=8
ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")

def normalize_tree(goal,observations,constraints,scoped):
    if FIELD not in observations:
        return None
    parent_goal=normalize(goal,observations,constraints,scoped)
    if not parent_goal["explicit"]:
        raise ValueError("goal_decomposition_requires_explicit_root")
    raw=observations[FIELD]
    if type(raw) is not dict or set(raw)!={"schema","nodes"} or raw["schema"]!=SCHEMA:
        raise ValueError("invalid_goal_decomposition")
    rows=raw["nodes"]
    if type(rows) is not list or not 1<=len(rows)<=MAX_NODES:
        raise ValueError("invalid_goal_node_count")
    nodes={}
    for row in rows:
        if type(row) is not dict or set(row)!={"id","parent","required","outcome","completion_checks"}:
            raise ValueError("invalid_goal_node")
        gid,parent,required,outcome=(row[k] for k in ("id","parent","required","outcome"))
        if (type(gid) is not str or not ID.fullmatch(gid) or gid==ROOT or gid in nodes
                or type(parent) is not str or not ID.fullmatch(parent) or parent==gid
                or type(required) is not bool or type(outcome) is not str or not outcome.strip() or len(outcome)>1000):
            raise ValueError("invalid_goal_node")
        nodes[gid]={"id":gid,"parent":parent,"required":required,"outcome_sha256":digest(outcome),
            "completion_checks":completion_specs(row["completion_checks"]),
            "intent_held":inspect_intent(outcome,{},constraints)["review_hold"]}
    for node in nodes.values():
        cursor=node["id"]
        seen=set()
        while cursor!=ROOT:
            if cursor not in nodes:
                raise ValueError("orphan_goal_node")
            if cursor in seen:
                raise ValueError("cyclic_goal_hierarchy")
            seen.add(cursor)
            if len(seen)>MAX_DEPTH:
                raise ValueError("goal_hierarchy_depth_budget")
            cursor=nodes[cursor]["parent"]
    return nodes

def assess(goal,observations,constraints,scoped,facts):
    nodes=normalize_tree(goal,observations,constraints,scoped)
    base={"schema":SCHEMA,"request_sha256":digest({"goal":goal,"observations":observations,"constraints":constraints}),
        "constraints_sha256":digest(constraints),"actual_parent_completion_verified":False,
        "independent_subgoal_execution_performed":False,"grants_authority":False}
    if nodes is None:
        return {**base,"declared":False,"nodes":[],"root":None,"review_hold":False}
    parent_goal=assess_goal(goal,observations,constraints,scoped,facts)
    children={key:[] for key in [ROOT,*nodes]}
    for key,node in nodes.items():
        children[node["parent"]].append(key)
    for keys in children.values():
        keys.sort()
    receipts={}
    def rollup(key):
        for child in children[key]:
            rollup(child)
        required=[child for child in children[key] if nodes[child]["required"]]
        optional=[child for child in children[key] if not nodes[child]["required"]]
        blocked=[child for child in required if not receipts[child]["projected_completion_matched"]]
        if key==ROOT:
            local=parent_goal["completion_receipt"]
            held=parent_goal["review_hold"]
        else:
            local=check(nodes[key]["completion_checks"],facts)
            held=local["review_hold"] or nodes[key]["intent_held"]
        receipts[key]={"id":key,"own_conditions_matched":not local["review_hold"],
            "required_children":required,"optional_children":optional,"blocked_required_children":blocked,
            "projected_completion_matched":not held and not blocked,
            "actual_completion_verified":False,"completion_receipt":local}
    rollup(ROOT)
    return {**base,"declared":True,"nodes":[{**nodes[k],**receipts[k]} for k in sorted(nodes)],
        "root":receipts[ROOT],"review_hold":not receipts[ROOT]["projected_completion_matched"]}

def verify_cycle_decomposition(cycle):
    ev=cycle["evidence"]
    expected=assess(cycle["goal"],cycle["observations"],cycle["constraints"],
        cycle["context_manifest"]["scope_admission_checked"],
        projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"]))
    if canonical(expected)!=canonical(ev["goal_decomposition"]):
        raise ValueError("goal_decomposition_receipt_mismatch")
    if expected["review_hold"] and ev["missing_information"]["prerequisites_unresolved"] is not True:
        raise ValueError("goal_decomposition_hold_missing")
    return expected
