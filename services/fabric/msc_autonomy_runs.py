"""PR37-154: durable review-run identity, checkpoint and terminal receipt.

No execution lease, automatic recovery dispatch or public write endpoint.
All changes share the cognitive store transaction with the budget ledger.
"""
from services.fabric.msc_autonomy_atomic import atomic
import json
import sqlite3
from services.fabric import msc_autonomy_budget as budget
from services.fabric import msc_autonomy_modes as modes
from services.fabric import msc_autonomy_allowlist as allowlist
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import verify_cycle_plan_revision,MATERIAL
from services.fabric.msc_plan_approval import expiry

SCHEMA="MSC-AUTONOMY-RUN-1.0"
POLICY="autonomy-review-run-v1"
REASONS=frozenset({"review_closed","cancelled","corrected","superseded","rejected","expired",
    "mode_changed","review_revoked","budget_policy_changed","clock_unverified","admission_stopped"})
DDL="""CREATE TABLE IF NOT EXISTS cognitive_autonomy_runs(
    run_id TEXT PRIMARY KEY REFERENCES cognitive_autonomy_budgets(run_id),
    cycle_id TEXT NOT NULL UNIQUE REFERENCES cognitive_cycles(cycle_id),
    run_json TEXT NOT NULL,checkpoint_json TEXT NOT NULL,terminal_json TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS idx_autonomy_active_run_key
    ON cognitive_autonomy_runs(json_extract(run_json,'$.binding.active_key_sha256'))
    WHERE terminal_json IS NULL;"""

def seal(r,key):
    return {**r,key:digest(r)}

def verify(raw,key):
    r=json.loads(raw)
    if (type(r) is not dict or r.get("schema")!=SCHEMA
        or r.get(key)!=digest({k:v for k,v in r.items() if k!=key})
        or r.get("execution_allowed") is not False or r.get("grants_authority") is not False):
        raise ValueError("autonomy_run_receipt_invalid")
    return r

def active_key(material,revision_material):
    return digest(["MSC-AUTONOMY-ACTIVE-KEY-1.0",material["project"],material["scope_sha256"],material["objective_sha256"],revision_material])

def binding(cycle,admission):
    pin=verify_cycle_plan_revision(cycle)
    material={"cycle_id":cycle["cycle_id"],"objective_sha256":digest(cycle["goal"]),
        "project":cycle["runtime_context"]["project"],"scope_sha256":pin["scope_sha256"],
        "revision_sha256":pin["revision_sha256"],"graph_sha256":cycle["evidence"]["plan_graph"]["graph_sha256"],
        "source_dependencies_sha256":digest(cycle["evidence"]["source_dependencies"]),
        "policy_revision":cycle["runtime_context"]["policy_revision"],"run_policy_revision":POLICY,
        "mode_revision":admission["mode_revision"],"mode_sha256":admission["mode_sha256"],
        "mode":admission["mode"],"review_receipt_sha256":admission["review_receipt_sha256"],
        "allowlist_sha256":digest(dict(allowlist.ACTIONS))}
    if (not pin["declared"] or pin["scope_admitted"] is not True
        or admission["cycle_id"]!=material["cycle_id"] or admission["revision_sha256"]!=material["revision_sha256"]
        or admission["scope_sha256"]!=material["scope_sha256"] or admission["project"]!=material["project"]
        or admission.get("admission_sha256")!=digest({k:v for k,v in admission.items() if k!="admission_sha256"})
        or admission.get("execution_allowed") is not False or admission.get("claim_allowed") is not False
        or admission.get("invocation_allowed") is not False
        or admission.get("grants_authority",False) is not False
        or admission.get("native_dispatch_adapter_available",False) is not False
        or admission.get("scope_expansion_allowed",False) is not False
        or type(admission.get("mode_revision")) is not int or admission["mode_revision"]<1
        or admission.get("mode") not in ("OBSERVE","PROPOSE","SCOPED_EXECUTE")):
        raise PermissionError("autonomy_run_binding_denied")
    # Canonical material rather than fuzzy similarity or volatile cycle IDs.
    revision_material={k:pin.get(k) for k in sorted(set(MATERIAL.values())|{"alternatives_sha256","expected_effects_sha256","objective_sha256"})}
    material["active_revision_material"]=revision_material
    material["active_key_sha256"]=active_key(material,revision_material)
    return material

