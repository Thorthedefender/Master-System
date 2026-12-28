"""PR37-084: server-owned reasoning model selection; no implicit fallback."""
import hashlib
import os
from dataclasses import dataclass,asdict
from types import MappingProxyType
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_context_manifest import ContextHold
from services.fabric.msc_rule_revision_replay import ENGINE

SCHEMA="MSC-REASONING-MODEL-SELECTION-1.0"
CONFIG="MSC_MASTER_REASONING_MODEL"
NATIVE="native-symbolic-v1"
REQUIRED=("structured_claims","typed_rules","bounded_replay","review_only","local_context")

@dataclass(frozen=True)
class Model:
    model_id:str
    revision:str
    capabilities:tuple
    max_rounds:int
    external:bool

REGISTRY=MappingProxyType({NATIVE:Model(NATIVE,ENGINE,REQUIRED,8,False)})

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def select(*,configured,engine_available,required=REQUIRED,max_rounds=8):
    if type(configured) is not str or configured not in REGISTRY:
        raise ContextHold(["configured_reasoning_model_unavailable"])
    model=REGISTRY[configured]
    if engine_available is not True:
        raise ContextHold(["reasoning_model_adapter_unavailable"])
    if (type(required) is not tuple or any(type(item) is not str for item in required)
            or len(set(required))!=len(required) or not set(REQUIRED)<=set(required) or not set(required)<=set(model.capabilities)
            or type(max_rounds) is not int or not 1<=max_rounds<=model.max_rounds or model.external):
        raise ContextHold(["reasoning_model_capability_mismatch"])
    return {"schema":SCHEMA,"model_id":model.model_id,"revision":model.revision,
        "registry_sha256":digest({k:asdict(v) for k,v in REGISTRY.items()}),
        "required_capabilities":list(required),"max_rounds":max_rounds,"configured":True,
        "adapter_available_at_selection":True,"external_model":False,"external_dispatch_allowed":False,
        "fallback_performed":False,"grants_authority":False}

def configured_selection(logic):
    # Host configuration only; neither imported context nor a model response
    # may select a model. Do not probe or call external providers.
    return select(configured=os.environ.get(CONFIG,NATIVE),
                  engine_available=callable(getattr(logic,"evaluate",None)))

def bind(selection,*,goal,observations,constraints,run_id):
    if (type(selection) is not dict or type(selection.get("required_capabilities")) is not list
            or type(run_id) is not str or not 1<=len(run_id)<=256 or not run_id.strip()
            or type(goal) is not str or type(observations) is not dict or type(constraints) is not list):
        raise ValueError("reasoning_model_selection_mismatch")
    try:
        expected=select(configured=selection.get("model_id"),engine_available=selection.get("adapter_available_at_selection"),
            required=tuple(selection["required_capabilities"]),max_rounds=selection.get("max_rounds"))
        if canonical(selection)!=canonical(expected):
            raise ValueError
    except (ContextHold,ValueError,TypeError,OverflowError,RecursionError):
        raise ValueError("reasoning_model_selection_mismatch") from None
    return {**selection,"request_sha256":digest({"goal":goal,"observations":observations,
            "constraints":constraints,"run_id":run_id})}

def verify_cycle_selection(cycle):
    saved=cycle["evidence"]["model_selection"]
    expected=bind(select(configured=saved["model_id"],engine_available=True),
        goal=cycle["goal"],observations=cycle["observations"],constraints=cycle["constraints"],
        run_id=cycle["runtime_context"]["run_id"])
    snapshot=cycle["logic"]["rule_replay_snapshot"]
    if (canonical(saved)!=canonical(expected) or snapshot["engine"]!=saved["revision"]
            or snapshot["max_rounds"]!=saved["max_rounds"] or snapshot["native"] is not True):
        raise ValueError("reasoning_model_selection_mismatch")
    return expected
