"""PR37-086: monotonic shared deadline and killable pure rule worker."""
from contextlib import contextmanager
from contextvars import ContextVar
import subprocess
import math
from types import MappingProxyType
import sys
import time
from pathlib import Path
from services.fabric.msc_context_manifest import ContextHold

SCHEMA="MSC-REASONING-DEADLINE-1.0"
TOTAL_SECONDS=90
STAGE_SECONDS=MappingProxyType({"context":20,"inference":30,"verification":30,"disposition":10})
_TOTAL=ContextVar("reasoning_total_deadline",default=None)
_STAGE=ContextVar("reasoning_stage_deadline",default=None)

class ReasoningTimeout(ContextHold):
    def __init__(self,stage):
        self.stage=stage
        super().__init__(["reasoning_deadline_exceeded"])
    def receipt(self):
        return {**super().receipt(),"schema":SCHEMA,"error":"reasoning_deadline_exceeded",
                "stage":self.stage,"status":"incomplete","manual_new_run_allowed":True,
                "resume_from_partial_state_allowed":False,"automatic_retry_allowed":False,
                "prior_internal_effects_possible":True,"external_execution_allowed":False}

@contextmanager
def deadline_scope(*,total_seconds=TOTAL_SECONDS):
    if (type(total_seconds) not in (int,float) or total_seconds<=0
            or (type(total_seconds) is float and not math.isfinite(total_seconds))):
        raise ValueError("invalid_reasoning_deadline")
    prior=_TOTAL.get()
    prior_stage=_STAGE.get()
    end=time.monotonic()+min(total_seconds,TOTAL_SECONDS)
    if prior is not None:
        end=min(prior,end)
    if prior_stage is not None:
        end=min(prior_stage[1],end)
    total_token=_TOTAL.set(end)
    stage_token=_STAGE.set(prior_stage)
    try:
        yield
    finally:
        _STAGE.reset(stage_token)
        _TOTAL.reset(total_token)

def active():
    return _TOTAL.get() is not None

def enter_stage(stage):
    if type(stage) is not str or stage not in STAGE_SECONDS:
        raise ValueError("unknown_reasoning_stage")
    if active():
        now=time.monotonic()
        if now>=_TOTAL.get():
            raise ReasoningTimeout(stage)
        previous=_STAGE.get()
        end=min(_TOTAL.get(),now+STAGE_SECONDS[stage])
        if previous is not None and previous[0]==stage:
            end=min(end,previous[1])
        if now>=end:
            raise ReasoningTimeout(stage)
        _STAGE.set((stage,end))
        from services.fabric.msc_private_reasoning_telemetry import stage_started
        stage_started(stage)

def remaining():
    if not active():
        return None
    stage=_STAGE.get()
    end=min(_TOTAL.get(),stage[1]) if stage else _TOTAL.get()
    value=end-time.monotonic()
    if value<=0:
        raise ReasoningTimeout(stage[0] if stage else "total")
    return value

def checkpoint():
    remaining()

def run_worker(command,raw):
    # Only internal fixed commands may call this function. No shell, no model
    # supplied command. TimeoutExpired from subprocess.run kills and reaps child.
    timeout=remaining()
    if timeout is None:
        raise ValueError("reasoning_worker_requires_deadline")
    try:
        result=subprocess.run(command,input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            timeout=timeout,cwd=str(Path(__file__).resolve().parents[2]),check=False)
    except subprocess.TimeoutExpired as exc:
        stage=_STAGE.get()
        raise ReasoningTimeout(stage[0] if stage else "total") from exc
    checkpoint()
    if result.returncode!=0 or len(result.stdout)>2097152:
        raise ValueError("reasoning_worker_failed")
    return result.stdout

def compute_worker(raw):
    return run_worker([sys.executable,"-m","services.fabric.msc_rule_compute_worker"],raw)

def policy_receipt():
    return {"schema":SCHEMA,"total_seconds":TOTAL_SECONDS,"stage_seconds":dict(STAGE_SECONDS),
            "pure_rule_worker_timeout_enforced":True,"other_stages_cooperative":True,
            "hard_end_to_end_timeout_guaranteed":False,"automatic_retry_allowed":False,"grants_authority":False}