def require_local_admission(con):
    from services.fabric import msc_autonomy_pause as admission
    # Legacy isolated run stores do not install the autonomy control tables.
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name IN ('cognitive_autonomy_admission_controls','cognitive_autonomy_emergency_latch') LIMIT 1").fetchone():
        admission.require_open(con)
        return admission.load(con)
    return None

def require_local_lifecycle(con,cycle_id):
    # Defense in depth for direct internal run helpers, in addition to the
    # authenticated engine entrypoint. Legacy isolated fixtures lack these tables.
    from services.fabric import msc_plan_cancellation as cancellation, msc_plan_pause as pause
    from services.fabric import msc_decision_corrections as corrections
    for table,check in (("cognitive_plan_cancellations",cancellation.require_active),
                        ("cognitive_plan_pauses",pause.require_unpaused),
                        ("cognitive_decision_corrections",corrections.require_not_corrected)):
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
            check(con,cycle_id)
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cognitive_plan_supersessions'").fetchone() and con.execute("SELECT 1 FROM cognitive_plan_supersessions WHERE previous_cycle_id=?",(cycle_id,)).fetchone():
        raise PermissionError("autonomy_run_revision_superseded")

def matches_binding(cycle,admission,run):
    current=binding(cycle,admission)
    if "active_revision_material" not in run["binding"]:
        current.pop("active_revision_material")
    if "active_key_sha256" not in run["binding"]:
        current.pop("active_key_sha256")
    return current==run["binding"]

def require_unique_active(con,material,*,exclude_run_id=None):
    if con.execute("SELECT 1 FROM cognitive_autonomy_budgets b LEFT JOIN cognitive_autonomy_runs r ON b.run_id=r.run_id WHERE r.run_id IS NULL LIMIT 1").fetchone():
        raise ValueError("autonomy_active_run_orphan_budget")
    if con.execute("SELECT 1 FROM cognitive_autonomy_runs r LEFT JOIN cognitive_autonomy_budgets b ON r.run_id=b.run_id WHERE b.run_id IS NULL LIMIT 1").fetchone():
        raise ValueError("autonomy_active_run_budget_missing")
    rows=con.execute("SELECT run_id FROM cognitive_autonomy_runs WHERE terminal_json IS NULL ORDER BY run_id LIMIT 1025").fetchall()
    if len(rows)>1024:
        raise PermissionError("autonomy_active_run_registry_capacity")
    seen=set()
    for (rid,) in rows:
        existing,_,_,_=load(con,rid)
        old=existing["binding"]
        key=old.get("active_key_sha256")
        if key is not None:
            if key in seen:
                raise ValueError("autonomy_active_run_duplicate_binding")
            seen.add(key)
        same_scope=all(old[k]==material[k] for k in ("project","scope_sha256","objective_sha256"))
        if rid!=exclude_run_id and (old.get("active_key_sha256")==material["active_key_sha256"] or ("active_key_sha256" not in old and same_scope)):
            raise PermissionError("autonomy_equivalent_active_run")

def checkpoint(run,base,used,attempts,head,last):
    return seal({"schema":SCHEMA,"run_id":run["run_id"],"run_sha256":run["run_sha256"],
        "budget_sha256":base["budget_sha256"],"debit_head_sha256":head,"attempt_count":len(attempts),
        "cumulative":used,"last_charged_at":last.isoformat(),"native_effect_verified":False,
        "execution_allowed":False,"grants_authority":False},"checkpoint_sha256")

