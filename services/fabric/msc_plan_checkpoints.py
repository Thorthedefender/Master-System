"""PR37-127: durable candidate checkpoints; unresolved effects forbid retry.

No native execution adapter exists in this lane. A review grant cannot record
an actual completed effect or start dispatch. An isolated reconciliation model
is available for testing the failure boundary without a live side effect.
"""
import json
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_branch_failure_isolation import from_recovery as isolate_failures
from services.fabric.msc_completion_aggregation import from_evidence as aggregate_completion

SCHEMA="MSC-PLAN-CHECKPOINT-1.0"
DDL="""
CREATE TABLE IF NOT EXISTS cognitive_plan_checkpoints(
    cycle_id TEXT NOT NULL REFERENCES cognitive_cycles(cycle_id),
    step_id TEXT NOT NULL, revision_sha256 TEXT NOT NULL,
    receipt_json TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY(cycle_id,step_id));
CREATE TABLE IF NOT EXISTS cognitive_checkpoint_uncertainties(
    cycle_id TEXT NOT NULL, step_id TEXT NOT NULL,
    receipt_json TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY(cycle_id,step_id),
    FOREIGN KEY(cycle_id,step_id) REFERENCES cognitive_plan_checkpoints(cycle_id,step_id));
CREATE TABLE IF NOT EXISTS cognitive_checkpoint_journal(
    cycle_id TEXT NOT NULL REFERENCES cognitive_cycles(cycle_id),
    event_no INTEGER NOT NULL CHECK(event_no BETWEEN 0 AND 32),
    receipt_json TEXT NOT NULL, PRIMARY KEY(cycle_id,event_no));
CREATE TRIGGER IF NOT EXISTS checkpoint_journal_no_replace BEFORE INSERT ON cognitive_checkpoint_journal
WHEN EXISTS(SELECT 1 FROM cognitive_checkpoint_journal WHERE cycle_id=NEW.cycle_id AND event_no=NEW.event_no)
BEGIN SELECT RAISE(ABORT,'checkpoint_journal_append_only'); END;
CREATE TRIGGER IF NOT EXISTS checkpoint_journal_no_update BEFORE UPDATE ON cognitive_checkpoint_journal
BEGIN SELECT RAISE(ABORT,'checkpoint_journal_append_only'); END;
CREATE TRIGGER IF NOT EXISTS checkpoint_journal_no_delete BEFORE DELETE ON cognitive_checkpoint_journal
BEGIN SELECT RAISE(ABORT,'checkpoint_journal_append_only'); END;
"""

def seal(material):
    return {**material,"checkpoint_sha256":digest(material)}

def verify(receipt):
    if (type(receipt) is not dict or receipt.get("schema")!=SCHEMA
        or receipt.get("checkpoint_sha256")!=digest({k:v for k,v in receipt.items() if k!="checkpoint_sha256"})
        or receipt.get("execution_allowed") is not False or receipt.get("grants_authority") is not False):
        raise ValueError("plan_checkpoint_receipt_mismatch")
    return receipt

def baseline(cycle):
    rev=verify_cycle_plan_revision(cycle)
    graph=cycle["evidence"]["plan_graph"]
    if not rev["declared"] or rev["scope_admitted"] is not True:
        raise PermissionError("plan_checkpoint_scope_denied")
    steps={r["id"]:r for r in graph["steps"]}
    order=graph["order"]
    if len(steps)!=len(graph["steps"]) or len(steps)!=len(order) or not 1<=len(order)<=32 or set(steps)!=set(order):
        raise ValueError("plan_checkpoint_graph_invalid")
    preceding=set()
    for key in order:
        deps=steps[key]["depends_on"]
        if type(deps) is not list or len(deps)!=len(set(deps)) or not set(deps)<=preceding:
            raise ValueError("plan_checkpoint_dependency_order_invalid")
        preceding.add(key)
    return [seal({"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"step_id":key,
        "revision_sha256":rev["revision_sha256"],"step_sha256":digest(steps[key]),
        "depends_on":steps[key]["depends_on"],"status":"not_dispatched",
        "execution_confirmed":False,"postcondition_verified":False,
        "execution_allowed":False,"grants_authority":False}) for key in order]

JOURNAL_SCHEMA="MSC-CHECKPOINT-JOURNAL-1.0"

def journal_event(cycle_id,number,previous,kind,material,now):
    from services.fabric.msc_plan_timing import instant
    stamp=instant(now.isoformat()).isoformat(timespec="microseconds")
    r={"schema":JOURNAL_SCHEMA,"cycle_id":cycle_id,"event_no":number,
        "previous_sha256":previous,"kind":kind,"material":material,"recorded_at":stamp,
        "execution_allowed":False,"grants_authority":False}
    return {**r,"event_sha256":digest(r)}

