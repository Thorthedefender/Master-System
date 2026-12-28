"""PR37-088: run-local and explicitly authorized cross-request pure rule reuse.

Reuse only verified deterministic rule results after fresh native source checks.
Never cache a whole cycle, plan, authorization decision, mutable store read,
or external tool response. Legacy unscoped requests remain run-local.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
import threading
import time
from collections import OrderedDict
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-RUN-LOCAL-REPLAY-CACHE-1.0"
MAX_ENTRIES=4
MAX_BYTES=4194304
MAX_ENTRY_BYTES=2097152
SHARED_MAX_ENTRIES=16
SHARED_MAX_BYTES=8388608
SHARED_TTL=30
_SHARED=OrderedDict()
_SHARED_LOCK=threading.RLock()
_SHARED_EPOCH=0

def shared_epoch():
    with _SHARED_LOCK:
        return _SHARED_EPOCH
_NATIVE_BUILDER=ContextVar("msc_native_replay_builder",default=None)
_ACTIVE=ContextVar("msc_run_local_replay_cache",default=None)

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def identity(inputs,runtime,scoped):
    if (type(inputs) is not dict or type(runtime) is not dict or type(runtime.get("run_id")) is not str
            or not 1<=len(runtime["run_id"])<=256 or not runtime["run_id"].strip()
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
    from services.fabric.msc_context_manifest import current_cache_grant
    state={"grant":current_cache_grant() if scoped else None,"key":key,"entries":OrderedDict(),"bytes":0,"dependency_key":None,"guard":None,"invalidated":False,
           "cross_key":digest([inputs,{k:v for k,v in runtime.items() if k!="run_id"},scoped]),"namespace":None,"shared_hit":False,"shared_epoch":shared_epoch()}
    token=_ACTIVE.set(state)
    try:
        yield
    finally:
        state["entries"].clear()
        state["bytes"]=0
        _ACTIVE.reset(token)

def bind_dependencies(dependencies,guard,*,namespace=None):
    state=_ACTIVE.get()
    if state is None or not callable(guard):
        raise ValueError("replay_dependency_scope_missing")
    if namespace is not None and (type(namespace) is not str or not namespace.strip()
            or state["namespace"] not in (None,namespace)):
        raise ValueError("replay_namespace_replacement_denied")
    key=digest(dependencies)
    if state["dependency_key"] is not None and state["dependency_key"]!=key:
        raise ValueError("replay_dependency_replacement_denied")
    # Drop any pure evaluation verification entries computed before source binding.
    if state["dependency_key"] is None:
        state["entries"].clear()
        state["bytes"]=0
    state["dependency_key"]=key
    state["guard"]=guard
    if namespace is not None:
        state["namespace"]=namespace
    check_dependencies(state)

def check_dependencies(state):
    from services.fabric.msc_context_manifest import ContextHold,current_cache_grant
    if state["grant"] is not None and current_cache_grant()!=state["grant"]:
        state["invalidated"]=True
        state["entries"].clear();state["bytes"]=0
        raise ContextHold(["reasoning_scope_grant_changed"])
    if state["invalidated"]:
        raise ContextHold(["replay_source_dependencies_invalidated"])
    if state["guard"] is not None:
        try:
            state["guard"]()
            if state["grant"] is not None and current_cache_grant()!=state["grant"]:
                raise ContextHold(["reasoning_scope_grant_changed"])
        except Exception:
            state["invalidated"]=True
            state["entries"].clear()
            state["bytes"]=0
            raise

@contextmanager
def native_dependencies(builder):
    token=_NATIVE_BUILDER.set(builder)
    try:
        yield
    finally:
        _NATIVE_BUILDER.reset(token)

def prepare_native_snapshot(snapshot):
    builder=_NATIVE_BUILDER.get()
    state=_ACTIVE.get()
    if builder is not None and state is not None and state["grant"] is not None:
        builder(snapshot)

def shared_key(state,snapshot,compute):
    # Only the exact native deterministic rule verifier is eligible, not
    # arbitrary callbacks, stored plans, tool responses or authorization.
    from services.fabric import msc_rule_revision_replay as replay
    from services.fabric.msc_context_manifest import current_cache_grant
    grant=current_cache_grant()
    if (state is None or not grant or state["grant"]!=grant or not state["namespace"] or state["guard"] is None
        or state["dependency_key"] is None or compute is not replay.compute
        or state["shared_epoch"]!=shared_epoch()):
        return None
    return digest(["verified-native-rules-v1",grant,state["namespace"],state["cross_key"],
                   state["dependency_key"],state["shared_epoch"],snapshot])

def evict_shared():
    """Discard all shared rule entries after a committed source withdrawal."""
    global _SHARED_EPOCH
    with _SHARED_LOCK:
        _SHARED_EPOCH+=1
        _SHARED.clear()

def shared_get(key):
    if key is None:
        return None
    with _SHARED_LOCK:
        now=time.monotonic()
        for k,(at,_) in list(_SHARED.items()):
            if now-at>=SHARED_TTL:
                del _SHARED[k]
        hit=_SHARED.get(key)
        if hit:
            _SHARED.move_to_end(key)
            return json.loads(hit[1])
    return None

def shared_put(key,data,*,epoch=None):
    if key is None or len(data)>MAX_ENTRY_BYTES:
        return
    with _SHARED_LOCK:
        if epoch is not None and epoch!=_SHARED_EPOCH:
            return
        # A hit must not extend the original verification lifetime.
        old=_SHARED.get(key)
        if old is not None and time.monotonic()-old[0]<SHARED_TTL:
            return
        _SHARED.pop(key,None)
        while _SHARED and (len(_SHARED)>=SHARED_MAX_ENTRIES or sum(len(v[1]) for v in _SHARED.values())+len(data)>SHARED_MAX_BYTES):
            _SHARED.popitem(last=False)
        _SHARED[key]=(time.monotonic(),data)

def initial_outcome(snapshot,compute):
    from services.fabric.msc_reasoning_deadline import checkpoint
    state=_ACTIVE.get()
    if state is not None:
        check_dependencies(state)
        key=shared_key(state,snapshot,compute)
        hit=shared_get(key)
        if hit is not None:
            check_dependencies(state)
            if shared_key(state,snapshot,compute)==key:
                state["shared_hit"]=True
                checkpoint()
                return hit
    return compute(snapshot)

def publish_verified(snapshot,compute,outcome):
    state=_ACTIVE.get()
    if state is not None:
        check_dependencies(state)
        shared_put(shared_key(state,snapshot,compute),canonical(outcome),epoch=state["shared_epoch"])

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
    key=(state["key"],state["dependency_key"],compute,hashlib.sha256(raw).hexdigest())
    entries=state["entries"]
    if key in entries:
        data=entries[key]
        entries.move_to_end(key)
        result=json.loads(data)
        check_dependencies(state)
        checkpoint()
        return result
    shared=shared_key(state,snapshot,compute)
    result=shared_get(shared)
    if result is not None:
        check_dependencies(state)
        if shared_key(state,snapshot,compute)==shared:
            state["shared_hit"]=True
        else:
            result=None
    if result is None:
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
            "cross_request_reuse_allowed":scoped,"cross_request_policy":"exact_grant_source_snapshot_verified_rules_only_v2",
            "whole_cycle_reuse_allowed":False,
            "authorization_reused":False,"grants_authority":False}

def verify_cycle_cache(cycle):
    expected=receipt({k:cycle[k] for k in ("goal","observations","constraints")},
        cycle["runtime_context"],cycle["context_manifest"]["scope_admission_checked"])
    stored=cycle["evidence"]["replay_cache_policy"]
    if "cross_request_policy" not in stored:
        expected.pop("cross_request_policy")
        expected["cross_request_reuse_allowed"]=False
    if canonical(expected)!=canonical(stored):
        raise ValueError("replay_cache_policy_mismatch")
    return expected