def load(con,run_id):
    row=con.execute("SELECT cycle_id,run_json,checkpoint_json,terminal_json FROM cognitive_autonomy_runs WHERE run_id=?",(run_id,)).fetchone()
    if row is None:
        raise PermissionError("autonomy_run_missing")
    run=verify(row[1],"run_sha256");cp=verify(row[2],"checkpoint_sha256")
    base,used,attempts,head,last=budget.load(con,run_id)
    if (run["run_id"]!=run_id or run["binding"]["cycle_id"]!=row[0]
        or run["binding"].get("run_policy_revision")!=POLICY
        or run["binding"].get("mode") not in ("OBSERVE","PROPOSE","SCOPED_EXECUTE")
        or type(run["binding"].get("mode_revision")) is not int or run["binding"]["mode_revision"]<1 or base["cycle_id"]!=row[0]
        or run["binding_sha256"]!=digest(run["binding"]) or base["binding_sha256"]!=run["binding_sha256"]
        or run["budget_sha256"]!=base["budget_sha256"] or run["opened_at"]!=base["opened_at"]
        or cp!=checkpoint(run,base,used,attempts,head,last)):
        raise ValueError("autonomy_run_checkpoint_mismatch")
    material=run["binding"]
    if "active_revision_material" in material:
        revision_material=material["active_revision_material"]
        if (type(revision_material) is not dict
            or set(revision_material)!=set(MATERIAL.values())|{"alternatives_sha256","expected_effects_sha256","objective_sha256"}
            or material.get("active_key_sha256")!=active_key(material,revision_material)):
            raise ValueError("autonomy_active_run_key_invalid")
    terminal=None
    if row[3] is not None:
        terminal=verify(row[3],"terminal_sha256")
        if (terminal["run_id"]!=run_id or terminal["run_sha256"]!=run["run_sha256"]
            or terminal["checkpoint_sha256"]!=cp["checkpoint_sha256"] or terminal["reason"] not in REASONS
            or expiry(terminal["closed_at"])<last or terminal["actual_outcome_verified"] is not False
            or terminal["automatic_resume_allowed"] is not False):
            raise ValueError("autonomy_run_terminal_mismatch")
    return run,cp,terminal,base

@atomic
def open_run(con,run_id,cycle,admission,limits,expires_at,now,*,environ=None):
    budget.require_tx(con)
    control=require_local_admission(con)
    require_local_lifecycle(con,cycle["cycle_id"])
    material=binding(cycle,admission)
    require_unique_active(con,material)
    bound=digest(material)
    base=budget.open_budget(con,run_id,cycle["cycle_id"],bound,limits,expires_at,now,environ=environ)
    run=seal({"schema":SCHEMA,"run_id":run_id,"binding":material,"binding_sha256":bound,
        "budget_sha256":base["budget_sha256"],"opened_at":base["opened_at"],
        "execution_allowed":False,"grants_authority":False},"run_sha256")
    cp=checkpoint(run,*budget.load(con,run_id))
    con.execute("INSERT INTO cognitive_autonomy_runs VALUES(?,?,?,?,NULL)",
        (run_id,cycle["cycle_id"],json.dumps(run,sort_keys=True),json.dumps(cp,sort_keys=True)))
    if load(con,run_id)!=(run,cp,None,base):
        raise ValueError("autonomy_run_open_readback")
    require_unique_active(con,material,exclude_run_id=run_id)
    if require_local_admission(con)!=control:
        raise PermissionError("autonomy_run_admission_changed")
    require_local_lifecycle(con,cycle["cycle_id"])
    return {"run":run,"checkpoint":cp,"terminal":None,"execution_allowed":False}

@atomic
def charge(con,run_id,cycle,admission,attempt_id,parent_attempt_id,cost,now,*,environ=None):
    budget.require_tx(con)
    control=require_local_admission(con)
    run,cp,terminal,base=load(con,run_id)
    if terminal is not None or not matches_binding(cycle,admission,run):
        raise PermissionError("autonomy_run_terminal_or_binding_changed")
    require_local_lifecycle(con,cycle["cycle_id"])
    require_unique_active(con,run["binding"],exclude_run_id=run_id)
    debit=budget.charge(con,run_id,run["binding_sha256"],attempt_id,parent_attempt_id,cost,
        admission["admission_sha256"],now,environ=environ,linked_checkpoint_sha256=cp["checkpoint_sha256"])
    next_cp=checkpoint(run,*budget.load(con,run_id))
    if load(con,run_id)!=(run,next_cp,None,base):
        raise ValueError("autonomy_run_charge_readback")
    if require_local_admission(con)!=control:
        raise PermissionError("autonomy_run_admission_changed")
    require_local_lifecycle(con,cycle["cycle_id"])
    require_unique_active(con,run["binding"],exclude_run_id=run_id)
    return {"debit":debit,"checkpoint":next_cp,"execution_allowed":False}

