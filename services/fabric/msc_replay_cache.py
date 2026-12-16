"""PR37-088: bounded run-local verified computation reuse.

Legacy shared stores cannot prove cross-request grant equivalence. Cache only
pure replay outcomes within the same server-bound run; never a cycle, plan,
authorization decision, mutable store read, or external tool response.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
from collections import OrderedDict
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-RUN-LOCAL-REPLAY-CACHE-1.0"
MAX_ENTRIES=4
MAX_BYTES=4194304
MAX_ENTRY_BYTES=2097152
_ACTIVE=ContextVar("msc_run_local_replay_cache",default=None)

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def identity(inputs,runtime,scoped):
    if (type(runtime) is not dict or type(runtime.get("run_id")) is not str
            or runtime.get("grants_authority") is not False or type(scoped) is not bool):
        raise ValueError("invalid_replay_cache_scope")
    return digest({"inputs":inputs,"runtime":runtime,"scope_admission_checked":scoped})

@contextmanager
def cache_scope(inputs,runtime,scoped):
    key=identity(inputs,runtime,scoped)
    prior=_ACTIVE.get()
    if prior is not None:
        if prior["key"]!=key:
            raise ValueError("replay_cache_scope_replacement_denied")
        yield
        return
    state={"key":key,"entries":OrderedDict(),"bytes":0,"dependency_key":None,"guard":None,"invalidated":False}
    token=_ACTIVE.set(state)
    try:
        yield
    finally:
        state["entries"].clear()
        state["bytes"]=0
        _ACTIVE.reset(token)

def bind_dependencies(dependencies,guard):
    state=_ACTIVE.get()
    if state is None or not callable(guard):
        raise ValueError("replay_dependency_scope_missing")
    key=digest(dependencies)
    if state["dependency_key"] is not None and state["dependency_key"]!=key:
        raise ValueError("replay_dependency_replacement_denied")
    # Drop any pure evaluation verification entries computed before source binding.
    if state["dependency_key"] is None:
        state["entries"].clear()
        state["bytes"]=0
    state["dependency_key"]=key
    state["guard"]=guard
    check_dependencies(state)

def check_dependencies(state):
    from services.fabric.msc_context_manifest import ContextHold
    if state["invalidated"]:
        raise ContextHold(["replay_source_dependencies_invalidated"])
    if state["guard"] is not None:
        try:
            state["guard"]()
        except Exception:
            state["invalidated"]=True
            state["entries"].clear()
            state["bytes"]=0
            raise

def verified_outcome(snapshot,compute):
    # The first verification is independent of the initial inference. Later
    # verifications compare their own full logical outcome to this exact result.
    from services.fabric.msc_reasoning_deadline import checkpoint
    checkpoint()
    state=_ACTIVE.get()
    if state is None:
        return compute(snapshot)
    check_dependencies(state)
    raw=canonical(snapshot)
    key=(state["key"],state["dependency_key"],hashlib.sha256(raw).hexdigest())
    entries=state["entries"]
    if key in entries:
        data=entries[key]
        entries.move_to_end(key)
        result=json.loads(data)
        checkpoint()
        return result
    result=compute(snapshot)
    checkpoint()
    check_dependencies(state)
    data=canonical(result)
    if len(data)<=MAX_ENTRY_BYTES:
        while entries and (len(entries)>=MAX_ENTRIES or state["bytes"]+len(data)>MAX_BYTES):
            _,removed=entries.popitem(last=False)
            state["bytes"]-=len(removed)
        entries[key]=data
        state["bytes"]+=len(data)
    return json.loads(data)

def receipt(inputs,runtime,scoped):
    return {"schema":SCHEMA,"scope_sha256":identity(inputs,runtime,scoped),
            "max_entries":MAX_ENTRIES,"max_bytes":MAX_BYTES,
            "snapshot_revision_bound":True,"initial_inference_reused_for_first_verification":False,
            "cross_request_reuse_allowed":False,"whole_cycle_reuse_allowed":False,
            "authorization_reused":False,"grants_authority":False}

def verify_cycle_cache(cycle):
    expected=receipt({k:cycle[k] for k in ("goal","observations","constraints")},
        cycle["runtime_context"],cycle["context_manifest"]["scope_admission_checked"])
    if canonical(expected)!=canonical(cycle["evidence"]["replay_cache_policy"]):
        raise ValueError("replay_cache_policy_mismatch")
    return expected
