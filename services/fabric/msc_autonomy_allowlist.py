"""PR37-152: closed, exact native capability/action preflight.

This is an admission boundary for the prospective autonomous lane, not a
dispatcher. No arbitrary URL, callback, command, arguments or target list is
accepted. Human-initiated routes keep their existing independent boundaries.
"""
from types import MappingProxyType
from dataclasses import asdict
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_autonomy_modes import status,MODES
from services.system.msc_master_capabilities import REGISTRY
from services.fabric.msc_plan_approval import ID,HEX

SCHEMA="MSC-MASTER-AUTONOMY-ALLOWLIST-1.0"
# Exact adapter action IDs are pinned to native catalog contracts, not caller URLs.
# Metadata reads only; world/brain state may expose broad legacy shared data.
ACTIONS=MappingProxyType({
    "inspect_component_contracts":("master.component-contracts",1,"GET","/api/master/component-contracts","metadata_read"),
    "inspect_runtime_contract":("master.runtime-contract",1,"GET","/api/master/runtime-contract","metadata_read"),
    "inspect_feature_matrix":("master.feature-matrix",1,"GET","/api/master/feature-matrix","metadata_read"),
    "propose_candidate_review":("brain.cycle",1,"POST","/api/brain/cycle","candidate_review_only"),
})
OBSERVE=frozenset(k for k,v in ACTIONS.items() if v[4]=="metadata_read")
PROPOSE=OBSERVE|{"propose_candidate_review"}
ALLOW=MappingProxyType({"OFF":frozenset(),"OBSERVE":OBSERVE,"PROPOSE":PROPOSE,"SCOPED_EXECUTE":PROPOSE})
FIELDS=frozenset({"action","capability_id","capability_revision","mode_revision","mode_sha256",
    "cycle_id","revision_sha256","scope_sha256","step_id","project"})

def precheck(request):
    if type(request) is not dict or set(request)!=FIELDS:
        raise ValueError("autonomy_action_request_invalid")
    if (type(request["action"]) is not str or request["action"] not in ACTIONS
        or type(request["capability_revision"]) is not int
        or type(request["mode_revision"]) is not int or request["mode_revision"]<1):
        raise PermissionError("autonomy_action_unknown_or_invalid")
    if any(type(request[k]) is not str or not ID.fullmatch(request[k]) for k in ("cycle_id","step_id","capability_id")) or any(type(request[k]) is not str or not request[k] or len(request[k])>64 for k in ("mode_sha256","revision_sha256","scope_sha256")):
        raise PermissionError("autonomy_action_pin_invalid")
    action=ACTIONS[request["action"]]
    if (request["capability_id"],request["capability_revision"])!=action[:2]:
        raise PermissionError("autonomy_action_capability_mismatch")
    if request["project"]!="legacy-shared":
        raise PermissionError("autonomy_action_scope_denied")
    return action

def assess(con,cycle,review,request,*,environ=None,now=None,entrypoint="server_integrated"):
    cap,revision,method,route,effect=precheck(request)
    from services.fabric import msc_autonomy_pause as admission
    admission.require_open(con)
    control=admission.load(con)
    mode=status(con,environ=environ,now=now)
    if (mode["effective_mode"] not in MODES or request["action"] not in ALLOW[mode["effective_mode"]]
        or mode["revision"]!=request["mode_revision"] or mode.get("mode_sha256")!=request["mode_sha256"]):
        raise PermissionError("autonomy_action_mode_denied")
    native=REGISTRY.resolve(cap,entrypoint,revision=revision)
    expected_permission="existing_inspection_boundary" if effect=="metadata_read" else "native_candidate_only_no_external_execution"
    if ((native.capability_id,native.revision,native.method,native.route)!=(cap,revision,method,route) or native.lifecycle!="active"
        or native.minimum_layer!=(0 if effect=="metadata_read" else 1) or native.permission_requirement!=expected_permission
        or (effect=="metadata_read" and native.prerequisites!=())):
        raise PermissionError("autonomy_action_adapter_changed")
    pin=verify_cycle_plan_revision(cycle)
    expected={"project":cycle["runtime_context"]["project"],"cycle_id":cycle["cycle_id"],
        "revision_sha256":pin["revision_sha256"],"scope_sha256":pin["scope_sha256"]}
    if (not pin["declared"] or pin["scope_admitted"] is not True
        or any(request[k]!=v for k,v in expected.items())
        or any(review.get(k)!=v for k,v in expected.items())
        or review.get("operator_review_attested") is not True
        or review.get("execution_approval") is not False or review.get("execution_allowed") is not False
        or review.get("grants_authority") is not False
        or type(review.get("receipt_sha256")) is not str or not review["receipt_sha256"]):
        raise PermissionError("autonomy_action_scope_denied")
    graph=cycle["evidence"]["plan_graph"]
    steps=[s for s in graph["steps"] if s["id"]==request["step_id"]]
    if len(steps)!=1 or type(steps[0]["capability_revision"]) is not int or (steps[0]["capability_id"],steps[0]["capability_revision"])!=(cap,revision):
        raise PermissionError("autonomy_action_step_binding_denied")
    # No caller-supplied target list or payload, and no effect adapter even in
    # SCOPED_EXECUTE. Candidate review is classification, never POST dispatch.
    result={"schema":SCHEMA,"action":request["action"],"capability_id":cap,"capability_revision":revision,
        "mode":mode["effective_mode"],"mode_revision":mode["revision"],"mode_sha256":mode["mode_sha256"],
        **expected,"step_id":request["step_id"],"step_sha256":digest(steps[0]),
        "review_receipt_sha256":review["receipt_sha256"],"effect_class":effect,
        "native_descriptor_sha256":digest(asdict(native)),
        "disposition":"allowlisted_review_only","action_allowlisted":True,
        "claim_allowed":False,"invocation_allowed":False,"execution_allowed":False,
        "native_dispatch_adapter_available":False,"scope_expansion_allowed":False,"grants_authority":False}
    admission.require_open(con)
    if verify_cycle_plan_revision(cycle)!=pin or digest(steps[0])!=result["step_sha256"] or review.get("receipt_sha256")!=result["review_receipt_sha256"]:
        raise PermissionError("autonomy_action_cycle_or_review_changed")
    if admission.load(con)!=control or status(con,environ=environ,now=now)!=mode or REGISTRY.resolve(cap,entrypoint,revision=revision)!=native:
        raise PermissionError("autonomy_action_admission_changed")
    return {**result,"admission_sha256":digest(result)}