@atomic
def close(con,run_id,reason,now):
    budget.require_tx(con)
    if type(reason) is not str or reason not in REASONS:
        raise ValueError("autonomy_run_terminal_reason_invalid")
    run,cp,terminal,base=load(con,run_id)
    current=modes.clock(now)
    if terminal is not None:
        if current<expiry(terminal["closed_at"]):
            raise PermissionError("autonomy_run_clock_unverified")
        if terminal["reason"]!=reason:
            raise PermissionError("autonomy_run_already_terminal")
        return terminal
    if current<expiry(cp["last_charged_at"]):
        # Never fabricate a later wall clock to certify a terminal receipt.
        raise PermissionError("autonomy_run_clock_unverified")
    r=seal({"schema":SCHEMA,"run_id":run_id,"run_sha256":run["run_sha256"],
        "checkpoint_sha256":cp["checkpoint_sha256"],"reason":reason,"closed_at":current.isoformat(),
        "actual_outcome_verified":False,"automatic_resume_allowed":False,
        "execution_allowed":False,"grants_authority":False},"terminal_sha256")
    if con.execute("UPDATE cognitive_autonomy_runs SET terminal_json=? WHERE run_id=? AND terminal_json IS NULL",
        (json.dumps(r,sort_keys=True),run_id)).rowcount!=1:
        raise ValueError("autonomy_run_terminal_conflict")
    if load(con,run_id)!=(run,cp,r,base):
        raise ValueError("autonomy_run_terminal_readback")
    return r

def recover(con,run_id,now,*,environ=None):
    run,cp,terminal,base=load(con,run_id)
    current=modes.clock(now)
    return {"run":run,"checkpoint":cp,"terminal":terminal,
        "status":"terminal" if terminal else "held_for_explicit_revalidation",
        "budget_remaining":budget.remaining(con,run_id,current) if terminal is None else None,
        "deadline_elapsed":current>=expiry(base["expires_at"]),
        "clock_regressed":current<expiry(terminal["closed_at"] if terminal else cp["last_charged_at"]),
        "automatic_resume_allowed":False,"external_execution_recovered":False,
        "execution_allowed":False,"grants_authority":False}


@atomic
def expire_active(con,now,*,after="",limit=32):
    """Explicit bounded cleanup of expired logical runs, retaining their debits."""
    budget.require_tx(con);current=modes.clock(now)
    if type(limit) is not int or not 1<=limit<=32 or type(after) is not str or len(after)>160:
        raise ValueError("autonomy_run_expiry_page_invalid")
    rows=con.execute("SELECT run_id FROM cognitive_autonomy_runs WHERE terminal_json IS NULL AND run_id>? ORDER BY run_id LIMIT ?",(after,limit+1)).fetchall()
    closed=[]
    for (rid,) in rows[:limit]:
        run,cp,terminal,base=load(con,rid)
        if current<expiry(cp["last_charged_at"]):
            raise PermissionError("autonomy_run_clock_unverified")
        if current>=expiry(base["expires_at"]):
            closed.append(close(con,rid,"expired",current))
    return {"closed":closed,"next_after":rows[limit-1][0] if len(rows)>limit else None,
            "automatic_resume_allowed":False,"execution_allowed":False,"grants_authority":False}

