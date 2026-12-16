"""PR37-104: bounded dependency-closed review alternatives, not executable plans."""
from fractions import Fraction
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_constraint_verification import check,projection
from services.fabric.msc_plan_graph import validate
from services.fabric.msc_plan_branches import assess_graph, alternative_reasons
from services.fabric.msc_numerical_verification import quantity,rational_text,Unverified
from services.system.msc_master_capabilities import REGISTRY

SCHEMA="MSC-PLAN-ALTERNATIVES-1.0"
MAX_VARIANTS=8
RISK={"low":0,"moderate":1,"high":2,"critical":3}
CURRENCIES={"USD","EUR"}

def capability_reason(step):
    ref=step["capability_id"]
    if ref is None:
        return None
    descriptor=REGISTRY.by_id.get(ref)
    if descriptor is None:
        return "unknown_capability"
    if descriptor.lifecycle!="active":
        return "retired_capability"
    if descriptor.revision!=step["capability_revision"]:
        return "capability_revision_mismatch"
    if descriptor.method!="GET":
        return "write_capability_requires_native_approval"
    # The catalog proves a descriptor exists, not live wiring, grant, or capacity.
    # Until PR37-105, no capability invocation is eligible even for GET.
    return "live_capability_grant_and_availability_unverified"

def closure(selected,steps,order):
    result=set(selected)
    for key in reversed(order):
        if key in result:
            result.update(steps[key]["depends_on"])
    return tuple(key for key in order if key in result)

def estimates(ids,steps,facts):
    costs=[]
    risks=[]
    used=set()
    for key in ids:
        step=steps[key]
        cref,rref=step["cost_ref"],step["risk_ref"]
        if cref is None or rref is None:
            raise Unverified("missing_step_estimate_reference")
        if cref in used:
            raise Unverified("repeated_cost_reference")
        used.add(cref)
        cost,dimension,_=quantity(facts,cref)
        risk=facts.get(rref)
        if dimension not in CURRENCIES or cost<0:
            raise Unverified("invalid_step_cost")
        if type(risk) is not str or risk not in RISK:
            raise Unverified("unknown_step_risk")
        costs.append((cost,dimension))
        risks.append(risk)
    if len({x[1] for x in costs})!=1:
        raise Unverified("incompatible_step_cost_currency")
    return {"cost_exact":rational_text(sum((x[0] for x in costs),Fraction(0))),
        "currency":costs[0][1],"maximum_reported_risk":max(risks,key=RISK.__getitem__),
        "source":"admitted_caller_reported_estimates","estimate_truth_verified":False}

def generate(goal,observations,constraints,scoped,facts):
    graph=validate(goal,observations,constraints,scoped)
    base={"schema":SCHEMA,"request_sha256":graph["request_sha256"],"constraint_sha256":digest(constraints),
        "generation_is_bounded":True,"all_possible_plans_enumerated":False,"execution_allowed":False,
        "actual_feasibility_verified":False,"automatic_winner":None,"grants_authority":False}
    if not graph["declared"]:
        return {**base,"declared":False,"alternatives":[],"excluded":[],"comparisons":[],"review_hold":False}
    steps={row["id"]:row for row in graph["steps"]}
    order=graph["order"]
    mandatory=tuple(graph["required_closure"])
    optional=[x for x in order if x not in mandatory]
    branches=assess_graph(graph,observations,facts,scoped)
    selected=branches["selected_review_steps"]
    options=[closure([*mandatory,*selected],steps,order)] if branches["declared"] else [mandatory]
    # Try each optional branch with its prerequisite closure, then all steps.
    # Reserve the last slot for the complete graph; deduplicate identical sets.
    seen=set(options)
    for key in optional:
        if len(options)>=MAX_VARIANTS-1:
            break
        branch=closure([*mandatory,*selected,key],steps,order)
        if branch not in seen:
            options.append(branch)
            seen.add(branch)
    full=tuple(order)
    if full not in options:
        options.append(full)
    # Estimates must be original caller reports retained unchanged in the
    # admitted projection, never newly invented rule or planner quantities.
    reported={k:v for k,v in observations.items() if k in facts and canonical(v)==canonical(facts[k])}
    constraint_receipt=check(constraints,facts)
    accepted=[]
    excluded=[]
    capability_reasons={key:capability_reason(steps[key]) for key in order}
    for ids in options:
        aid=digest([graph["graph_sha256"],list(ids)])
        reasons=alternative_reasons(branches,ids) if branches["declared"] else []
        if graph["review_hold"]:
            reasons.append("goal_or_scope_held")
        if constraint_receipt["review_hold"]:
            reasons.append("constraints_violated_or_unverified")
        for key in ids:
            reason=capability_reasons[key]
            if reason is not None:
                reasons.append(reason)
        estimate=None
        try:
            estimate=estimates(ids,steps,reported)
        except Unverified as exc:
            reasons.append(str(exc))
        if reasons:
            excluded.append({"alternative_id":aid,"step_ids":list(ids),"reasons":sorted(set(reasons))})
            continue
        accepted.append({"alternative_id":aid,"step_ids":list(ids),"estimates":estimate,
            "constraint_checks_matched_in_projection":True,"plan_constraint_compliance_verified":False,
            "review_only":True,"dispatch_allowed":False})
    comparisons=[]
    for index,a in enumerate(accepted):
        for b in accepted[index+1:]:
            x,y=a["estimates"],b["estimates"]
            comparable=x["currency"]==y["currency"]
            cost_order=None
            if comparable:
                u,v=Fraction(x["cost_exact"]),Fraction(y["cost_exact"])
                cost_order="equal" if u==v else "first_lower" if u<v else "second_lower"
            p,q=RISK[x["maximum_reported_risk"]],RISK[y["maximum_reported_risk"]]
            comparisons.append({"first":a["alternative_id"],"second":b["alternative_id"],
                "cost_comparable":comparable,"cost_order":cost_order,
                "risk_order":"equal" if p==q else "first_lower" if p<q else "second_lower",
                "winner":None})
    return {**base,"declared":True,"graph_sha256":graph["graph_sha256"],
        "alternatives":accepted,"excluded":excluded,"comparisons":comparisons,
        "review_hold":not accepted,"constraint_receipt_sha256":digest(constraint_receipt),
        "capability_registry_revision":1,"candidate_count":len(options)}

def verify_cycle_plan_alternatives(cycle):
    ev=cycle["evidence"]
    expected=generate(cycle["goal"],cycle["observations"],cycle["constraints"],
        cycle["context_manifest"]["scope_admission_checked"],
        projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"]))
    if canonical(expected)!=canonical(ev["plan_alternatives"]):
        raise ValueError("plan_alternatives_receipt_mismatch")
    return expected
