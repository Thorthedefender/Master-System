"""PR37-148: explicit bounded synthetic planning performance profile.

Run as python -m services.fabric.msc_planning_profile. No stores, network,
dispatch, live request data or persisted timing in deterministic receipts.
"""
import argparse
import json
import statistics
import time
from services.fabric import msc_plan_graph as graph_policy
from services.fabric import msc_plan_alternatives as alternatives
from services.fabric import msc_plan_feasibility as feasibility
from services.fabric import msc_plan_branches as branches
from services.fabric import msc_constraint_verification as constraints
from services.fabric import msc_goal_normalization as goal_policy
from services.fabric.msc_planning_replay import evaluate,stage_digests
from services.fabric.msc_reasoning_deadline import deadline_scope,checkpoint

SCHEMA="MSC-PLANNING-PROFILE-1.0"
SIZES=(1,4,8,16,32)
SHAPES=("chain","fanout","dense")
MAX_REPEATS=10
MAX_CASES=len(SIZES)*len(SHAPES)
PROFILE_SECONDS=30

def workload(size,shape):
    if type(size) is not int or size not in SIZES or shape not in SHAPES:
        raise ValueError("invalid_planning_profile_workload")
    goal="Assess evidence"
    o={"goal_contract":{"schema":goal_policy.SCHEMA,"outcome":goal,"scope":"legacy-shared",
        "effect":"read_only","permission":"review_only","completion_checks":[{"fact":"ready","op":"eq","value":True}]},
        "ready":True}
    rows=[]
    edges=0
    for i in range(size):
        key=f"s{i:02d}"
        if i==0:
            deps=[]
        elif shape=="chain":
            deps=[f"s{i-1:02d}"]
        elif shape=="fanout":
            deps=["s00"]
        else:
            # Maintain connectivity while bounding total edges by native cap.
            reserved=size-i-1
            count=min(i,graph_policy.MAX_EDGES-edges-reserved)
            deps=[f"s{j:02d}" for j in range(i-count,i)]
        edges+=len(deps)
        rows.append({"id":key,"goal_ref":"root","required":i==0,"depends_on":deps,
            "capability_id":None,"capability_revision":None,"cost_ref":key+"_cost","risk_ref":key+"_risk"})
        o[key+"_cost"]={"value":"1","unit":"USD"}
        o[key+"_risk"]="low"
    o["plan_graph"]={"schema":graph_policy.SCHEMA,"entry_steps":["s00"],"steps":rows}
    facts={k:v for k,v in o.items() if k not in ("goal_contract","plan_graph")}
    return goal,o,[],True,facts,edges

def profile_case(size,shape,repeats=3):
    if type(repeats) is not int or not 1<=repeats<=MAX_REPEATS:
        raise ValueError("invalid_planning_profile_repeats")
    goal,o,c,scope,facts,edges=workload(size,shape)
    args=(goal,o,c,scope)
    baseline=evaluate(*args,facts)
    expected=stage_digests(baseline)
    stages={k:[] for k in (*expected,"selected_stage_total")}
    for _ in range(repeats):
        checkpoint()
        actual={}
        start_total=time.perf_counter_ns()
        def timed(key,fn):
            checkpoint()
            start=time.perf_counter_ns()
            actual[key]=fn()
            stages[key].append(time.perf_counter_ns()-start)
        timed("plan_graph",lambda:graph_policy.validate(*args))
        timed("constraint_verification",lambda:constraints.check(c,facts))
        timed("plan_branches",lambda:branches.assess_graph(actual["plan_graph"],o,facts,scope))
        timed("plan_alternatives",lambda:alternatives.generate(*args,facts))
        timed("plan_feasibility",lambda:feasibility.assess(*args,facts))
        stages["selected_stage_total"].append(time.perf_counter_ns()-start_total)
        if stage_digests(actual)!=expected:
            raise ValueError("planning_profile_output_changed")
    count=baseline["plan_alternatives"]["candidate_count"]
    if count>alternatives.MAX_VARIANTS or edges>graph_policy.MAX_EDGES:
        raise ValueError("planning_profile_native_budget_exceeded")
    return {"steps":size,"edges":edges,"shape":shape,"repeats":repeats,
        "candidate_count":count,"comparison_count":len(baseline["plan_alternatives"]["comparisons"]),
        "output_stable":True,"stages_ns":{k:{"min":min(v),"median":statistics.median(v),"max":max(v)} for k,v in stages.items()}}

def profile(repeats=3):
    if type(repeats) is not int or not 1<=repeats<=MAX_REPEATS:
        raise ValueError("invalid_planning_profile_repeats")
    with deadline_scope(total_seconds=PROFILE_SECONDS):
        cases=[profile_case(n,shape,repeats) for n in SIZES for shape in SHAPES]
    return {"schema":SCHEMA,"workload":"synthetic_fixed_graphs","case_count":len(cases),"cases":cases,
        "max_steps":graph_policy.MAX_STEPS,"max_edges":graph_policy.MAX_EDGES,"max_candidates":alternatives.MAX_VARIANTS,
        "cooperative_budget_seconds":PROFILE_SECONDS,"host_capacity_verified":False,
        "production_latency_verified":False,"execution_allowed":False,"grants_authority":False}

if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Bounded synthetic planning stage profile")
    parser.add_argument("--repeats",type=int,default=3,choices=range(1,MAX_REPEATS+1))
    args=parser.parse_args()
    print(json.dumps(profile(args.repeats),indent=2,sort_keys=True))
