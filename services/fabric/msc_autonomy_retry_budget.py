"""PR37-165: independent, chained, schedule-scoped retry debit journal."""
from services.fabric.msc_autonomy_atomic import atomic
import json
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-RETRY-BUDGET-1.0"
LIMIT=4
FIELDS=frozenset({"schema","scope","ordinal","attempt_id","classification_sha256","task_id","generation","config_sha256","mode_sha256","task_expires_at","recorded_at","previous_sha256","limit","remaining","execution_allowed","grants_authority","debit_sha256"})

def scope(con,sid):
    row=scheduler.schedule_row(con,sid)
    if row is None:
        raise PermissionError("autonomy_retry_unknown_schedule")
    d=row[0]["definition"]
    return {"schedule_id":sid,"owner":d["owner"],"project":d["project"],"action":d["action"]}

def validate(con,sid,classifications,now):
    return _validate(con,sid,classifications,now)

def _validate(con,sid,classifications,now,*,pending_attempt_id=None):
    scheduler.tx(con);current=clock(now);binding=scope(con,sid)
    if type(classifications) is not list or len(classifications)>LIMIT:
        raise ValueError("autonomy_retry_budget_history_mismatch")
    expected={r["attempt_id"]:r for r in classifications}
    # Independently enumerate retained transient acknowledgments. A caller
    # cannot hide an acknowledged failure by supplying an empty list.
    from services.fabric import msc_autonomy_attempts as attempts
    from services.fabric import msc_autonomy_retry_classification as retry
    candidates=con.execute("""SELECT a.attempt_id FROM cognitive_autonomy_attempts a
        LEFT JOIN cognitive_autonomy_tasks t ON t.task_id=a.task_id
        LEFT JOIN cognitive_autonomy_retry_classifications c ON a.attempt_id=c.attempt_id
        LEFT JOIN cognitive_autonomy_attempt_acks k ON a.attempt_id=k.attempt_id
        WHERE (a.schedule_id=? OR t.schedule_id=?) AND (c.attempt_id IS NOT NULL OR
            CASE WHEN json_valid(k.receipt_json) THEN json_extract(k.receipt_json,'$.reason')='local_failure_classified' ELSE k.attempt_id IS NOT NULL END)
        ORDER BY a.attempt_id LIMIT ?""",(sid,sid,tasks.MAX_TASKS*attempts.MAX_ATTEMPTS+1)).fetchall()
    if len(candidates)>tasks.MAX_TASKS*attempts.MAX_ATTEMPTS:
        raise ValueError("autonomy_retry_budget_history_mismatch")
    retained={}
    for (aid,) in candidates:
        pair=attempts.load(con,aid)
        if pair is None or pair["start"]["schedule_id"]!=sid or pair["ack"] is None or pair["ack"]["reason"]!="local_failure_classified":
            raise ValueError("autonomy_retry_budget_classification_unacknowledged")
        failure=retry.load(con,pair["start"],pair["ack"])
        if failure["disposition"]=="LOCAL_TRANSIENT":
            retained[aid]=failure
    if pending_attempt_id is not None:
        if pending_attempt_id not in retained:
            raise ValueError("autonomy_retry_budget_pending_failure_missing")
        retained.pop(pending_attempt_id)
    if retained!=expected:
        raise ValueError("autonomy_retry_budget_history_mismatch")
    rows=con.execute("SELECT ordinal,attempt_id,receipt_json FROM cognitive_autonomy_retry_debits WHERE schedule_id=? ORDER BY ordinal LIMIT ?",(sid,LIMIT+1)).fetchall()
    if len(rows)>LIMIT or len(expected)!=len(classifications) or len(rows)!=len(expected):
        raise ValueError("autonomy_retry_budget_history_mismatch")
    prior=digest([SCHEMA,binding]);at=None;ordered=[]
    for i,(ordinal,aid,raw) in enumerate(rows,1):
        r=json.loads(raw);failure=expected.pop(aid,None)
        if failure is None or type(r) is not dict or set(r)!=FIELDS:
            raise ValueError("autonomy_retry_debit_missing_failure")
        task=tasks.load(con,failure["task_id"])
        if ({k:task[k] for k in binding}!=binding or failure["disposition"]!="LOCAL_TRANSIENT"
            or r.get("schema")!=SCHEMA or r.get("scope")!=binding
            or any(type(r.get(k)) is not int for k in ("ordinal","generation","limit","remaining"))
            or (ordinal,r.get("ordinal"),r.get("attempt_id"))!=(i,i,aid)
            or r.get("classification_sha256")!=failure["receipt_sha256"]
            or r.get("task_id")!=task["task_id"] or r.get("generation")!=failure["generation"]
            or r.get("mode_sha256")!=task["mode_sha256"] or r.get("config_sha256")!=task["config_sha256"]
            or r.get("task_expires_at")!=task["expires_at"] or r.get("recorded_at")!=failure["recorded_at"]
            or r.get("previous_sha256")!=prior or r.get("limit")!=LIMIT
            or r.get("remaining")!=LIMIT-i or r.get("execution_allowed") is not False
            or r.get("grants_authority") is not False
            or r.get("debit_sha256")!=digest({k:v for k,v in r.items() if k!="debit_sha256"})):
            raise ValueError("autonomy_retry_debit_invalid")
        changed=expiry(r["recorded_at"])
        if changed>current or (at is not None and changed<at):
            raise PermissionError("autonomy_retry_debit_clock_regressed")
        prior=r["debit_sha256"];at=changed;ordered.append(aid)
    return {"used":len(rows),"remaining":LIMIT-len(rows),"head_sha256":prior,
            "last_recorded_at":scheduler.stamp(at) if at else None,"ordered_attempt_ids":ordered}

