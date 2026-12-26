"""PR37-153: cumulative, restart-safe logical budget for review-only runs.

All attempted work is precharged, including nested attempts and retries.
There are no refunds or resets; this is not physical resource enforcement.
"""
from services.fabric.msc_autonomy_atomic import atomic
import json
import os
from datetime import timedelta
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_approval import expiry,unique,ID,HEX
from services.fabric.msc_autonomy_modes import clock

SCHEMA="MSC-AUTONOMY-RUN-BUDGET-1.0"
ENV="MSC_MASTER_AUTONOMY_RUN_LIMITS"
DIMENSIONS=("steps","elapsed_ms","cpu_ms","disk_bytes","effect_count")
HARD={"steps":128,"elapsed_ms":900000,"cpu_ms":900000,"disk_bytes":67108864,"effect_count":0}
DDL="""CREATE TABLE IF NOT EXISTS cognitive_autonomy_budgets(
    run_id TEXT PRIMARY KEY, cycle_id TEXT NOT NULL UNIQUE REFERENCES cognitive_cycles(cycle_id),
    receipt_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cognitive_autonomy_budget_debits(
    run_id TEXT NOT NULL REFERENCES cognitive_autonomy_budgets(run_id),
    sequence INTEGER NOT NULL CHECK(sequence BETWEEN 1 AND 128),
    attempt_id TEXT NOT NULL, receipt_json TEXT NOT NULL,
    PRIMARY KEY(run_id,sequence),UNIQUE(run_id,attempt_id));"""

def vector(v,*,limits=False):
    if type(v) is not dict or set(v)!=set(DIMENSIONS) or any(
        type(v[k]) is not int or not 0<=v[k]<=HARD[k] for k in DIMENSIONS):
        raise ValueError("autonomy_budget_vector_invalid")
    if v["steps"]<1 or v["elapsed_ms"]<1:
        raise ValueError("autonomy_budget_positive_cost_required")
    return {k:v[k] for k in DIMENSIONS}

def policy(environ=None):
    raw=(os.environ if environ is None else environ).get(ENV)
    try:
        if type(raw) is not str or len(raw)>2048:
            raise ValueError()
        return vector(json.loads(raw,object_pairs_hook=unique),limits=True)
    except (ValueError,TypeError,OverflowError,RecursionError):
        raise PermissionError("autonomy_budget_policy_unavailable") from None

def seal(r,key):
    return {**r,key:digest(r)}

def verified(raw,key):
    if type(raw) is not str or len(raw)>16384:
        raise ValueError("autonomy_budget_receipt_limit")
    r=json.loads(raw,object_pairs_hook=unique)
    fields={"schema","run_id","execution_allowed","grants_authority",key}
    fields|=({"cycle_id","binding_sha256","limits","policy_sha256","opened_at","expires_at","physical_limits_verified"} if key=="budget_sha256" else
        {"sequence","attempt_id","parent_attempt_id","budget_sha256","previous_sha256","action_sha256","cost","cumulative","charged_at","refundable"})
    if (type(r) is not dict or set(r)!=fields or r.get("schema")!=SCHEMA
        or r.get(key)!=digest({k:v for k,v in r.items() if k!=key})
        or r.get("execution_allowed") is not False or r.get("grants_authority") is not False):
        raise ValueError("autonomy_budget_receipt_invalid")
    return r

def require_tx(con):
    if not con.in_transaction:
        raise RuntimeError("autonomy_budget_transaction_required")

