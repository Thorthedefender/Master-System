"""PR37-118: hard review filters before soft preference comparison."""
from fractions import Fraction
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_graph import validate
from services.fabric.msc_plan_alternatives import generate,RISK
from services.fabric.msc_plan_preferences import assess as preferences
from services.fabric.msc_plan_resources import parse as resource_contract,aggregate,pressure
from services.fabric.msc_constraint_verification import check,projection

SCHEMA="MSC-PLAN-OPTIMIZATION-1.0"
FIELD="plan_limits"
MAX_COST=10**15

def limits(observations,graph):
    if FIELD not in observations:
        return None
    raw=observations[FIELD]
    if (not graph["declared"] or type(raw) is not dict
        or set(raw)!={"schema","currency","maximum_cost_minor","maximum_risk"}
        or raw["schema"]!=SCHEMA or raw["currency"] not in ("USD","EUR")
        or type(raw["maximum_cost_minor"]) is not int
        or not 0<=raw["maximum_cost_minor"]<=MAX_COST
        or type(raw["maximum_risk"]) is not str or raw["maximum_risk"] not in RISK):
        raise ValueError("invalid_plan_limits")
    return raw

def compare(graph,alternatives,prefs,resources,caps,constraint_hold):
    """Rank projected review options only; no actual feasible plan certified."""
    mandatory=set(graph["required_closure"])
    steps={r["id"]:r for r in graph["steps"]}
    rejected=[{"alternative_id":r["alternative_id"],"reasons":r["reasons"],
               "preference_score":None} for r in alternatives["excluded"]]
    ranked=[]
    for alt in alternatives["alternatives"]:
        ids=set(alt["step_ids"])
        reasons=[]
        if constraint_hold or graph["review_hold"] or prefs["review_hold"]:
            reasons.append("upstream_review_hold")
        if not mandatory<=ids or not ids<=set(steps) or any(not set(steps[k]["depends_on"])<=ids for k in ids):
            reasons.append("mandatory_or_dependency_omitted")
        if alt.get("constraint_checks_matched_in_projection") is not True:
            reasons.append("projection_constraints_unverified")
        pressure_receipt=None
        if resources is not None:
            envelope=aggregate(alt["step_ids"],*resources)
            pressure_receipt=pressure(alt["step_ids"],*resources)
            if envelope["review_hold"]:
                reasons.append("reported_resource_envelope_held")
        if caps is not None:
            estimate=alt.get("estimates") or {}
            if estimate.get("currency")!=caps["currency"]:
                reasons.append("cost_currency_unverified")
            else:
                try:
                    if Fraction(estimate["cost_exact"])*100>caps["maximum_cost_minor"]:
                        reasons.append("reported_cost_limit_exceeded")
                except (ValueError,TypeError,ZeroDivisionError,KeyError):
                    reasons.append("cost_unverified")
            risk=estimate.get("maximum_reported_risk")
            if type(risk) is not str or risk not in RISK:
                reasons.append("risk_unverified")
            elif RISK[risk]>RISK[caps["maximum_risk"]]:
                reasons.append("reported_risk_limit_exceeded")
        if reasons:
            rejected.append({"alternative_id":alt["alternative_id"],"reasons":sorted(set(reasons)),
                             "preference_score":None})
            continue
        matches=[p for p in prefs["effective"] if (p["step_id"] in ids)==p["prefer"]]
        ranked.append({"alternative_id":alt["alternative_id"],"step_ids":alt["step_ids"],
                       "preference_score":sum(p["weight"] for p in matches),
                       "matched_preference_steps":[p["step_id"] for p in matches],
                       "resource_pressure":pressure_receipt,
                       "actual_feasibility_verified":False,"dispatch_allowed":False})
    # Only break exact soft-preference ties with reported resource pressure.
    # A lower ratio is not actual availability or scheduling authority.
    ranked.sort(key=lambda r:(-r["preference_score"],
        Fraction(r["resource_pressure"]["peak_utilization_exact"]) if r["resource_pressure"] and r["resource_pressure"]["peak_utilization_exact"] is not None else Fraction(10**18),
        r["alternative_id"]))
    return ranked,sorted(rejected,key=lambda r:r["alternative_id"])

def assess(goal,observations,constraints,scoped,facts):
    graph=validate(goal,observations,constraints,scoped)
    caps=limits(observations,graph)
    prefs=preferences(goal,observations,constraints,scoped)
    resources=resource_contract(observations,graph)
    declared=graph["declared"] and (caps is not None or prefs["declared"] or resources is not None)
    result={"schema":SCHEMA,"declared":declared,"graph_sha256":graph.get("graph_sha256"),
            "constraints_sha256":digest(constraints),"limits_sha256":digest(caps),
            "preference_sha256":prefs["preference_sha256"],"ranked_review_alternatives":[],"rejected":[],
            "review_hold":False,"hard_constraints_relaxed":False,"actual_feasibility_verified":False,
            "automatic_winner":None,"execution_allowed":False,"grants_authority":False}
    if declared:
        alts=generate(goal,observations,constraints,scoped,facts)
        ranked,rejected=compare(graph,alts,prefs,resources,caps,check(constraints,facts)["review_hold"])
        result["ranked_review_alternatives"]=ranked
        result["rejected"]=rejected
        result["review_hold"]=not ranked
    return {**result,"optimization_sha256":digest(result)}

def verify_cycle_optimization(cycle):
    ev=cycle["evidence"]
    expected=assess(cycle["goal"],cycle["observations"],cycle["constraints"],
        cycle["context_manifest"]["scope_admission_checked"],
        projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"]))
    if canonical(expected)!=canonical(ev["plan_optimization"]):
        raise ValueError("plan_optimization_receipt_mismatch")
    return expected
