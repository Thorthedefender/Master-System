"""PR37-124: durable, dependency-indexed review queue; never resumes dispatch."""
import json
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_decision_validity import verify_cycle_validity, current
from services.fabric.msc_plan_timing import instant

SCHEMA="MSC-DEFERRED-DECISION-1.0"
MAX_WAITING=128
MAX_SWEEP=50
DDL="""
CREATE TABLE IF NOT EXISTS cognitive_deferred_decisions(
    cycle_id TEXT PRIMARY KEY REFERENCES cognitive_cycles(cycle_id),
    revision_sha256 TEXT NOT NULL, scope_sha256 TEXT NOT NULL,
    objective_sha256 TEXT NOT NULL, expires_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('waiting','expired','review_requested','superseded')),
    receipt_json TEXT NOT NULL, wake_json TEXT,
    created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_deferred_expiry ON cognitive_deferred_decisions(status,expires_at,cycle_id);
CREATE TABLE IF NOT EXISTS cognitive_deferred_dependencies(
    cycle_id TEXT NOT NULL REFERENCES cognitive_deferred_decisions(cycle_id),
    dependency_sha256 TEXT NOT NULL, projection_sha256 TEXT NOT NULL,
    PRIMARY KEY(cycle_id,dependency_sha256));
CREATE INDEX IF NOT EXISTS idx_deferred_dependency ON cognitive_deferred_dependencies(dependency_sha256,cycle_id);
CREATE TABLE IF NOT EXISTS cognitive_deferred_native_wake_events(
 new_cycle_id TEXT NOT NULL REFERENCES cognitive_cycles(cycle_id),
 after_cycle_id TEXT NOT NULL, review_receipt_sha256 TEXT NOT NULL,
 event_json TEXT NOT NULL,created_at TEXT NOT NULL,
 PRIMARY KEY(new_cycle_id,after_cycle_id));
"""

def dependencies(cycle):
    source=cycle["evidence"]["source_dependencies"]
    rows=source["dependencies"]
    if type(rows) is not list or len(rows)>30:
        raise ValueError("deferred_dependency_budget")
    result={}
    for row in rows:
        key=digest([row["lane"],row["reference"]])
        if key in result:
            raise ValueError("deferred_dependency_duplicate")
        result[key]=row["projection_sha256"]
    for name in ("world_revision","rule_revision"):
        if source.get(name) is not None:
            result[digest(["native_revision",name])]=digest(source[name])
    return result

def expire(con,now,limit=MAX_SWEEP):
    if type(limit) is not int or not 1<=limit<=MAX_SWEEP or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("invalid_deferred_expiry_sweep")
    # All stored timestamps are normalized UTC ISO with fixed microsecond width.
    from datetime import timezone
    stamp=now.astimezone(timezone.utc).isoformat(timespec="microseconds")
    rows=con.execute("SELECT cycle_id,expires_at,receipt_json FROM cognitive_deferred_decisions WHERE status='waiting' AND expires_at<=? ORDER BY expires_at,cycle_id LIMIT ?",(stamp,limit)).fetchall()
    con.execute("SAVEPOINT deferred_expiry")
    try:
        for cid,expires,raw in rows:
            receipt=json.loads(raw)
            if (receipt.get("cycle_id")!=cid or receipt.get("expires_at")!=expires
                or receipt.get("receipt_sha256")!=digest({k:v for k,v in receipt.items() if k!="receipt_sha256"})):
                raise ValueError("deferred_expiry_binding_changed")
            verify_dependency_index(con,receipt)
            if con.execute("UPDATE cognitive_deferred_decisions SET status='expired' WHERE cycle_id=? AND status='waiting'",(cid,)).rowcount!=1:
                raise ValueError("deferred_expiry_conflict")
    except BaseException:
        con.execute("ROLLBACK TO deferred_expiry")
        con.execute("RELEASE deferred_expiry")
        raise
    con.execute("RELEASE deferred_expiry")
    return len(rows)

