"""PR37-128: three-valued optional branch selection over admitted facts."""
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest, RESERVED
from services.fabric.msc_multi_goal_context import GOAL_METADATA
from services.fabric.msc_plan_graph import validate, valid_id
from services.fabric.msc_constraint_verification import parse as parse_predicate, projection
from services.fabric.msc_rule_applicability import truth, numeric

SCHEMA="MSC-PLAN-BRANCHES-1.0"
FIELD="plan_branches"

def parse(observations,graph):
    if FIELD not in observations:
        return []
    raw=observations[FIELD]
    if not graph["declared"] or type(raw) is not dict or set(raw)!={"schema","branches"} or raw["schema"]!=SCHEMA:
        raise ValueError("invalid_plan_branches")
    rows=raw["branches"]
    if type(rows) is not list or not 1<=len(rows)<=8:
        raise ValueError("invalid_plan_branch_count")
    optional={r["id"] for r in graph["steps"]}-set(graph["required_closure"])
    seen=set()
    claimed=set()
    result=[]
    for row in rows:
        if type(row) is not dict or set(row)!={"id","predicate","true_steps","false_steps"}:
            raise ValueError("invalid_plan_branch")
        key=row["id"]
        if not valid_id(key) or key in seen:
            raise ValueError("invalid_plan_branch")
        seen.add(key)
        spec=parse_predicate("hard:"+canonical(row["predicate"]).decode("ascii"))
        if (spec is None or spec["fact"] in RESERVED or spec["fact"] in GOAL_METADATA
            or spec["op"] not in ("eq","neq","gt","gte","lt","lte")
            or type(spec["value"]) not in (bool,int,float,str)):
            raise ValueError("invalid_plan_branch_predicate")
        for field in ("true_steps","false_steps"):
            ids=row[field]
            if (type(ids) is not list or not 1<=len(ids)<=32 or any(not valid_id(i) for i in ids)
                or len(ids)!=len(set(ids)) or not set(ids)<=optional or claimed.intersection(ids)):
                raise ValueError("invalid_plan_branch_steps")
            claimed.update(ids)
        result.append({"id":key,"predicate":spec,"true_steps":sorted(row["true_steps"]),"false_steps":sorted(row["false_steps"])})
    return sorted(result,key=lambda x:x["id"])

def evaluate(spec,facts):
    actual=facts.get(spec["fact"])
    expected=spec["value"]
    # Type mismatch is unknown rather than a false equality or true inequality.
    if actual is None or not (type(actual) is type(expected) or (numeric(actual) and numeric(expected))):
        return None
    return truth(actual,spec["op"],expected)

def assess_graph(graph,observations,facts,scoped):
    contracts=parse(observations,graph)
    chosen=set()
    excluded=set()
    held=set()
    rows=[]
    for branch in contracts:
        value=evaluate(branch["predicate"],facts) if scoped is True else None
        yes,no=set(branch["true_steps"]),set(branch["false_steps"])
        if value is None:
            held.update(yes|no)
            selected=[]
        else:
            selected=sorted(yes if value else no)
            chosen.update(selected)
            excluded.update(no if value else yes)
        rows.append({"branch_id":branch["id"],"predicate_sha256":digest(branch["predicate"]),
            "fact_projection_sha256":digest(facts[branch["predicate"]["fact"]]) if value is not None else None,
            "truth":"unknown" if value is None else "true" if value else "false",
            "selected_review_steps":selected,"predicate_truth_externally_verified":False})
    steps={r["id"]:r for r in graph["steps"]}
    for key in graph["order"]:
        deps=set(steps[key]["depends_on"])
        if deps & held:
            held.add(key)
        if deps & excluded:
            excluded.add(key)
    conflict=chosen & (held|excluded)
    held.update(conflict)
    result={"schema":SCHEMA,"declared":bool(contracts),"graph_sha256":graph.get("graph_sha256"),
        "branches":rows,"selected_review_steps":sorted(chosen-(held|excluded)),
        "excluded_steps":sorted(excluded),"held_steps":sorted(held),
        "conflicting_selected_steps":sorted(conflict),"review_hold":bool(held),
        "mandatory_steps_preserved":not bool(set(graph["required_closure"]) & (held|excluded)),
        "external_truth_verified":False,"execution_allowed":False,"grants_authority":False}
    return {**result,"branch_sha256":digest(result)}

def alternative_reasons(receipt,ids):
    ids=set(ids)
    reasons=[]
    if receipt["review_hold"]:
        reasons.append("conditional_predicate_or_dependency_held")
    if ids.intersection(receipt["excluded_steps"]):
        reasons.append("unselected_conditional_branch")
    if not set(receipt["selected_review_steps"])<=ids:
        reasons.append("selected_conditional_branch_omitted")
    if not receipt["mandatory_steps_preserved"]:
        reasons.append("conditional_mandatory_dependency_conflict")
    return reasons

def assess(goal,observations,constraints,scoped,facts):
    return assess_graph(validate(goal,observations,constraints,scoped),observations,facts,scoped)

def verify_cycle_branches(cycle):
    ev=cycle["evidence"]
    expected=assess(cycle["goal"],cycle["observations"],cycle["constraints"],
        cycle["context_manifest"]["scope_admission_checked"],
        projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"]))
    if canonical(expected)!=canonical(ev["plan_branches"]):
        raise ValueError("plan_branch_receipt_mismatch")
    return expected