@atomic
def open_budget(con,run_id,cycle_id,binding,limits,expires_at,now,*,environ=None):
    require_tx(con)
    current=clock(now)
    if (type(run_id) is not str or not ID.fullmatch(run_id)
        or type(cycle_id) is not str or not ID.fullmatch(cycle_id)
        or type(binding) is not str or not HEX.fullmatch(binding)):
        raise ValueError("autonomy_budget_binding_invalid")
    cap=vector(limits,limits=True);configured=policy(environ)
    if any(cap[k]>configured[k] for k in DIMENSIONS):
        raise PermissionError("autonomy_budget_policy_exceeded")
    deadline=min(clock(expires_at),current+timedelta(milliseconds=cap["elapsed_ms"]))
    if deadline<=current:
        raise PermissionError("autonomy_budget_expired")
    r=seal({"schema":SCHEMA,"run_id":run_id,"cycle_id":cycle_id,"binding_sha256":binding,
        "limits":cap,"policy_sha256":digest(configured),"opened_at":current.isoformat(),
        "expires_at":deadline.isoformat(),"physical_limits_verified":False,
        "execution_allowed":False,"grants_authority":False},"budget_sha256")
    if con.execute("SELECT 1 FROM cognitive_autonomy_budgets WHERE cycle_id=? OR run_id=?",(cycle_id,run_id)).fetchone():
        raise PermissionError("autonomy_budget_already_exists")
    con.execute("INSERT INTO cognitive_autonomy_budgets VALUES(?,?,?)",(run_id,cycle_id,json.dumps(r,sort_keys=True)))
    if load(con,run_id)[0]!=r:
        raise ValueError("autonomy_budget_open_readback")
    if policy(environ)!=configured:
        raise PermissionError("autonomy_budget_policy_changed_during_open")
    return r

def load(con,run_id):
    row=con.execute("SELECT cycle_id,receipt_json FROM cognitive_autonomy_budgets WHERE run_id=?",(run_id,)).fetchone()
    if row is None:
        raise PermissionError("autonomy_budget_missing")
    base=verified(row[1],"budget_sha256")
    if ((base["run_id"],base["cycle_id"])!=(run_id,row[0])
        or base.get("physical_limits_verified") is not False
        or any(type(base.get(k)) is not str or not HEX.fullmatch(base[k]) for k in ("binding_sha256","policy_sha256"))
        or any(type(base.get(k)) is not str or not ID.fullmatch(base[k]) for k in ("run_id","cycle_id"))):
        raise ValueError("autonomy_budget_binding_mismatch")
    limits=vector(base["limits"],limits=True)
    opened=expiry(base["opened_at"]);deadline=expiry(base["expires_at"])
    if deadline<=opened or deadline>opened+timedelta(milliseconds=limits["elapsed_ms"]):
        raise ValueError("autonomy_budget_deadline_invalid")
    used={k:0 for k in DIMENSIONS}; attempts={}; prior=base["budget_sha256"];last=opened
    rows=con.execute("SELECT sequence,attempt_id,receipt_json FROM cognitive_autonomy_budget_debits WHERE run_id=? ORDER BY sequence LIMIT 129",(run_id,)).fetchall()
    if len(rows)>HARD["steps"]:
        raise ValueError("autonomy_budget_ledger_limit")
    for seq,key,raw in rows:
        r=verified(raw,"debit_sha256")
        at=expiry(r["charged_at"]);cost=vector(r["cost"])
        if (type(r.get("sequence")) is not int or type(key) is not str or not ID.fullmatch(key)
            or type(r.get("action_sha256")) is not str or not HEX.fullmatch(r["action_sha256"])
            or r.get("refundable") is not False or at+timedelta(milliseconds=cost["elapsed_ms"])>deadline
            or seq!=len(attempts)+1 or r["sequence"]!=seq or r["attempt_id"]!=key or key in attempts
            or r["run_id"]!=run_id or r["budget_sha256"]!=base["budget_sha256"] or r["previous_sha256"]!=prior
            or at<last or at>=deadline or (r["parent_attempt_id"] is not None and r["parent_attempt_id"] not in attempts)):
            raise ValueError("autonomy_budget_debit_chain_invalid")
        used={k:used[k]+cost[k] for k in DIMENSIONS}
        if vector(r["cumulative"])!=used or any(used[k]>limits[k] for k in DIMENSIONS):
            raise ValueError("autonomy_budget_debit_total_invalid")
        attempts[key]=r;prior=r["debit_sha256"];last=at
    return base,used,attempts,prior,last