@atomic
def debit(con,classification,now):
    scheduler.tx(con);current=clock(now)
    if classification["disposition"]!="LOCAL_TRANSIENT":
        raise ValueError("autonomy_retry_debit_nontransient")
    sid=classification["schedule_id"];aid=classification["attempt_id"]
    rows=tasks.require_no_pending_attempt(con,sid)
    matches=[r for r in rows if r["attempt_id"]==aid]
    if matches!=[classification]:
        raise ValueError("autonomy_retry_debit_classification_invalid")
    existing=con.execute("SELECT 1 FROM cognitive_autonomy_retry_debits WHERE attempt_id=?",(aid,)).fetchone()
    if existing:
        return validate(con,sid,rows,current)
    old=_validate(con,sid,[r for r in rows if r["attempt_id"]!=aid],current,pending_attempt_id=aid)
    if not old["remaining"]:
        raise PermissionError("autonomy_retry_budget_exhausted")
    if old["last_recorded_at"] and current<expiry(old["last_recorded_at"]):
        raise PermissionError("autonomy_retry_debit_clock_regressed")
    task=tasks.load(con,classification["task_id"]);binding=scope(con,sid)
    if {k:task[k] for k in binding}!=binding or expiry(classification["recorded_at"])!=current:
        raise ValueError("autonomy_retry_debit_scope_invalid")
    material={"schema":SCHEMA,"scope":binding,"ordinal":old["used"]+1,"attempt_id":aid,
        "classification_sha256":classification["receipt_sha256"],"task_id":task["task_id"],
        "generation":classification["generation"],"config_sha256":task["config_sha256"],
        "mode_sha256":task["mode_sha256"],"task_expires_at":task["expires_at"],
        "recorded_at":classification["recorded_at"],"previous_sha256":old["head_sha256"],
        "limit":LIMIT,"remaining":old["remaining"]-1,"execution_allowed":False,"grants_authority":False}
    r={**material,"debit_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_autonomy_retry_debits VALUES(?,?,?,?)",(sid,r["ordinal"],aid,json.dumps(r,sort_keys=True)))
    saved=validate(con,sid,rows,current)
    if tasks.load(con,task["task_id"])!=task:
        raise ValueError("autonomy_retry_debit_task_changed")
    if saved["head_sha256"]!=r["debit_sha256"] or saved["used"]!=r["ordinal"] or saved["remaining"]!=r["remaining"]:
        raise ValueError("autonomy_retry_debit_readback")
    return saved