def enqueue(con,cycle,review,now):
    if not con.in_transaction:
        raise RuntimeError("deferred_enqueue_transaction_required")
    con.execute("SAVEPOINT deferred_enqueue")
    try:
        result=_enqueue(con,cycle,review,now)
    except BaseException:
        con.execute("ROLLBACK TO deferred_enqueue")
        con.execute("RELEASE deferred_enqueue")
        raise
    con.execute("RELEASE deferred_enqueue")
    return result

def _enqueue(con,cycle,review,now):
    revision=verify_cycle_plan_revision(cycle)
    validity=verify_cycle_validity(cycle)
    if not current(validity,now)["within_window"] or cycle["evidence"]["decision_outcome"]["outcome"]!="deferred":
        raise PermissionError("deferred_candidate_not_eligible")
    if (review["cycle_id"]!=cycle["cycle_id"] or review["revision_sha256"]!=revision["revision_sha256"]
        or review["operator_review_attested"] is not True or review["execution_approval"] is not False):
        raise PermissionError("deferred_review_binding_denied")
    if con.execute("SELECT 1 FROM cognitive_plan_supersessions WHERE previous_cycle_id=?",(cycle["cycle_id"],)).fetchone():
        raise PermissionError("deferred_revision_superseded")
    deps=dependencies(cycle)
    if not deps:
        raise ValueError("deferred_dependency_missing")
    receipt={"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"revision_sha256":revision["revision_sha256"],
        "scope_sha256":revision["scope_sha256"],"objective_sha256":revision["objective_sha256"],
        "expires_at":instant(validity["expires_at"]).isoformat(timespec="microseconds"),
        "dependency_index_sha256":digest(deps),"dependency_count":len(deps),
        "review_receipt_sha256":review["receipt_sha256"],"automatic_retry_allowed":False,
        "execution_allowed":False,"grants_authority":False}
    receipt["receipt_sha256"]=digest(receipt)
    expire(con,now)
    existing=con.execute("SELECT receipt_json,status,revision_sha256,scope_sha256,objective_sha256,expires_at,wake_json FROM cognitive_deferred_decisions WHERE cycle_id=?",(cycle["cycle_id"],)).fetchone()
    if existing:
        verify_dependency_index(con,receipt)
        if (json.loads(existing[0])!=receipt or existing[2:6]!=(receipt["revision_sha256"],receipt["scope_sha256"],receipt["objective_sha256"],receipt["expires_at"])
            or (existing[1]=="waiting" and existing[6] is not None)):
            raise PermissionError("deferred_candidate_binding_changed")
        return {"receipt":receipt,"status":existing[1],"created":False}
    count=con.execute("SELECT COUNT(*) FROM cognitive_deferred_decisions WHERE status='waiting'").fetchone()[0]
    if count>=MAX_WAITING:
        raise ValueError("deferred_queue_capacity")
    con.execute("INSERT INTO cognitive_deferred_decisions VALUES(?,?,?,?,?,'waiting',?,NULL,?)",
        (receipt["cycle_id"],receipt["revision_sha256"],receipt["scope_sha256"],receipt["objective_sha256"],
         receipt["expires_at"],json.dumps(receipt,sort_keys=True),now.isoformat()))
    con.executemany("INSERT INTO cognitive_deferred_dependencies VALUES(?,?,?)",
        [(receipt["cycle_id"],key,value) for key,value in sorted(deps.items())])
    saved=con.execute("SELECT revision_sha256,scope_sha256,objective_sha256,expires_at,status,receipt_json,wake_json FROM cognitive_deferred_decisions WHERE cycle_id=?",(receipt["cycle_id"],)).fetchone()
    if saved is None or saved[:5]!=(receipt["revision_sha256"],receipt["scope_sha256"],receipt["objective_sha256"],receipt["expires_at"],"waiting") or json.loads(saved[5])!=receipt or saved[6] is not None:
        raise ValueError("deferred_enqueue_postcondition")
    verify_dependency_index(con,receipt)
    return {"receipt":receipt,"status":"waiting","created":True}