def journal(con,cycle,rows):
    """Reconstruct the exact uncertainty set from a separate retained journal.

    Legacy rows have no historical journal; never invent earlier events.
    """
    from services.fabric.msc_plan_timing import instant
    cid=cycle["cycle_id"]
    events=con.execute("SELECT event_no,receipt_json FROM cognitive_checkpoint_journal WHERE cycle_id=? ORDER BY event_no LIMIT 34",(cid,)).fetchall()
    if not events:
        return None
    if rows is None or len(events)>33:
        raise ValueError("checkpoint_journal_orphan_or_budget")
    expected={r["step_id"]:uncertainty_receipt(r) for r in rows}
    previous=None;stamp=None;held={};origin=None;recorded={};events_legacy=set()
    baseline_entries=con.execute("SELECT step_id,created_at FROM cognitive_plan_checkpoints WHERE cycle_id=? LIMIT 33",(cid,)).fetchall()
    baseline_times=[(created,) for _,created in baseline_entries]
    baseline_by_step={key:instant(created) for key,created in baseline_entries}
    if set(baseline_by_step)!=set(expected):
        raise ValueError("checkpoint_journal_baseline_time_inventory")
    if len(baseline_times)!=len(rows):
        raise ValueError("checkpoint_journal_baseline_time_inventory")
    fields={"schema","cycle_id","event_no","previous_sha256","kind","material","recorded_at","execution_allowed","grants_authority","event_sha256"}
    for n,(seq,raw) in enumerate(events):
        if type(raw) is not str or len(raw)>65536:
            raise ValueError("checkpoint_journal_event_budget")
        r=json.loads(raw)
        if (type(r) is not dict or set(r)!=fields or r["schema"]!=JOURNAL_SCHEMA
            or r["cycle_id"]!=cid or seq!=n or type(r["event_no"]) is not int or r["event_no"]!=n
            or r["previous_sha256"]!=previous or r["execution_allowed"] is not False or r["grants_authority"] is not False
            or r["event_sha256"]!=digest({k:v for k,v in r.items() if k!="event_sha256"})):
            raise ValueError("checkpoint_journal_event_changed")
        t=instant(r["recorded_at"])
        if stamp is not None and t<stamp:
            raise ValueError("checkpoint_journal_clock_regressed")
        m=r["material"]
        if n==0:
            if (r["kind"] not in ("initialized","legacy_adopted") or type(m) is not dict
                or set(m)!={"baseline_sha256","uncertainties"} or m["baseline_sha256"]!=digest(rows)
                or type(m["uncertainties"]) is not dict or not set(m["uncertainties"])<=set(expected)
                or any(v!=expected[k] for k,v in m["uncertainties"].items())
                or (r["kind"]=="initialized" and m["uncertainties"])):
                raise ValueError("checkpoint_journal_baseline_changed")
            held=dict(m["uncertainties"]);origin=r["kind"];events_legacy=set(held)
            times=[instant(x[0]) for x in baseline_times]
            if any(v>t for v in times) or (origin=="initialized" and any(v!=t for v in times)):
                raise ValueError("checkpoint_journal_baseline_time_changed")
            for key in held:
                recorded[key]=t
        else:
            if (r["kind"]!="uncertainty_reported" or type(m) is not dict
                or m.get("step_id") not in expected or m["step_id"] in held or m!=expected[m["step_id"]]):
                raise ValueError("checkpoint_journal_uncertainty_changed")
            held[m["step_id"]]=m
            recorded[m["step_id"]]=t
        previous=r["event_sha256"];stamp=t
    actual={}
    for key,raw,created in con.execute("SELECT step_id,receipt_json,created_at FROM cognitive_checkpoint_uncertainties WHERE cycle_id=? LIMIT 33",(cid,)):
        if key in actual or key not in expected or json.loads(raw)!=expected[key] or key not in recorded:
            raise ValueError("checkpoint_journal_uncertainty_changed")
        actual_time=instant(created)
        if actual_time<baseline_by_step[key] or actual_time>recorded[key] or (not (origin=="legacy_adopted" and key in events_legacy) and actual_time!=recorded[key]):
            raise ValueError("checkpoint_journal_uncertainty_changed")
        actual[key]=expected[key]
    if actual!=held:
        raise ValueError("checkpoint_journal_uncertainty_inventory_changed")
    return {"event_count":len(events),"last_event_sha256":previous,"last_recorded_at":stamp,"origin":origin}

