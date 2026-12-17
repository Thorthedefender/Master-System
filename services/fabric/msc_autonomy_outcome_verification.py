"""PR37-184: typed durable local postconditions; never infer actual task success."""
import json
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_attempts as attempts
from services.fabric import msc_autonomy_conflict_locks as conflicts
from services.fabric import msc_autonomy_dispatch_uncertainty as uncertainty
from services.fabric import msc_autonomy_preauthorized_recovery as recovery
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry,ID
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-OUTCOME-VERIFICATION-1.0"
KINDS=frozenset({"local_recovery_effect","local_hold_noop"})
MAX_PROOFS=512
DDL="""CREATE TABLE IF NOT EXISTS cognitive_autonomy_outcome_proofs(
    proof_id TEXT PRIMARY KEY,task_id TEXT NOT NULL REFERENCES cognitive_autonomy_tasks(task_id),
    grant_id TEXT NOT NULL REFERENCES cognitive_autonomy_recovery_receipts(grant_id),
    proof_kind TEXT NOT NULL,receipt_json TEXT NOT NULL,UNIQUE(grant_id,proof_kind));"""

def assess_task(con,tid,now):
    """Transport acceptance and review acknowledgments are not effect evidence."""
    scheduler.tx(con);current=clock(now);task=tasks.load(con,tid)
    if current<expiry(task["changed_at"]):
        raise PermissionError("autonomy_outcome_clock_regressed")
    rows=con.execute("SELECT attempt_id FROM cognitive_autonomy_attempts WHERE task_id=? ORDER BY generation LIMIT ?",(tid,attempts.MAX_ATTEMPTS+1)).fetchall()
    if len(rows)>attempts.MAX_ATTEMPTS:
        raise ValueError("autonomy_outcome_attempt_limit")
    evidence=[];pending=False;reviewed=False
    for (aid,) in rows:
        pair=attempts.load(con,aid)
        if pair is None:
            raise ValueError("autonomy_outcome_attempt_missing")
        start,ack=pair["start"],pair["ack"]
        if current<expiry(start["recorded_at"]) or (ack and current<expiry(ack["recorded_at"])):
            raise PermissionError("autonomy_outcome_clock_regressed")
        pending|=ack is None
        reviewed|=ack is not None and ack["reason"]=="review_recorded"
        evidence.append([aid,start["receipt_sha256"],ack["receipt_sha256"] if ack else None])
    hold=uncertainty.load(con,tid)
    lock=conflicts.load(con,tid)
    reason=("uncertain_effect" if hold else "attempt_pending" if pending else
        "terminal_without_verified_success" if task["state"] in tasks.TERMINAL else
        "deadline_elapsed" if current>=expiry(task["expires_at"]) else
        "review_ack_is_not_outcome" if reviewed else "native_outcome_verifier_unavailable")
    material={"schema":SCHEMA,"task_id":tid,"task_revision":task["revision"],"task_sha256":task["task_sha256"],
        "state":task["state"],"status":reason,"attempt_evidence_sha256":digest(evidence),
        "hold_sha256":hold["receipt_sha256"] if hold else None,"lock_sha256":lock["lock_sha256"] if lock else None,
        "task_success_verified":False,"external_effect_verified":False,"verified_task_noop":False,
        "transport_status_used_as_proof":False,"execution_allowed":False,"grants_authority":False}
    return {**material,"assessment_sha256":digest(material)}

def backing(con,grant_id,kind):
    if type(kind) is not str or kind not in KINDS or type(grant_id) is not str or not ID.fullmatch(grant_id):
        raise ValueError("autonomy_outcome_proof_kind_invalid")
    r=recovery.load(con,grant_id)
    if r is None or r.get("local_hold_verified") is not True:
        raise PermissionError("autonomy_outcome_recovery_missing")
    task=tasks.load(con,r["task_id"])
    # Local effect proof is historical; a no-op proof may only be issued
    # while the exact resulting local state still holds.
    material={"schema":SCHEMA,"proof_kind":kind,"grant_id":grant_id,"task_id":task["task_id"],
        "project":task["project"],"owner":task["owner"],"recovery_sha256":r["receipt_sha256"],
        "result_revision":r["result_revision"],"result_task_sha256":r["result_task_sha256"],
        "result_event_sha256":r["result_event_sha256"],
        "local_effect_verified":kind=="local_recovery_effect","local_noop_verified":kind=="local_hold_noop",
        "task_success_verified":False,"external_effect_verified":False,"verified_task_noop":False,
        "transport_status_used_as_proof":False,"execution_allowed":False,"grants_authority":False}
    return material,task,r

def load(con,pid):
    row=con.execute("SELECT task_id,grant_id,proof_kind,receipt_json FROM cognitive_autonomy_outcome_proofs WHERE proof_id=?",(pid,)).fetchone()
    if row is None:
        return None
    tid,gid,kind,raw=row;r=json.loads(raw)
    expected,task,rec=backing(con,gid,kind)
    if (tid!=task["task_id"] or pid!=digest([SCHEMA,gid,kind]) or type(r) is not dict
        or r.get("proof_id")!=pid or r.get("proof_sha256")!=digest({k:v for k,v in r.items() if k!="proof_sha256"})
        or {k:v for k,v in r.items() if k not in ("proof_id","verified_at","proof_sha256")}!=expected
        or expiry(r["verified_at"])<expiry(rec["recorded_at"])):
        raise ValueError("autonomy_outcome_proof_invalid")
    # Historical proof is not permission to assume the state remains current.
    return r

def verify_local(con,grant_id,kind,now):
    scheduler.tx(con);current=clock(now)
    material,task,rec=backing(con,grant_id,kind)
    if current<expiry(task["changed_at"]) or current<expiry(rec["recorded_at"]):
        raise PermissionError("autonomy_outcome_clock_regressed")
    if kind=="local_hold_noop":
        if ((task["revision"],task["task_sha256"],task["state"])!=(rec["result_revision"],rec["result_task_sha256"],"HELD")
            or conflicts.load(con,task["task_id"]) is not None or uncertainty.load(con,task["task_id"]) is not None):
            raise PermissionError("autonomy_outcome_noop_not_current")
    pid=digest([SCHEMA,grant_id,kind]);old=load(con,pid)
    if old:
        return old
    if con.execute("SELECT COUNT(*) FROM cognitive_autonomy_outcome_proofs").fetchone()[0]>=MAX_PROOFS:
        raise PermissionError("autonomy_outcome_proof_capacity")
    material={**material,"proof_id":pid,"verified_at":scheduler.stamp(current)}
    r={**material,"proof_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_autonomy_outcome_proofs VALUES(?,?,?,?,?)",
        (pid,task["task_id"],grant_id,kind,json.dumps(r,sort_keys=True)))
    return load(con,pid)