def verify_dependency_index(con,receipt):
    rows=con.execute("SELECT dependency_sha256,projection_sha256 FROM cognitive_deferred_dependencies WHERE cycle_id=? LIMIT 33",(receipt["cycle_id"],)).fetchall()
    index=dict(rows)
    if len(rows)!=len(index) or len(index)!=receipt["dependency_count"] or digest(index)!=receipt["dependency_index_sha256"]:
        raise ValueError("deferred_dependency_index_mismatch")
    return index

def wake(con,old_id,new_cycle,review,now):
    if not con.in_transaction:
        raise RuntimeError("deferred_wake_transaction_required")
    con.execute("SAVEPOINT deferred_wake")
    try:
        result=_wake(con,old_id,new_cycle,review,now)
    except BaseException:
        con.execute("ROLLBACK TO deferred_wake")
        con.execute("RELEASE deferred_wake")
        raise
    con.execute("RELEASE deferred_wake")
    return result

def _wake(con,old_id,new_cycle,review,now):
    """Caller must verify new stored cycle, current review grant and live sources
    inside the cooperative writer fence. Request only a fresh review, not execution.
    """
    if not con.in_transaction:
        raise RuntimeError("deferred_wake_transaction_required")
    row=con.execute("SELECT revision_sha256,scope_sha256,objective_sha256,expires_at,status,receipt_json,wake_json FROM cognitive_deferred_decisions WHERE cycle_id=?",(old_id,)).fetchone()
    if row is None:
        raise ValueError("deferred_candidate_missing")
    rev,scope,objective,expires,status,raw,wake_raw=row
    receipt=json.loads(raw)
    if (receipt.get("schema")!=SCHEMA or receipt.get("cycle_id")!=old_id
        or receipt.get("receipt_sha256")!=digest({k:v for k,v in receipt.items() if k!="receipt_sha256"})
        or receipt.get("execution_allowed") is not False or receipt.get("grants_authority") is not False
        or receipt.get("automatic_retry_allowed") is not False
        or type(receipt.get("dependency_count")) is not int or not 1<=receipt["dependency_count"]<=32
        or (rev,scope,objective,expires)!=(receipt["revision_sha256"],receipt["scope_sha256"],receipt["objective_sha256"],receipt["expires_at"])):
        raise ValueError("deferred_receipt_mismatch")
    new=verify_cycle_plan_revision(new_cycle)
    if (new["cycle_id"]==old_id or new["scope_sha256"]!=scope or new["objective_sha256"]!=objective
        or review["cycle_id"]!=new["cycle_id"] or review["revision_sha256"]!=new["revision_sha256"]
        or review["operator_review_attested"] is not True or review["execution_approval"] is not False
        or not current(verify_cycle_validity(new_cycle),now)["within_window"]):
        raise PermissionError("deferred_wake_binding_denied")
    verify_dependency_index(con,receipt)
    if status=="review_requested":
        prior=json.loads(wake_raw)
        old=verify_dependency_index(con,receipt)
        fresh=dependencies(new_cycle)
        changed=sorted(key for key in old.keys() & fresh.keys() if old[key]!=fresh[key])
        if (prior.get("schema")!=SCHEMA or prior.get("status")!="review_requested"
            or prior.get("wake_sha256")!=digest({k:v for k,v in prior.items() if k!="wake_sha256"})
            or prior.get("old_cycle_id")!=old_id or prior.get("old_revision_sha256")!=rev
            or prior.get("execution_allowed") is not False or prior.get("automatic_retry_allowed") is not False
            or prior.get("grants_authority") is not False or prior.get("fresh_review_required") is not True
            or prior.get("prerequisites_resolved_verified") is not False or not changed
            or prior.get("changed_dependency_digests")!=changed):
            raise ValueError("deferred_wake_receipt_mismatch")
        if (prior["new_cycle_id"]!=new["cycle_id"] or prior["new_revision_sha256"]!=new["revision_sha256"]
            or prior["review_receipt_sha256"]!=review["receipt_sha256"]):
            raise PermissionError("deferred_wake_already_consumed")
        return {**prior,"duplicate":True}
    if status not in ("waiting","expired","superseded") or (status=="waiting" and wake_raw is not None):
        raise ValueError("deferred_status_binding_invalid")
    if status!="waiting":
        return {"status":status,"execution_allowed":False}
    terminal="expired" if now>=instant(expires) else ("superseded" if con.execute("SELECT 1 FROM cognitive_plan_supersessions WHERE previous_cycle_id=?",(old_id,)).fetchone() else None)
    if terminal:
        if con.execute("UPDATE cognitive_deferred_decisions SET status=? WHERE cycle_id=? AND status='waiting' AND receipt_json=?",(terminal,old_id,raw)).rowcount!=1:
            raise ValueError("deferred_wake_terminal_conflict")
        saved=con.execute("SELECT status,receipt_json,wake_json FROM cognitive_deferred_decisions WHERE cycle_id=?",(old_id,)).fetchone()
        if saved is None or tuple(saved)!=(terminal,raw,None):
            raise ValueError("deferred_wake_terminal_postcondition")
        verify_dependency_index(con,receipt)
        return {"status":terminal,"execution_allowed":False}
    old=verify_dependency_index(con,receipt)
    fresh=dependencies(new_cycle)
    changed=sorted(key for key in old.keys() & fresh.keys() if old[key]!=fresh[key])
    if not changed:
        return {"status":"waiting","reason":"no_verified_dependency_change","execution_allowed":False}
    result={"schema":SCHEMA,"status":"review_requested","old_cycle_id":old_id,
        "old_revision_sha256":rev,"new_cycle_id":new["cycle_id"],"new_revision_sha256":new["revision_sha256"],
        "changed_dependency_digests":changed,"review_receipt_sha256":review["receipt_sha256"],
        "prerequisites_resolved_verified":False,"fresh_review_required":True,
        "automatic_retry_allowed":False,"execution_allowed":False,"grants_authority":False}
    result["wake_sha256"]=digest(result)
    if con.execute("UPDATE cognitive_deferred_decisions SET status='review_requested',wake_json=? WHERE cycle_id=? AND status='waiting'",
                   (json.dumps(result,sort_keys=True),old_id)).rowcount!=1:
        raise ValueError("deferred_wake_conflict")
    saved=con.execute("SELECT status,receipt_json,wake_json FROM cognitive_deferred_decisions WHERE cycle_id=?",(old_id,)).fetchone()
    if saved is None or saved[0]!="review_requested" or saved[1]!=raw or json.loads(saved[2])!=result:
        raise ValueError("deferred_wake_postcondition")
    verify_dependency_index(con,receipt)
    return {**result,"duplicate":False}