def append_event(con,event):
    con.execute("INSERT INTO cognitive_checkpoint_journal VALUES(?,?,?)",
        (event["cycle_id"],event["event_no"],json.dumps(event,sort_keys=True)))

def load(con,cycle):
    expected=baseline(cycle)
    rows=con.execute("SELECT step_id,revision_sha256,receipt_json FROM cognitive_plan_checkpoints WHERE cycle_id=? LIMIT 33",
        (cycle["cycle_id"],)).fetchall()
    if not rows:
        journal(con,cycle,None)
        if con.execute("SELECT 1 FROM cognitive_checkpoint_uncertainties WHERE cycle_id=? LIMIT 1",(cycle["cycle_id"],)).fetchone():
            raise ValueError("plan_checkpoint_orphan_uncertainty")
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cognitive_effect_divergences'").fetchone() and con.execute("SELECT 1 FROM cognitive_effect_divergences WHERE cycle_id=? LIMIT 1",(cycle["cycle_id"],)).fetchone():
            raise ValueError("plan_checkpoint_orphan_divergence")
        return None
    saved={}
    for key,revision,raw in rows:
        receipt=verify(json.loads(raw))
        if receipt["step_id"]!=key or receipt["revision_sha256"]!=revision:
            raise ValueError("plan_checkpoint_binding_mismatch")
        saved[key]=receipt
    if saved!={r["step_id"]:r for r in expected}:
        raise ValueError("plan_checkpoint_set_mismatch")
    journal(con,cycle,expected)
    return expected

def initialize(con,cycle,now):
    con.execute("SAVEPOINT checkpoint_initialize")
    try:
        result=_initialize(con,cycle,now)
        if load(con,cycle) is None or recovery(con,cycle)!=result:
            raise ValueError("plan_checkpoint_initialization_postcondition")
    except BaseException:
        con.execute("ROLLBACK TO checkpoint_initialize")
        con.execute("RELEASE checkpoint_initialize")
        raise
    con.execute("RELEASE checkpoint_initialize")
    return result

def _initialize(con,cycle,now):
    expected=baseline(cycle)
    stored=load(con,cycle)
    if stored is None:
        con.executemany("INSERT INTO cognitive_plan_checkpoints VALUES(?,?,?,?,?)",
            [(r["cycle_id"],r["step_id"],r["revision_sha256"],json.dumps(r,sort_keys=True),now.isoformat()) for r in expected])
    if journal(con,cycle,expected) is None:
        # Validate all legacy uncertainty/divergence evidence before adopting.
        state=recovery(con,cycle)
        append_event(con,journal_event(cycle["cycle_id"],0,None,
            "initialized" if stored is None else "legacy_adopted",
            {"baseline_sha256":digest(expected),"uncertainties":{r["step_id"]:r for r in state["uncertainties"]}},now))
    return recovery(con,cycle)

def uncertainty_receipt(base):
    return seal({"schema":SCHEMA,"cycle_id":base["cycle_id"],"step_id":base["step_id"],
        "revision_sha256":base["revision_sha256"],"baseline_sha256":base["checkpoint_sha256"],
        "status":"uncertain","operator_uncertainty_reported":True,"execution_confirmed":False,
        "postcondition_verified":False,"retry_allowed":False,"execution_allowed":False,"grants_authority":False})

def report_uncertain(con,cycle,step_id,now):
    """Record an operator's uncertainty report, never a claim of actual dispatch."""
    con.execute("SAVEPOINT checkpoint_uncertainty")
    try:
        result=_report_uncertain(con,cycle,step_id,now)
    except BaseException:
        con.execute("ROLLBACK TO checkpoint_uncertainty")
        con.execute("RELEASE checkpoint_uncertainty")
        raise
    con.execute("RELEASE checkpoint_uncertainty")
    return result

