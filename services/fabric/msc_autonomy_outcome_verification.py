"""PR37-184: typed durable local postconditions; never infer actual task success."""
from services.fabric.msc_autonomy_atomic import atomic
import json
from services.fabric import msc_autonomy_review_leases as leases
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_attempts as attempts
from services.fabric import msc_autonomy_conflict_locks as conflicts
from services.fabric import msc_autonomy_dispatch_uncertainty as uncertainty
from services.fabric import msc_autonomy_preauthorized_recovery as recovery
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry,ID,unique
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
    recovery.validate_budget_history(con)
    if current<expiry(task["changed_at"]):
        raise PermissionError("autonomy_outcome_clock_regressed")
    rows=con.execute("SELECT attempt_id FROM cognitive_autonomy_attempts WHERE task_id=? ORDER BY generation LIMIT ?",(tid,attempts.MAX_ATTEMPTS+1)).fetchall()
    if len(rows)>attempts.MAX_ATTEMPTS:
        raise ValueError("autonomy_outcome_attempt_limit")
    evidence=[];pending=False;reviewed=False;classified_uncertain=False;permanent_failure=False
    for (aid,) in rows:
        pair=attempts.load(con,aid)
        if pair is None:
            raise ValueError("autonomy_outcome_attempt_missing")
        start,ack=pair["start"],pair["ack"]
        if current<expiry(start["recorded_at"]) or (ack and current<expiry(ack["recorded_at"])):
            raise PermissionError("autonomy_outcome_clock_regressed")
        pending|=ack is None
        reviewed|=ack is not None and ack["reason"]=="review_recorded"
        classification=None
        if ack and ack["reason"]=="local_failure_classified":
            from services.fabric import msc_autonomy_retry_classification as retry
            classification=retry.load(con,start,ack)
            classified_uncertain|=classification["disposition"]=="RECONCILE"
            permanent_failure|=classification["disposition"]=="PERMANENT_HOLD"
        if ack and ack["reason"] in ("dispatch_uncertain","lease_expired"):
            classified_uncertain=True
        evidence.append([aid,start["receipt_sha256"],ack["receipt_sha256"] if ack else None,
            classification["receipt_sha256"] if classification else None])
    hold=uncertainty.load(con,tid)
    lock=conflicts.load(con,tid)
    reasons={tasks.verify(raw,"event_sha256")["reason"]
        for (raw,) in con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? ORDER BY revision",(tid,))}
    retained_uncertainty="dispatch_uncertain" in reasons
    permanent_failure|="retry_classification_hold" in reasons
    if "preauthorized_recovery_hold" in reasons:
        recovery.validate_budget_history(con)
    proofs=inventory(con,tid,current)
    reason=("uncertain_effect" if hold or retained_uncertainty or classified_uncertain else "attempt_pending" if pending else
        "permanent_failure_hold" if permanent_failure else
        "terminal_without_verified_success" if task["state"] in tasks.TERMINAL else
        "deadline_elapsed" if current>=expiry(task["expires_at"]) else
        "review_ack_is_not_outcome" if reviewed else "native_outcome_verifier_unavailable")
    material={"schema":SCHEMA,"task_id":tid,"task_revision":task["revision"],"task_sha256":task["task_sha256"],
        "state":task["state"],"status":reason,"attempt_evidence_sha256":digest(evidence),
        "hold_sha256":hold["receipt_sha256"] if hold else None,"lock_sha256":lock["lock_sha256"] if lock else None,
        "task_success_verified":False,"external_effect_verified":False,"verified_task_noop":False,
        "transport_status_used_as_proof":False,"execution_allowed":False,"grants_authority":False,
        "retained_uncertainty":retained_uncertainty,"classified_uncertainty":classified_uncertain,
        "permanent_failure_hold":permanent_failure,"local_proofs":proofs}
    return {**material,"assessment_sha256":digest(material)}

def recovery_evidence(con,task,rec):
    """Independently corroborate the local recovery using native lifecycle and lease rows."""
    tid=task["task_id"]
    prior=tasks.at_revision(con,tid,rec["prior_revision"])
    result=tasks.at_revision(con,tid,rec["result_revision"])
    at=expiry(rec["recorded_at"])
    if (prior["state"]!="RESERVED" or result["state"]!="HELD"
        or result["reason"]!="preauthorized_recovery_hold"
        or prior["task_sha256"]!=rec["prior_task_sha256"]
        or result["task_sha256"]!=rec["result_task_sha256"]
        or prior["last_event_sha256"]!=rec["prior_event_sha256"]
        or result["last_event_sha256"]!=rec["result_event_sha256"]
        or not expiry(prior["changed_at"])<=at<expiry(task["expires_at"])
        or expiry(result["changed_at"])!=at):
        raise ValueError("autonomy_outcome_native_transition_invalid")
    lease=leases.load(con,tid)
    if lease is None or lease["generation"]<rec["generation"]:
        raise ValueError("autonomy_outcome_native_lease_missing")
    exact=lease["generation"]==rec["generation"]
    if exact:
        if ((lease["lease_sha256"],lease["task_revision"],lease["task_sha256"])!=
            (rec["lease_sha256"],prior["revision"],prior["task_sha256"])
            or expiry(lease["expires_at"])>at):
            raise ValueError("autonomy_outcome_native_lease_changed")
    elif lease["task_revision"]<=result["revision"]:
        raise ValueError("autonomy_outcome_native_lease_order_invalid")
    if attempts.load(con,attempts.identity(tid,rec["generation"])) is not None:
        raise ValueError("autonomy_outcome_native_attempt_present")
    return exact

def current_hold(con,task,rec):
    if ((task["revision"],task["task_sha256"],task["state"])!=(rec["result_revision"],rec["result_task_sha256"],"HELD")
        or conflicts.load(con,task["task_id"]) is not None or uncertainty.load(con,task["task_id"]) is not None):
        return False
    for (raw,) in con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=?",(task["task_id"],)):
        if tasks.verify(raw,"event_sha256")["reason"] in ("dispatch_uncertain","retry_classification_hold"):
            return False
    rows=con.execute("SELECT attempt_id FROM cognitive_autonomy_attempts WHERE task_id=? LIMIT ?",(task["task_id"],attempts.MAX_ATTEMPTS+1)).fetchall()
    if len(rows)>attempts.MAX_ATTEMPTS:
        raise ValueError("autonomy_outcome_attempt_limit")
    for (aid,) in rows:
        pair=attempts.load(con,aid)
        if pair is None or pair["ack"] is None or pair["ack"]["reason"] in ("dispatch_uncertain","lease_expired"):
            return False
    return True

def backing(con,grant_id,kind):
    if type(kind) is not str or kind not in KINDS or type(grant_id) is not str or not ID.fullmatch(grant_id):
        raise ValueError("autonomy_outcome_proof_kind_invalid")
    r=recovery.load(con,grant_id)
    if r is None or r.get("local_hold_verified") is not True:
        raise PermissionError("autonomy_outcome_recovery_missing")
    task=tasks.load(con,r["task_id"])
    recovery_evidence(con,task,r)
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
    tid,gid,kind,raw=row
    if len(raw)>65536:
        raise ValueError("autonomy_outcome_proof_limit")
    r=json.loads(raw,object_pairs_hook=unique)
    expected,task,rec=backing(con,gid,kind)
    if (tid!=task["task_id"] or pid!=digest([SCHEMA,gid,kind]) or type(r) is not dict
        or r.get("proof_id")!=pid or r.get("proof_sha256")!=digest({k:v for k,v in r.items() if k!="proof_sha256"})
        or {k:v for k,v in r.items() if k not in ("proof_id","verified_at","proof_sha256")}!=expected
        or expiry(r["verified_at"])<expiry(rec["recorded_at"])):
        raise ValueError("autonomy_outcome_proof_invalid")
    if kind=="local_hold_noop":
        successor=con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? AND revision=?",(tid,rec["result_revision"]+1)).fetchone()
        if successor and expiry(r["verified_at"])>expiry(tasks.verify(successor[0],"event_sha256")["changed_at"]):
            raise ValueError("autonomy_outcome_noop_after_state_changed")
    # Historical proof is not permission to assume the state remains current.
    return r

def inventory(con,tid,now):
    """Read retained proofs and distinguish historical evidence from current state."""
    scheduler.tx(con);current=clock(now);task=tasks.load(con,tid)
    if current<expiry(task["changed_at"]):
        raise PermissionError("autonomy_outcome_clock_regressed")
    rows=con.execute("SELECT proof_id FROM cognitive_autonomy_outcome_proofs WHERE task_id=? ORDER BY proof_id LIMIT ?",(tid,MAX_PROOFS+1)).fetchall()
    if len(rows)>MAX_PROOFS:
        raise ValueError("autonomy_outcome_proof_capacity")
    items=[]
    for (pid,) in rows:
        proof=load(con,pid)
        if proof is None or current<expiry(proof["verified_at"]):
            raise PermissionError("autonomy_outcome_clock_regressed")
        rec=recovery.load(con,proof["grant_id"])
        exact=recovery_evidence(con,task,rec)
        items.append({"proof_id":pid,"proof_kind":proof["proof_kind"],"proof_sha256":proof["proof_sha256"],
            "verified_at":proof["verified_at"],"exact_lease_retained":exact,
            "current_local_hold_verified":exact and current_hold(con,task,rec),
            "task_success_verified":False,"external_effect_verified":False})
    if tasks.load(con,tid)!=task:
        raise ValueError("autonomy_outcome_inventory_task_changed")
    return items

@atomic
def verify_local(con,grant_id,kind,now):
    scheduler.tx(con);current=clock(now)
    history=recovery.validate_budget_history(con)
    material,task,rec=backing(con,grant_id,kind)
    if current<expiry(task["changed_at"]) or current<expiry(rec["recorded_at"]):
        raise PermissionError("autonomy_outcome_clock_regressed")
    exact=recovery_evidence(con,task,rec)
    if kind=="local_hold_noop" and (not exact or not current_hold(con,task,rec)):
        raise PermissionError("autonomy_outcome_noop_not_current")
    pid=digest([SCHEMA,grant_id,kind]);old=load(con,pid)
    if old:
        if current<expiry(old["verified_at"]):
            raise PermissionError("autonomy_outcome_clock_regressed")
        return old
    if not exact:
        raise PermissionError("autonomy_outcome_historical_lease_unavailable")
    if con.execute("SELECT COUNT(*) FROM cognitive_autonomy_outcome_proofs").fetchone()[0]>=MAX_PROOFS:
        raise PermissionError("autonomy_outcome_proof_capacity")
    material={**material,"proof_id":pid,"verified_at":scheduler.stamp(current)}
    r={**material,"proof_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_autonomy_outcome_proofs VALUES(?,?,?,?,?)",
        (pid,task["task_id"],grant_id,kind,json.dumps(r,sort_keys=True)))
    if recovery.validate_budget_history(con)!=history or load(con,pid)!=r or tasks.load(con,task["task_id"])!=task or recovery.load(con,grant_id)!=rec:
        raise ValueError("autonomy_outcome_proof_readback_failed")
    if kind=="local_hold_noop" and not current_hold(con,task,rec):
        raise ValueError("autonomy_outcome_noop_readback_changed")
    return r
