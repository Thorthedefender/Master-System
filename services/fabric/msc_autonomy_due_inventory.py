"""PR37-157: bounded checkpointed schedule due inventory; no claim or dispatch.

A sweep freezes its cutoff and config/mode pins. The next sweep starts at
the beginning, so rows moved behind the cursor cannot be permanently missed.
Selection and nomination are separate; nomination must revalidate its pin.
"""
import json
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_approval import expiry,HEX
from services.fabric.msc_autonomy_modes import clock,status
from services.fabric.msc_autonomy_allowlist import ALLOW
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric import msc_autonomy_missed_runs as missed_runs
from services.fabric import msc_autonomy_maintenance_windows as windows

SCHEMA="MSC-AUTONOMY-DUE-INVENTORY-1.0"
MAX_PAGE=8
DDL="""CREATE TABLE IF NOT EXISTS cognitive_autonomy_due_checkpoint(
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    revision INTEGER NOT NULL,receipt_json TEXT NOT NULL);"""

def load(con):
    row=con.execute("SELECT revision,receipt_json FROM cognitive_autonomy_due_checkpoint WHERE singleton=1").fetchone()
    if row is None:
        return None
    r=json.loads(row[1])
    if (type(r) is not dict or r.get("schema")!=SCHEMA or r.get("revision")!=row[0]
        or r.get("checkpoint_sha256")!=digest({k:v for k,v in r.items() if k!="checkpoint_sha256"})
        or r.get("execution_allowed") is not False or r.get("grants_authority") is not False):
        raise ValueError("due_inventory_checkpoint_invalid")
    if (type(r["revision"]) is not int or r["revision"]<1 or type(r["sweep"]) is not int
        or r["sweep"]<1 or type(r["complete"]) is not bool):
        raise ValueError("due_inventory_checkpoint_invalid")
    cutoff=expiry(r["cutoff"]); observed=expiry(r["observed_at"])
    if observed<cutoff:
        raise ValueError("due_inventory_clock_invalid")
    cursor=r["cursor"]
    if cursor is not None:
        if (type(cursor) is not list or len(cursor)!=2 or type(cursor[1]) is not str
            or expiry(cursor[0])>cutoff):
            raise ValueError("due_inventory_cursor_invalid")
    return r

def page(con,expected_revision,now,*,limit=MAX_PAGE,environ=None,check_retry=False):
    scheduler.tx(con)
    from services.fabric import msc_autonomy_pause as admission
    admission.require_open(con)
    if type(limit) is not int or not 1<=limit<=MAX_PAGE or type(expected_revision) is not int or expected_revision<0:
        raise ValueError("due_inventory_request_invalid")
    current=clock(now)
    old=load(con)
    revision=old["revision"] if old else 0
    if revision!=expected_revision:
        raise PermissionError("due_inventory_revision_changed")
    cfg=scheduler.config(con)
    desired=scheduler.policy(environ)
    if not cfg["revision"] or cfg.get("policy_sha256")!=digest(desired):
        raise PermissionError("scheduler_config_stale")
    mode=status(con,environ=environ,now=current)
    if mode["effective_mode"]=="OFF":
        raise PermissionError("scheduler_mode_denied")
    if old and current<expiry(old["observed_at"]):
        raise PermissionError("due_inventory_clock_regressed")
    pins={"config_sha256":cfg["config_sha256"],"config_revision":cfg["revision"],
          "mode_sha256":mode["mode_sha256"],"mode":mode["effective_mode"]}
    reset=old is None or old["complete"] or any(old[k]!=v for k,v in pins.items())
    cutoff=scheduler.stamp(current) if reset else old["cutoff"]
    cursor=None if reset else old["cursor"]
    sweep=(old["sweep"]+1 if old else 1) if reset else old["sweep"]
    # A bounded indexed range, not an OFFSET or full-table due scan.
    if cursor is None:
        rows=con.execute("""SELECT next_due,schedule_id FROM cognitive_autonomy_schedules
            WHERE next_due<=? ORDER BY next_due,schedule_id LIMIT ?""",(cutoff,limit+1)).fetchall()
    else:
        rows=con.execute("""SELECT next_due,schedule_id FROM cognitive_autonomy_schedules
            WHERE (next_due,schedule_id)>(?,?) AND next_due<=?
            ORDER BY next_due,schedule_id LIMIT ?""",(*cursor,cutoff,limit+1)).fetchall()
    items=[]
    for due,sid in rows[:limit]:
        prior=scheduler.schedule_row(con,sid)
        if prior is None:
            raise ValueError("due_inventory_schedule_missing")
        r,_=prior; definition=r["definition"]
        if r["next_due"]!=due or r["config_revision"]!=cfg["revision"] or r["config_sha256"]!=cfg["config_sha256"]:
            raise ValueError("due_inventory_schedule_binding_invalid")
        if definition not in desired or not definition["enabled"] or definition["action"] not in ALLOW[mode["effective_mode"]]:
            continue
        if expiry(r["changed_at"])>current:
            raise PermissionError("scheduler_clock_regressed")
        window=windows.assess(definition,current)
        if not window["allowed"]:
            continue
        if definition.get("idle_only") is True:
            from services.fabric import msc_autonomy_idle_catalog as idle
            try:
                idle.require_idle(con,definition,current,environ=environ)
            except PermissionError:
                continue
        timing=None
        if check_retry:
            from services.fabric import msc_autonomy_retry_backoff as backoff
            try:
                timing=backoff.require_admission(con,sid,current)
            except PermissionError as exc:
                if str(exc) not in ("autonomy_retry_budget_exhausted","autonomy_retry_backoff_active","autonomy_dispatch_reconciliation_required","autonomy_attempt_reconciliation_required","autonomy_retry_classification_hold"):
                    raise
                continue
        items.append({**({"retry_timing":timing} if check_retry else {}),"maintenance_window":window,"schedule_id":sid,"next_due":due,"schedule_sha256":r["schedule_sha256"],
                      "owner":definition["owner"],"action":definition["action"],
                      "config_revision":cfg["revision"],"claim_allowed":False,
                      "missed_run_preview":missed_runs.assess(definition,due,current)})
    complete=len(rows)<=limit
    new_cursor=list(rows[min(limit,len(rows))-1]) if rows else cursor
    checkpoint={"schema":SCHEMA,"revision":revision+1,"sweep":sweep,**pins,
        "cutoff":cutoff,"observed_at":scheduler.stamp(current),"cursor":new_cursor,"complete":complete,
        "previous_sha256":old["checkpoint_sha256"] if old else None,
        "page_sha256":digest(items),"examined_count":min(limit,len(rows)),
        "execution_allowed":False,"grants_authority":False}
    checkpoint["checkpoint_sha256"]=digest(checkpoint)
    raw=json.dumps(checkpoint,sort_keys=True)
    if old is None:
        con.execute("INSERT INTO cognitive_autonomy_due_checkpoint VALUES(1,?,?)",(revision+1,raw))
    elif con.execute("UPDATE cognitive_autonomy_due_checkpoint SET revision=?,receipt_json=? WHERE singleton=1 AND revision=? AND receipt_json=?",
        (revision+1,raw,revision,json.dumps(old,sort_keys=True))).rowcount!=1:
        raise PermissionError("due_inventory_revision_changed")
    return {"checkpoint":checkpoint,"items":items,"selection_only":True,"execution_allowed":False}