def _report_uncertain(con,cycle,step_id,now):
    from services.fabric.msc_plan_timing import instant
    rows=load(con,cycle)
    matches=[r for r in rows or [] if r["step_id"]==step_id]
    if len(matches)!=1:
        raise ValueError("plan_checkpoint_unavailable")
    state=journal(con,cycle,rows)
    if state is None:
        initialize(con,cycle,now)
        state=journal(con,cycle,rows)
    if instant(now.isoformat())<state["last_recorded_at"]:
        raise ValueError("checkpoint_journal_clock_regressed")
    base=matches[0]
    receipt=uncertainty_receipt(base)
    row=con.execute("SELECT receipt_json FROM cognitive_checkpoint_uncertainties WHERE cycle_id=? AND step_id=?",
        (cycle["cycle_id"],step_id)).fetchone()
    if row:
        if verify(json.loads(row[0]))!=receipt:
            raise ValueError("plan_checkpoint_uncertainty_mismatch")
    else:
        con.execute("INSERT INTO cognitive_checkpoint_uncertainties VALUES(?,?,?,?)",
            (cycle["cycle_id"],step_id,json.dumps(receipt,sort_keys=True),now.isoformat()))
        append_event(con,journal_event(cycle["cycle_id"],state["event_count"],state["last_event_sha256"],"uncertainty_reported",receipt,now))
    if load(con,cycle)!=rows:
        raise ValueError("checkpoint_uncertainty_baseline_changed")
    saved=journal(con,cycle,rows)
    if saved is None or saved["event_count"]!=state["event_count"]+(0 if row else 1):
        raise ValueError("checkpoint_uncertainty_journal_changed")
    persisted=con.execute("SELECT receipt_json FROM cognitive_checkpoint_uncertainties WHERE cycle_id=? AND step_id=?",(cycle["cycle_id"],step_id)).fetchone()
    if persisted is None or verify(json.loads(persisted[0]))!=receipt:
        raise ValueError("checkpoint_uncertainty_receipt_changed")
    return receipt

def recovery(con,cycle):
    rows=load(con,cycle)
    if rows is None:
        raise ValueError("plan_checkpoint_unavailable")
    base={r["step_id"]:r for r in rows}
    held={}
    for key,raw in con.execute("SELECT step_id,receipt_json FROM cognitive_checkpoint_uncertainties WHERE cycle_id=? LIMIT 33",(cycle["cycle_id"],)):
        receipt=verify(json.loads(raw))
        if key not in base or key in held or receipt!=uncertainty_receipt(base[key]):
            raise ValueError("plan_checkpoint_uncertainty_mismatch")
        held[key]=receipt
    # A retained native divergence must never lose its uncertainty fence.
    # Older isolated fixtures may not install the divergence table.
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cognitive_effect_divergences'").fetchone():
        reports=con.execute("SELECT step_id,revision_sha256,observation_sha256,receipt_json FROM cognitive_effect_divergences WHERE cycle_id=? LIMIT 129",(cycle["cycle_id"],)).fetchall()
        if len(reports)>128:
            raise ValueError("checkpoint_divergence_inventory_budget")
        for key,revision,pin,raw in reports:
            r=json.loads(raw)
            if (key not in base or revision!=base[key]["revision_sha256"] or r.get("cycle_id")!=cycle["cycle_id"]
                or r.get("step_id")!=key or r.get("revision_sha256")!=revision or r.get("checkpoint_sha256")!=base[key]["checkpoint_sha256"]
                or r.get("observation_sha256")!=pin or pin!=digest({k:v for k,v in r.items() if k!="observation_sha256"})
                or r.get("execution_allowed") is not False or r.get("postcondition_verified") is not False
                or r.get("status") not in ("unknown","diverged","matched_projection_only")):
                raise ValueError("checkpoint_divergence_binding_changed")
            from services.fabric.msc_effect_divergence import verify_observation
            verify_observation(cycle,base[key],r)
            if r["status"]!="matched_projection_only" and key not in held:
                raise ValueError("checkpoint_divergence_uncertainty_missing")
    affected=set(held)
    for row in rows:
        if affected.intersection(row["depends_on"]):
            affected.add(row["step_id"])
    isolation=isolate_failures(cycle,[held[key] for key in sorted(held)])
    completion=aggregate_completion(cycle["evidence"],uncertainties=held) if "completion_aggregation" in cycle["evidence"] else None
    return {"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"revision_sha256":rows[0]["revision_sha256"],
        **({"completion_aggregation":completion} if completion is not None else {}),
        "branch_failure_isolation":isolation,
        "checkpoints":rows,"uncertainties":[held[key] for key in sorted(held)],
        "reconciliation_held_steps":sorted(affected),"verified_completed_steps":[],
        "resume_step":None,"native_reconciliation_adapter_available":False,
        "automatic_retry_allowed":False,"execution_allowed":False,"grants_authority":False}

def reconciliation_model(intent_persisted,independent_result):
    """Pure model for a crash after intent; never a native reconciliation receipt."""
    if type(intent_persisted) is not bool or independent_result not in ("applied","not_applied","unknown"):
        raise ValueError("invalid_checkpoint_model")
    if not intent_persisted:
        state="not_dispatched" if independent_result=="unknown" else "inconsistent"
    elif independent_result=="applied":
        state="model_effect_confirmed"
    elif independent_result=="not_applied":
        state="model_no_effect_confirmed"
    else:
        state="uncertain"
    return {"model_state":state,"native_effect_verified":False,"retry_allowed":False,"execution_allowed":False}