@atomic
def charge(con,run_id,binding,attempt_id,parent_attempt_id,cost,action_sha256,now,*,environ=None,linked_checkpoint_sha256=None):
    require_tx(con)
    current=clock(now)
    base,used,attempts,prior,last=load(con,run_id)
    linked=None
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cognitive_autonomy_runs'").fetchone():
        row=con.execute("SELECT run_id FROM cognitive_autonomy_runs WHERE run_id=? OR cycle_id=?",(run_id,base["cycle_id"])).fetchone()
        if row is not None:
            from services.fabric import msc_autonomy_runs as runs
            run,cp,terminal,_=runs.load(con,row[0])
            if row[0]!=run_id or terminal is not None or linked_checkpoint_sha256!=cp["checkpoint_sha256"]:
                raise PermissionError("autonomy_budget_linked_run_checkpoint_required")
            runs.require_local_lifecycle(con,base["cycle_id"])
            linked=(run,cp)
    if (binding!=base["binding_sha256"] or digest(policy(environ))!=base["policy_sha256"]):
        raise PermissionError("autonomy_budget_binding_or_policy_changed")
    if current<last or current>=expiry(base["expires_at"]):
        raise PermissionError("autonomy_budget_clock_or_deadline_hold")
    if (type(attempt_id) is not str or not ID.fullmatch(attempt_id)
        or type(action_sha256) is not str or not HEX.fullmatch(action_sha256)
        or (parent_attempt_id is not None and (type(parent_attempt_id) is not str or parent_attempt_id not in attempts))):
        raise ValueError("autonomy_budget_attempt_invalid")
    cost=vector(cost)
    if attempt_id in attempts:
        old=attempts[attempt_id]
        if (old["parent_attempt_id"],old["cost"],old["action_sha256"])!=(parent_attempt_id,cost,action_sha256):
            raise PermissionError("autonomy_budget_attempt_reused")
        return {"receipt":old,"new_debit":False,"work_may_start":False}
    total={k:used[k]+cost[k] for k in DIMENSIONS}
    if (len(attempts)>=HARD["steps"] or any(total[k]>base["limits"][k] for k in DIMENSIONS)
        or current+timedelta(milliseconds=cost["elapsed_ms"])>expiry(base["expires_at"])):
        raise PermissionError("autonomy_budget_exhausted")
    r=seal({"schema":SCHEMA,"run_id":run_id,"sequence":len(attempts)+1,"attempt_id":attempt_id,
        "parent_attempt_id":parent_attempt_id,"budget_sha256":base["budget_sha256"],"previous_sha256":prior,
        "action_sha256":action_sha256,"cost":cost,"cumulative":total,"charged_at":current.isoformat(),
        "refundable":False,"execution_allowed":False,"grants_authority":False},"debit_sha256")
    con.execute("INSERT INTO cognitive_autonomy_budget_debits VALUES(?,?,?,?)",
                (run_id,r["sequence"],attempt_id,json.dumps(r,sort_keys=True)))
    saved_base,saved_total,saved_attempts,saved_head,saved_last=load(con,run_id)
    if saved_base!=base or saved_total!=total or saved_attempts!={**attempts,attempt_id:r} or saved_head!=r["debit_sha256"] or saved_last!=current:
        raise ValueError("autonomy_budget_debit_readback")
    if linked is not None:
        # The linked checkpoint advances inside the debit savepoint itself.
        # Even a direct internal call with a current pin cannot split the ledger.
        run,cp=linked
        next_cp=runs.checkpoint(run,*load(con,run_id))
        if con.execute("UPDATE cognitive_autonomy_runs SET checkpoint_json=? WHERE run_id=? AND terminal_json IS NULL AND checkpoint_json=?",
            (json.dumps(next_cp,sort_keys=True),run_id,json.dumps(cp,sort_keys=True))).rowcount!=1:
            raise ValueError("autonomy_budget_linked_checkpoint_conflict")
        if runs.load(con,run_id)[1]!=next_cp:
            raise ValueError("autonomy_budget_linked_checkpoint_readback")
    if digest(policy(environ))!=base["policy_sha256"]:
        raise PermissionError("autonomy_budget_policy_changed_during_debit")
    return {"receipt":r,"new_debit":True,"work_may_start":False}

def remaining(con,run_id,now):
    """Durable logical headroom; not measured physical consumption."""
    base,used,_,_,last=load(con,run_id)
    current=clock(now)
    wall=max(0,int((expiry(base["expires_at"])-current).total_seconds()*1000))
    limits={k:base["limits"][k]-used[k] for k in DIMENSIONS}
    limits["elapsed_ms"]=min(limits["elapsed_ms"],wall)
    if current<last or wall==0:
        limits={k:0 for k in DIMENSIONS}
    return {"logical_remaining":limits,"wall_window_remaining_ms":wall,
            "physical_usage_verified":False,"work_may_start":False}