MAX_EVENT_PAGE=8
def affected_by_new_cycle(con,new_cycle,*,now,after="",limit=MAX_EVENT_PAGE):
    """Look up native retained-dependency changes without scanning all holds.

    This only discovers waiting review entries; it does not authenticate a
    provider event or resolve the unmet prerequisites.
    """
    if (type(after) is not str or len(after)>160 or type(limit) is not int
        or not 1<=limit<=MAX_EVENT_PAGE or now.tzinfo is None or now.utcoffset() is None):
        raise ValueError("deferred_native_event_page_invalid")
    from datetime import timezone
    rev=verify_cycle_plan_revision(new_cycle)
    fresh=dependencies(new_cycle)
    if not fresh:
        return {"cycle_ids":[],"next_after":None,"source_projection_changed":False}
    # Verify the complete bounded waiting pool before an indexed query:
    # deleted reverse-index rows otherwise appear as "no changed dependencies".
    stamp=now.astimezone(timezone.utc).isoformat(timespec="microseconds")
    waiting=con.execute("""SELECT cycle_id,receipt_json FROM cognitive_deferred_decisions
        WHERE status='waiting' AND scope_sha256=? AND objective_sha256=? AND expires_at>?
        AND cycle_id>? ORDER BY cycle_id LIMIT ?""",
        (rev["scope_sha256"],rev["objective_sha256"],stamp,after,MAX_WAITING+1)).fetchall()
    if len(waiting)>MAX_WAITING:
        raise ValueError("deferred_native_waiting_budget")
    for candidate_id,raw in waiting:
        previous=json.loads(raw)
        if (previous.get("cycle_id")!=candidate_id or
            previous.get("receipt_sha256")!=digest({k:v for k,v in previous.items() if k!="receipt_sha256"})):
            raise ValueError("deferred_native_waiting_receipt_changed")
        verify_dependency_index(con,previous)
    terms=" OR ".join("(d.dependency_sha256=? AND d.projection_sha256<>?)" for _ in fresh)
    parameters=[x for k,v in sorted(fresh.items()) for x in (k,v)]
    stamp=now.astimezone(timezone.utc).isoformat(timespec="microseconds")
    sql="""SELECT DISTINCT q.cycle_id FROM cognitive_deferred_decisions q
           JOIN cognitive_deferred_dependencies d ON d.cycle_id=q.cycle_id
           WHERE q.status='waiting' AND q.cycle_id>? AND q.cycle_id<>?
           AND q.scope_sha256=? AND q.objective_sha256=? AND q.expires_at>?
           AND ("""+terms+""") ORDER BY q.cycle_id LIMIT ?"""
    rows=con.execute(sql,[after,new_cycle["cycle_id"],rev["scope_sha256"],rev["objective_sha256"],stamp,
                          *parameters,limit+1]).fetchall()
    ids=[r[0] for r in rows[:limit]]
    for old_id in ids:
        row=con.execute("SELECT receipt_json FROM cognitive_deferred_decisions WHERE cycle_id=?",(old_id,)).fetchone()
        if row is None:
            raise ValueError("deferred_native_event_original_missing")
        verify_dependency_index(con,json.loads(row[0]))
    return {"cycle_ids":ids,"next_after":ids[-1] if len(rows)>limit else None,
        "source_projection_changed":bool(ids),"historical_queue_revalidated":True,
        "execution_allowed":False,"grants_authority":False}

