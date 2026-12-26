"""PR37-104: bounded dependency-closed review alternatives, not executable plans."""
from fractions import Fraction
from itertools import combinations
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_constraint_verification import check,projection
from services.fabric.msc_plan_graph import validate
from services.fabric.msc_plan_branches import assess_graph, alternative_reasons
from services.fabric.msc_numerical_verification import quantity,rational_text,Unverified
from services.system.msc_master_capabilities import REGISTRY

SCHEMA="MSC-PLAN-ALTERNATIVES-1.0"
MAX_VARIANTS=8
MAX_OPTIONAL_ENUM=10
MAX_ENUMERATED=1024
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
    if not costs:
        raise Unverified("no_step_cost_estimates")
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
    forbidden=set(branches["excluded_steps"]) | set(branches["held_steps"])
    # Enumerate exact dependency-closed optional combinations where bounded.
    # Deterministic order favors minimal review scope, then stable step IDs.
    base_choice=closure([*mandatory,*selected],steps,order)
    # Dependency closures are computed once in topological order. Unioning
    # closed bitsets produces the identical closed selection without walking
    # the DAG for every bounded subset (or every candidate on a large fanout).
    # The graph is already validated and capped by msc_plan_graph.
    bit={key:1<<index for index,key in enumerate(order)}
    closed={}
    for key in order:
        mask=bit[key]
        for dependency in steps[key]["depends_on"]:
            mask|=closed[dependency]
        closed[key]=mask
    def mask_for(ids):
        result=0
        for key in ids:
            result|=closed[key]
        return result
    def ids_for(mask):
        return tuple(key for key in order if mask&bit[key])
    base_mask=mask_for(base_choice)
    forbidden_mask=0
    for key in forbidden:
        forbidden_mask|=bit[key]
    seen={base_mask}
    options=[base_choice]
    explored=1
    def add(subset):
        mask=base_mask|mask_for(subset)
        if mask in seen:
            return
        seen.add(mask)
        if not (mask&forbidden_mask):
            options.append(ids_for(mask))
    if len(optional)<=MAX_OPTIONAL_ENUM:
        for count in range(1,len(optional)+1):
            for subset in combinations(optional,count):
                explored+=1
                if explored>MAX_ENUMERATED:
                    raise ValueError("plan_alternative_enumeration_budget")
                add(subset)
    else:
        # Bounded linear singleton search beyond the exact-combination cap.
        # All singleton closures are ranked, rather than stopping at the
        # first retained slots and biasing against later smaller closures.
        for key in optional:
            explored+=1
            add((key,))
    # Reserve last slot for maximal eligible closure, not mutually excluded
    # conditional branches. Keep a held original full plan for audit if distinct.
    full_mask=base_mask|mask_for(x for x in optional if x not in forbidden)
    full=ids_for(full_mask)
    if full_mask not in seen:
        seen.add(full_mask)
        options.append(full)
    options.sort(key=lambda ids:(len(ids),ids))
    if len(options)>MAX_VARIANTS:
        options=[*options[:MAX_VARIANTS-1],full] if full not in options[:MAX_VARIANTS-1] else options[:MAX_VARIANTS]
    # A conflicting conditional branch is retained as an excluded candidate.
    original=tuple(order)
    original_mask=(1<<len(order))-1
    if original_mask not in seen and original!=full:
        if len(options)>=MAX_VARIANTS:
            options=options[:MAX_VARIANTS-1]
        options.append(original)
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
    # Dominance is only a caller-estimate comparison, not an approval or winner.
    dominated=set()
    for pair in comparisons:
        if not pair["cost_comparable"]:
            continue
        a,b=pair["first"],pair["second"]
        if pair["cost_order"] in ("first_lower","equal") and pair["risk_order"] in ("first_lower","equal") and (pair["cost_order"]!="equal" or pair["risk_order"]!="equal"):
            dominated.add(b)
        if pair["cost_order"] in ("second_lower","equal") and pair["risk_order"] in ("second_lower","equal") and (pair["cost_order"]!="equal" or pair["risk_order"]!="equal"):
            dominated.add(a)
    return {**base,"declared":True,"graph_sha256":graph["graph_sha256"],
        "alternatives":accepted,"excluded":excluded,"comparisons":comparisons,
        "frontier_ids":[x["alternative_id"] for x in accepted if x["alternative_id"] not in dominated],
        "enumerated_selections":explored,"enumeration_complete":len(optional)<=MAX_OPTIONAL_ENUM and explored<=MAX_ENUMERATED,
        "variants_truncated":len(seen)>MAX_VARIANTS,"dominance_uses_unverified_estimates":True,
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
