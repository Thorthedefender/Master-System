"""PR37-099: bounded volatile telemetry, never retain request content or IDs."""
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock
import math
import time

SCHEMA="MSC-PRIVATE-REASONING-TELEMETRY-1.0"
STAGES=("context","inference","verification","disposition")
LANES=("core","executive")
MAX_SAMPLES=512
TTL_SECONDS=86400
MAX_MS=3600000
_ACTIVE=ContextVar("reasoning_telemetry_active",default=None)
_LOCK=Lock()
_SAMPLES=deque(maxlen=MAX_SAMPLES)

def _prune(now):
    # Completion timestamps need not be in append order under contention.
    # Remove uncertain or expired retention evidence across the entire
    # bounded ring, even when a newer entry is at the head.
    if not math.isfinite(now):
        _SAMPLES.clear()
        return
    retained=[row for row in _SAMPLES if 0<=now-row[0]<TTL_SECONDS]
    _SAMPLES.clear()
    _SAMPLES.extend(retained)

def _duration(start,end):
    return int(max(0,min(MAX_MS,(end-start)*1000)))

def _close(state,now):
    if not math.isfinite(now) or not math.isfinite(state["started"]) or now<state["started"]:
        state["clock_valid"]=False
        return
    if state["stage"] is not None:
        state["durations"][state["stage"]]+=_duration(state["started"],now)
        state["durations"][state["stage"]]=min(MAX_MS,state["durations"][state["stage"]])

def stage_started(stage):
    state=_ACTIVE.get()
    if state is None or type(stage) is not str or stage not in STAGES:
        return
    now=time.monotonic()
    _close(state,now)
    state["stage"]=stage
    state["started"]=now

@contextmanager
def measure(lane):
    if type(lane) is not str or lane not in LANES:
        raise ValueError("invalid_telemetry_lane")
    now=time.monotonic()
    state={"lane":lane,"stage":None,"started":now,"clock_valid":math.isfinite(now),"durations":{k:0 for k in STAGES},"outcome":"incomplete"}
    token=_ACTIVE.set(state)
    try:
        yield
    except BaseException as exc:
        if isinstance(exc,Exception):
            from services.fabric.msc_reasoning_outcome import classify
            state["outcome"]=classify(exc,"runtime")
        else:
            state["outcome"]="interrupted"
        raise
    finally:
        try:
            end=time.monotonic()
            _close(state,end)
            with _LOCK:
                _prune(end)
                if state["clock_valid"] and math.isfinite(end):
                    _SAMPLES.append((end,lane,dict(state["durations"]),state["outcome"]))
        finally:
            _ACTIVE.reset(token)

def completed(result):
    state=_ACTIVE.get()
    if state is not None:
        from services.fabric.msc_reasoning_outcome import success
        state["outcome"]=success(result)["outcome_code"]
    return result

def summary():
    # Aggregate only: no per-run rows, timestamps, IDs, hashes, exception
    # messages, goal, input, plan, source references or trace.
    with _LOCK:
        _prune(time.monotonic())
        rows=list(_SAMPLES)
    out={}
    for lane in LANES:
        selected=[r for r in rows if r[1]==lane]
        durations={k:{"total_ms":sum(r[2][k] for r in selected),
                      "max_ms":max((r[2][k] for r in selected),default=0)} for k in STAGES}
        counts={}
        for r in selected:
            counts[r[3]]=counts.get(r[3],0)+1
        out[lane]={"samples":len(selected),"stage_durations":durations,"outcome_counts":counts}
    return {"schema":SCHEMA,"lanes":out,"sample_limit":MAX_SAMPLES,"retention_seconds":TTL_SECONDS,
            "process_local":True,"persistent_storage":False,"raw_input_retained":False,
            "run_identifiers_retained":False,"grants_authority":False}
