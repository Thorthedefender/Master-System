"""PR37-146: pinned, side-effect-free replay of selected native planning stages."""
import hashlib
import inspect
import sys
from dataclasses import asdict
from services.fabric import msc_plan_graph as graph_policy
from services.fabric import msc_plan_alternatives as alternatives_policy
from services.fabric import msc_plan_feasibility as feasibility_policy
from services.fabric import msc_plan_branches as branch_policy
from services.fabric import msc_constraint_verification as constraint_policy
from services.fabric import msc_goal_normalization as goal_policy
from services.fabric import msc_goal_decomposition as decomposition_policy
from services.fabric import msc_numerical_verification as numerical_policy
from services.fabric import msc_rule_applicability as rule_policy
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_reasoning_deadline import checkpoint
from services.system.msc_master_capabilities import REGISTRY

SCHEMA="MSC-PLANNING-REPLAY-1.0"
POLICIES=(graph_policy,alternatives_policy,feasibility_policy,branch_policy,constraint_policy,
          goal_policy,decomposition_policy,numerical_policy,rule_policy)
STAGES=("plan_graph","constraint_verification","plan_branches","plan_alternatives","plan_feasibility")

def environment(cycle):
    ctx=cycle["runtime_context"]
    code={}
    for module in POLICIES:
        try:
            code[module.__name__]=hashlib.sha256(inspect.getsource(module).encode("utf-8")).hexdigest()
        except (OSError,TypeError):
            code[module.__name__]=None
    catalog=[asdict(REGISTRY.by_id[k]) for k in sorted(REGISTRY.by_id)]
    return {"python_version":list(sys.version_info[:3]),
        "runtime_policy_revision":ctx["policy_revision"],"runtime_component_revision":ctx["component_revision"],
        "capability_catalog_sha256":digest(catalog),"policy_sources":code,
        "source_dependencies_sha256":digest(cycle["evidence"]["source_dependencies"]),
        "planning_timestamp":cycle["evidence"]["decision_validity"]["observed_at"],
        "selected_policy_sources_available":all(v is not None for v in code.values()),
        "complete_environment_captured":False}

def evaluate(goal,observations,constraints,scoped,facts):
    args=(goal,observations,constraints,scoped)
    checkpoint()
    graph=graph_policy.validate(*args)
    result={"plan_graph":graph}
    for key,calculate in (
        ("constraint_verification",lambda:constraint_policy.check(constraints,facts)),
        ("plan_branches",lambda:branch_policy.assess_graph(graph,observations,facts,scoped)),
        ("plan_alternatives",lambda:alternatives_policy.generate(*args,facts)),
        ("plan_feasibility",lambda:feasibility_policy.assess(*args,facts))):
        checkpoint()
        result[key]=calculate()
    checkpoint()
    return result

def stage_digests(stages):
    return {k:digest(stages[k]) for k in STAGES}

def semantic_digests(stages):
    # Only ignore request representation hashes. All graph and policy fields
    # remain bound. Do not reorder constraints or general observation lists.
    return {k:digest({field:value for field,value in stages[k].items()
        if field not in ("request_sha256","receipt_sha256")}) for k in STAGES}

def permute_graph(observations):
    result=dict(observations)
    raw=result.get("plan_graph")
    if raw is not None:
        result["plan_graph"]={**raw,"entry_steps":list(reversed(raw["entry_steps"])),
            "steps":[{**s,"depends_on":list(reversed(s["depends_on"]))} for s in reversed(raw["steps"])]}
    return result

def capture(cycle):
    ev=cycle["evidence"]
    scoped=cycle["context_manifest"]["scope_admission_checked"]
    facts=constraint_policy.projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"])
    env=environment(cycle)
    goal,obs,constraints=cycle["goal"],cycle["observations"],cycle["constraints"]
    actual=stage_digests(ev)
    first=evaluate(goal,obs,constraints,scoped,facts)
    second=evaluate(goal,obs,constraints,scoped,facts)
    permuted=evaluate(goal,permute_graph(obs),constraints,scoped,facts)
    exact=stage_digests(first)
    if actual!=exact or stage_digests(second)!=exact:
        raise ValueError("planning_replay_nondeterminism")
    if semantic_digests(first)!=semantic_digests(permuted):
        raise ValueError("planning_replay_graph_order_nondeterminism")
    material={"schema":SCHEMA,"environment":env,
        "input_sha256":digest({"goal":goal,"observations":obs,"constraints":constraints,"scope":scoped,"facts":facts}),
        "stage_digests":exact,"semantic_stage_digests":semantic_digests(first),
        "repeated_evaluation_matched":True,"permuted_graph_order_matched":True,
        "historical_snapshot_only":True,"live_sources_revalidated":False,
        "full_runtime_replay_verified":False,"execution_allowed":False,"grants_authority":False}
    return {**material,"replay_sha256":digest(material)}

def verify_cycle_planning_replay(cycle):
    actual=cycle["evidence"]["planning_replay"]
    if canonical(actual["environment"])!=canonical(environment(cycle)):
        raise ValueError("planning_replay_environment_changed")
    expected=capture(cycle)
    if canonical(expected)!=canonical(actual):
        raise ValueError("planning_replay_receipt_mismatch")
    return expected