def native_wake_batch(con,new_cycle,review,now,*,after="",limit=MAX_EVENT_PAGE):
    if not con.in_transaction:
        raise RuntimeError("deferred_native_wake_transaction_required")
    con.execute("SAVEPOINT deferred_native_wake")
    try:
        result=_native_wake_batch(con,new_cycle,review,now,after=after,limit=limit)
    except BaseException:
        con.execute("ROLLBACK TO deferred_native_wake")
        con.execute("RELEASE deferred_native_wake")
        raise
    con.execute("RELEASE deferred_native_wake")
    return result

def _native_wake_batch(con,new_cycle,review,now,*,after="",limit=MAX_EVENT_PAGE):
    """Caller already rechecked the *new* core result, review and live sources.

    Idempotent page journal committed with individual wake-status updates.
    """
    if not con.in_transaction:
        raise RuntimeError("deferred_native_wake_transaction_required")
    if type(after) is not str or len(after)>160 or type(limit) is not int or not 1<=limit<=MAX_EVENT_PAGE:
        raise ValueError("deferred_native_event_page_invalid")
    rev=verify_cycle_plan_revision(new_cycle)
    if (review.get("cycle_id")!=new_cycle["cycle_id"] or
        review.get("revision_sha256")!=rev["revision_sha256"] or
        review.get("operator_review_attested") is not True or
        review.get("execution_approval") is not False or
        not current(verify_cycle_validity(new_cycle),now)["within_window"]):
        raise PermissionError("deferred_native_event_review_changed")
    old=con.execute("SELECT review_receipt_sha256,event_json FROM cognitive_deferred_native_wake_events WHERE new_cycle_id=? AND after_cycle_id=?",
        (new_cycle["cycle_id"],after)).fetchone()
    if old is not None:
        receipt=json.loads(old[1])
        if (old[0]!=review["receipt_sha256"] or receipt.get("wake_event_sha256")!=digest({k:v for k,v in receipt.items() if k!="wake_event_sha256"})
            or receipt.get("new_cycle_id")!=new_cycle["cycle_id"] or receipt.get("after_cycle_id")!=after
            or receipt.get("review_receipt_sha256")!=review["receipt_sha256"]
            or receipt.get("execution_allowed") is not False or receipt.get("automatic_retry_allowed") is not False
            or receipt.get("grants_authority") is not False or receipt.get("prerequisites_resolved_verified") is not False
            or receipt.get("fresh_operator_review_required") is not True):
            raise ValueError("deferred_native_wake_event_changed")
        if "page_limit" in receipt and receipt["page_limit"]!=limit:
            raise PermissionError("deferred_native_wake_page_limit_changed")
        results=receipt.get("results")
        if type(results) is not list or len(results)>limit or receipt.get("candidate_count")!=len(results):
            raise ValueError("deferred_native_wake_event_results_changed")
        if any(type(item) is not dict or set(item)!={"cycle_id","status","wake_sha256"} or item["status"] not in ("review_requested","expired","superseded","waiting") for item in results) or len({item["cycle_id"] for item in results})!=len(results):
            raise ValueError("deferred_native_wake_event_inventory")
        for item in results:
            if item["status"]=="review_requested":
                from services.fabric import msc_plan_cancellation as cancellations
                from services.fabric import msc_plan_pause as pauses
                from services.fabric import msc_decision_corrections as corrections
                cancellations.require_active(con,item["cycle_id"])
                pauses.require_unpaused(con,item["cycle_id"])
                corrections.require_not_corrected(con,item["cycle_id"])
                replay=wake(con,item["cycle_id"],new_cycle,review,now)
                if replay.get("status")!="review_requested" or replay.get("wake_sha256")!=item["wake_sha256"] or replay.get("duplicate") is not True:
                    raise PermissionError("deferred_native_wake_no_longer_current")
        return {**receipt,"duplicate":True}
    matched=affected_by_new_cycle(con,new_cycle,now=now,after=after,limit=limit)
    status=[]
    from services.fabric import msc_plan_cancellation as cancellations
    from services.fabric import msc_plan_pause as pauses
    from services.fabric import msc_decision_corrections as corrections
    for cid in matched["cycle_ids"]:
        cancellations.require_active(con,cid)
        pauses.require_unpaused(con,cid)
        corrections.require_not_corrected(con,cid)
        result=wake(con,cid,new_cycle,review,now)
        status.append({"cycle_id":cid,"status":result["status"],
            "wake_sha256":result.get("wake_sha256")})
    material={"schema":"MSC-DEFERRED-NATIVE-WAKE-EVENT-1.0",
        "new_cycle_id":new_cycle["cycle_id"],"new_revision_sha256":rev["revision_sha256"],
        "review_receipt_sha256":review["receipt_sha256"],"after_cycle_id":after,"page_limit":limit,
        "candidate_count":len(status),"results":status,"next_after":matched["next_after"],
        "source_projection_changed":matched["source_projection_changed"],
        "prerequisites_resolved_verified":False,"fresh_operator_review_required":True,
        "automatic_retry_allowed":False,"execution_allowed":False,"grants_authority":False}
    receipt={**material,"wake_event_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_deferred_native_wake_events VALUES(?,?,?,?,?)",
        (new_cycle["cycle_id"],after,review["receipt_sha256"],json.dumps(receipt,sort_keys=True),now.isoformat()))
    saved=con.execute("SELECT review_receipt_sha256,event_json FROM cognitive_deferred_native_wake_events WHERE new_cycle_id=? AND after_cycle_id=?",(new_cycle["cycle_id"],after)).fetchone()
    if saved is None or saved[0]!=review["receipt_sha256"] or json.loads(saved[1])!=receipt:
        raise ValueError("deferred_native_wake_event_postcondition")
    for item in status:
        backing=con.execute("SELECT status,receipt_json,wake_json FROM cognitive_deferred_decisions WHERE cycle_id=?",(item["cycle_id"],)).fetchone()
        if backing is None or backing[0]!=item["status"]:
            raise ValueError("deferred_native_wake_result_changed")
        verify_dependency_index(con,json.loads(backing[1]))
        if item["status"]=="review_requested":
            replay=wake(con,item["cycle_id"],new_cycle,review,now)
            if replay.get("wake_sha256")!=item["wake_sha256"] or replay.get("duplicate") is not True:
                raise ValueError("deferred_native_wake_result_changed")
    return {**receipt,"duplicate":False}
