"""PR37-085: explicitly configured, pre-inference-only fallback policy."""
import os
import re
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_context_manifest import ContextHold, explicit_scope
from services.fabric.msc_reasoning_request import NATIVE_BUDGET, SOURCE_LANES
from services.fabric.msc_reasoning_model_registry import CONFIG,NATIVE,REQUIRED,select,bind,digest

SCHEMA="MSC-INFERENCE-FALLBACK-1.0"
FALLBACK_CONFIG="MSC_MASTER_REASONING_FALLBACK"
ID=re.compile(r"[a-z][a-z0-9.-]{0,79}")

def negotiate(*,primary,fallback,available,goal,observations,constraints,run_id,scoped):
    if (type(primary) is not str or not ID.fullmatch(primary) or type(fallback) is not str
            or fallback not in ("",NATIVE) or (fallback and fallback==primary)
            or type(available) is not bool or type(scoped) is not bool):
        raise ContextHold(["invalid_reasoning_fallback_configuration"])
    if (type(goal) is not str or not goal.strip() or type(observations) is not dict
            or type(constraints) is not list or any(type(item) is not str for item in constraints)
            or type(run_id) is not str or not 1<=len(run_id)<=256 or not run_id.strip()):
        raise ContextHold(["invalid_reasoning_fallback_request"])
    request={"goal":goal,"observations":observations,"constraints":constraints,"run_id":run_id}
    contract={"request_sha256":digest(request),"scope":"legacy-shared","scope_admission_checked":scoped,
              "source_lanes":list(SOURCE_LANES),"budget":dict(NATIVE_BUDGET),
              "required_capabilities":list(REQUIRED),"external_dispatch_allowed":False,"grants_authority":False}
    attempts=[]
    selection=None
    for model in [primary]+([fallback] if fallback else []):
        try:
            selection=select(configured=model,engine_available=available)
        except ContextHold as exc:
            attempts.append({"model_id":model,"status":"unavailable","gaps":list(exc.gaps)})
            # Fallback is not a way around a capability or policy denial.
            if not set(exc.gaps)<={"configured_reasoning_model_unavailable","reasoning_model_adapter_unavailable"}:
                raise
            continue
        attempts.append({"model_id":model,"status":"selected","gaps":[]})
        break
    if selection is None:
        raise ContextHold(["reasoning_fallback_exhausted"])
    return bind(selection,**request),{"schema":SCHEMA,"primary":primary,"configured_fallback":fallback,
        "attempts":attempts,"selected_model":selection["model_id"],"fallback_used":selection["model_id"]!=primary,
        "contract":contract,"contract_sha256":digest(contract),"phase":"before_inference",
        "post_failure_retry_allowed":False,"grants_authority":False}

def configured_fallback(logic,**request):
    return negotiate(primary=os.environ.get(CONFIG,NATIVE),fallback=os.environ.get(FALLBACK_CONFIG,""),
        available=callable(getattr(logic,"evaluate",None)),scoped=explicit_scope(),**request)

def verify_cycle_fallback(cycle):
    ev=cycle["evidence"]
    saved=ev.get("inference_fallback")
    if (type(saved) is not dict or saved.get("schema")!=SCHEMA
            or saved.get("phase")!="before_inference" or saved.get("post_failure_retry_allowed") is not False
            or saved.get("grants_authority") is not False
            or type(saved.get("primary")) is not str or type(saved.get("configured_fallback")) is not str
            or type(saved.get("contract")) is not dict
            or saved["contract"].get("external_dispatch_allowed") is not False
            or saved["contract"].get("grants_authority") is not False
            or saved.get("contract_sha256")!=digest(saved["contract"])):
        raise ValueError("inference_fallback_receipt_mismatch")
    selection,expected=negotiate(primary=saved["primary"],fallback=saved["configured_fallback"],available=True,
        goal=cycle["goal"],observations=cycle["observations"],constraints=cycle["constraints"],
        run_id=cycle["runtime_context"]["run_id"],scoped=cycle["context_manifest"]["scope_admission_checked"])
    if canonical(saved)!=canonical(expected) or canonical(selection)!=canonical(ev["model_selection"]):
        raise ValueError("inference_fallback_receipt_mismatch")
    return expected