def stop_inventory(con,now):
    """Pin every retained logical run; no physical-worker quiescence claim."""
    budget.require_tx(con);current=modes.clock(now)
    rows=con.execute("SELECT run_id FROM cognitive_autonomy_runs ORDER BY run_id LIMIT 1025").fetchall()
    if len(rows)>1024:
        raise ValueError("autonomy_stop_run_inventory_limit")
    heads=[];active=[]
    for (rid,) in rows:
        run,cp,terminal,_=load(con,rid)
        if current<expiry(terminal["closed_at"] if terminal else cp["last_charged_at"]):
            raise PermissionError("autonomy_stop_run_clock_regressed")
        heads.append([rid,run["run_sha256"],cp["checkpoint_sha256"],terminal["terminal_sha256"] if terminal else None])
        if terminal is None:
            active.append(rid)
    if con.execute("SELECT 1 FROM cognitive_autonomy_budgets b LEFT JOIN cognitive_autonomy_runs r ON b.run_id=r.run_id WHERE r.run_id IS NULL LIMIT 1").fetchone():
        raise ValueError("autonomy_stop_orphan_budget")
    return {"active_count":len(active),"active_run_ids":active[:32],"more_active_runs":len(active)>32,
            "run_heads_sha256":digest(heads),"external_workers_stopped_verified":False}

def reconcile_stopped(con,now,*,after="",limit=32):
    """Bounded local run settlement after a committed stop; never resumes work."""
    from services.fabric import msc_autonomy_pause as admission
    budget.require_tx(con);current=modes.clock(now)
    control=admission.load(con)
    if control["state"]=="OPEN" or current<expiry(control["changed_at"]):
        raise PermissionError("autonomy_stop_reconciliation_denied")
    if type(limit) is not int or not 1<=limit<=32 or type(after) is not str or len(after)>160:
        raise ValueError("autonomy_stop_reconciliation_limit")
    rows=con.execute("SELECT run_id FROM cognitive_autonomy_runs WHERE terminal_json IS NULL AND run_id>? ORDER BY run_id LIMIT ?",(after,limit+1)).fetchall()
    closed=[];held=[]
    for (rid,) in rows[:limit]:
        try:
            receipt=close(con,rid,"admission_stopped",current)
            closed.append([rid,receipt["terminal_sha256"]])
        except (ValueError,PermissionError,KeyError,TypeError,OverflowError,sqlite3.Error):
            held.append(rid)
    return {"control_sha256":control["control_sha256"],"closed":closed,"held":held,
            "next_after":rows[limit-1][0] if len(rows)>limit else None,
            "external_workers_stopped_verified":False,"execution_allowed":False,"grants_authority":False}

def close_mode_mismatches(con,mode,now,*,after="",limit=32):
    """Close incompatible *local review runs*, not external workers.
    Mode OFF must remain effective even if a retained run is corrupt.
    """
    budget.require_tx(con)
    if type(limit) is not int or not 1<=limit<=32 or type(after) is not str or len(after)>160:
        raise ValueError("autonomy_mode_reconciliation_limit")
    try:
        rows=con.execute("SELECT run_id FROM cognitive_autonomy_runs WHERE terminal_json IS NULL AND run_id>? ORDER BY run_id LIMIT ?",(after,limit+1)).fetchall()
    except sqlite3.Error:
        return {"local_review_runs_closed":0,"local_review_runs_held":None,"more_active_runs":None,"next_after":None,
            "inventory_unavailable":True,"external_workers_stopped_verified":False,"execution_allowed":False,"grants_authority":False}
    closed=held=0
    for (rid,) in rows[:limit]:
        con.execute("SAVEPOINT autonomy_mode_run_reconcile")
        try:
            run,_,terminal,_=load(con,rid)
            if terminal is None and (mode["effective_mode"]=="OFF" or run["binding"]["mode_sha256"]!=mode.get("mode_sha256")):
                receipt=close(con,rid,"mode_changed",now)
                if load(con,rid)[2]!=receipt:
                    raise ValueError("autonomy_mode_run_close_mismatch")
                closed+=1
        except (ValueError,PermissionError,KeyError,TypeError,OverflowError,sqlite3.Error):
            con.execute("ROLLBACK TO autonomy_mode_run_reconcile")
            held+=1
        finally:
            con.execute("RELEASE autonomy_mode_run_reconcile")
    return {"local_review_runs_closed":closed,"local_review_runs_held":held,"more_active_runs":len(rows)>limit,"next_after":rows[limit-1][0] if len(rows)>limit else None,
        "external_workers_stopped_verified":False,"execution_allowed":False,"grants_authority":False}
