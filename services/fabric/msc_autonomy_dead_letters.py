"""PR37-166: bounded, read-only inventory of stopped and blocked review work."""
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_attempts as attempts
from services.fabric import msc_autonomy_review_leases as leases
from services.fabric import msc_autonomy_dispatch_uncertainty as uncertainty
from services.fabric import msc_autonomy_retry_classification as retry
from services.fabric import msc_autonomy_retry_backoff as backoff
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-DEAD-LETTER-1.0"
STOPPED=frozenset({"HELD","FAILED","CANCELLED","EXPIRED"})
SCHEDULE_BLOCKERS={
    "autonomy_dispatch_reconciliation_required":"schedule_dispatch_uncertain",
    "autonomy_attempt_reconciliation_required":"schedule_attempt_unresolved",
    "autonomy_retry_classification_hold":"schedule_permanent_failure",
}
REQUIREMENTS={
    "dispatch_uncertain":"independently_reconcile_external_effect",
    "schedule_dispatch_uncertain":"independently_reconcile_schedule_effect",
    "attempt_unresolved":"reconcile_interrupted_attempt",
    "schedule_attempt_unresolved":"reconcile_schedule_attempt",
    "permanent_failure":"resolve_failure_and_review_authority",
    "schedule_permanent_failure":"resolve_schedule_failure_and_review_authority",
    "retry_budget_exhausted":"operator_review_retry_budget_and_prior_failures",
    "task_window_elapsed":"fresh_authorized_task_window",
    "lease_window_elapsed":"explicit_lease_recovery",
    "held":"review_hold_reason_and_current_authority",
    "dependency_unresolved":"verify_required_parent_outcomes",
    "retained_conflict_lock":"reconcile_retained_target_lock",
    "failed":"independent_failure_review",
    "cancelled":"new_explicit_authorization",
    "expired":"fresh_authorized_task_window",
}

def unresolved_schedule_attempt(con,sid,current):
    rows=con.execute("""SELECT a.attempt_id FROM cognitive_autonomy_attempts a
        LEFT JOIN cognitive_autonomy_attempt_acks k ON a.attempt_id=k.attempt_id
        WHERE a.schedule_id=? AND k.attempt_id IS NULL ORDER BY a.attempt_id LIMIT ?""",
        (sid,tasks.MAX_TASKS*attempts.MAX_ATTEMPTS+1)).fetchall()
    if len(rows)>tasks.MAX_TASKS*attempts.MAX_ATTEMPTS:
        raise ValueError("autonomy_dead_letter_attempt_limit")
    for (aid,) in rows:
        start=attempts.load(con,aid)["start"]
        task=tasks.load(con,start["task_id"]);lease=leases.load(con,start["task_id"])
        if current<expiry(start["recorded_at"]):
            raise PermissionError("autonomy_dead_letter_clock_regressed")
        if (task["state"]!="RESERVED" or lease is None or lease["generation"]!=start["generation"]
            or current>=expiry(lease["expires_at"])):
            return True
    from services.fabric import msc_autonomy_cancellation as cancellation
    cancelled=con.execute("SELECT task_id FROM cognitive_autonomy_tasks WHERE schedule_id=? AND state='CANCELLED' LIMIT ?",(sid,tasks.MAX_TASKS+1)).fetchall()
    if len(cancelled)>tasks.MAX_TASKS:
        raise ValueError("autonomy_dead_letter_attempt_limit")
    return any(cancellation.status(con,tid)["reconciliation_required"] for (tid,) in cancelled)

def inspect_task(con,tid,now,*,schedule_cache=None):
    scheduler.tx(con);current=clock(now);task=tasks.load(con,tid);sid=task["schedule_id"]
    if current<expiry(task["changed_at"]):
        raise PermissionError("autonomy_dead_letter_clock_regressed")
    reasons=set();failure_codes=set();attempt_ids=[];evidence=[]
    state=task["state"]
    if state in STOPPED:
        reasons.add(state.lower())
    if state=="CANCELLED":
        from services.fabric import msc_autonomy_cancellation as cancellation
        fence=cancellation.status(con,tid)
        if fence["receipt"] is not None:
            evidence.append(fence["receipt"]["receipt_sha256"])
        else:
            reasons.add("cancellation_evidence_unavailable")
        if fence["reconciliation_required"] and fence.get("current_hold_sha256") is not None:
            evidence.append(fence["current_hold_sha256"])
    # Retained lifecycle events are independent local evidence of a hold.
    # A deleted quarantine row must not erase the reason from the inventory.
    for (raw,) in con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? ORDER BY revision",(tid,)):
        event=tasks.verify(raw,"event_sha256")
        if event["reason"] in ("dispatch_uncertain","retry_classification_hold"):
            reasons.add("dispatch_uncertain" if event["reason"]=="dispatch_uncertain" else "permanent_failure")
            evidence.append(event["event_sha256"])
    if state not in tasks.TERMINAL and current>=expiry(task["expires_at"]):
        reasons.add("task_window_elapsed")
    hold=uncertainty.load(con,tid)
    if hold is not None:
        if hold["schedule_id"]!=sid or hold["nomination_sha256"]!=task["nomination_sha256"]:
            raise ValueError("autonomy_dead_letter_hold_binding_invalid")
        if current<expiry(hold["reported_at"]):
            raise PermissionError("autonomy_dead_letter_clock_regressed")
        reasons.add("dispatch_uncertain");failure_codes.add(hold["reason"]);evidence.append(hold["receipt_sha256"])
    from services.fabric import msc_autonomy_conflict_locks as conflicts
    lock=conflicts.load(con,tid)
    if lock is not None and current<expiry(lock["acquired_at"]):
        raise PermissionError("autonomy_dead_letter_clock_regressed")
    if lock is not None and state!="RESERVED":
        reasons.add("retained_conflict_lock");evidence.append(lock["lock_sha256"])
    lease=leases.load(con,tid)
    if lease is not None and current<expiry(lease["issued_at"]):
        raise PermissionError("autonomy_dead_letter_clock_regressed")
    if state=="RESERVED" and (lease is None or current>=expiry(lease["expires_at"])):
        reasons.add("lease_window_elapsed")
    ids=con.execute("SELECT attempt_id FROM cognitive_autonomy_attempts WHERE task_id=? ORDER BY generation LIMIT ?",(tid,attempts.MAX_ATTEMPTS+1)).fetchall()
    if len(ids)>attempts.MAX_ATTEMPTS:
        raise ValueError("autonomy_dead_letter_attempt_limit")
    for (aid,) in ids:
        pair=attempts.load(con,aid)
        start,ack=pair["start"],pair["ack"]
        if current<expiry(start["recorded_at"]) or (ack and current<expiry(ack["recorded_at"])):
            raise PermissionError("autonomy_dead_letter_clock_regressed")
        if ack is None:
            if (state!="RESERVED" or lease is None or start["generation"]!=lease["generation"]
                or current>=expiry(lease["expires_at"])):
                reasons.add("attempt_unresolved");attempt_ids.append(aid);evidence.append(start["receipt_sha256"])
        elif ack["reason"] in ("dispatch_uncertain","lease_expired"):
            reasons.add("dispatch_uncertain");failure_codes.add(ack["reason"]);attempt_ids.append(aid);evidence.append(ack["receipt_sha256"])
        elif ack["reason"]=="local_failure_classified":
            classification=retry.load(con,start,ack)
            failure_codes.add(classification["code"]);attempt_ids.append(aid);evidence.append(classification["receipt_sha256"])
            if classification["disposition"]=="PERMANENT_HOLD":
                reasons.add("permanent_failure")
            elif classification["disposition"]=="RECONCILE":
                reasons.add("dispatch_uncertain")
    from services.fabric import msc_autonomy_dependencies as dependencies
    dependency=dependencies.inspect(con,task,current)
    if not dependency["all_satisfied"]:
        reasons.add("dependency_unresolved")
        evidence.append(dependency["dependency_sha256"])
    cache={} if schedule_cache is None else schedule_cache
    # A caller-supplied cache is an optimization hint, never a source of evidence.
    if sid not in cache or schedule_cache is not None:
        try:
            timing=backoff.inspect(con,sid,current)
            cache[sid]=("retry_budget_exhausted" if timing["budget_exhausted"] else None,timing["budget_head_sha256"])
        except PermissionError as exc:
            # A live pending attempt is not a dead letter by itself. Its
            # individual expiry/state check above determines that condition.
            if str(exc) not in SCHEDULE_BLOCKERS:
                raise
            reason=SCHEDULE_BLOCKERS[str(exc)]
            if reason=="schedule_attempt_unresolved" and not unresolved_schedule_attempt(con,sid,current):
                reason=None
            cache[sid]=(reason,None)
    if tasks.load(con,tid)!=task:
        raise ValueError("autonomy_dead_letter_task_changed")
    schedule_reason,budget_head=cache[sid]
    if schedule_reason:
        reasons.add(schedule_reason)
    if not reasons:
        return None
    prerequisites={REQUIREMENTS[r] for r in reasons}
    prerequisites.update(("inspect_retained_receipts","verify_current_scope_and_authority","explicit_operator_review"))
    material={"schema":SCHEMA,"task_id":tid,"schedule_id":sid,"project":task["project"],"action":task["action"],
        "state":state,"terminal":state in tasks.TERMINAL,"task_revision":task["revision"],"task_sha256":task["task_sha256"],
        "lifecycle_reason":task["reason"],"changed_at":task["changed_at"],"expires_at":task["expires_at"],
        "reasons":sorted(reasons),"failure_codes":sorted(failure_codes),"attempt_ids":attempt_ids,
        "evidence_sha256":sorted(set(evidence)),"budget_head_sha256":budget_head,
        "recovery_prerequisites":sorted(prerequisites),"effect_status":"NOT_INDEPENDENTLY_VERIFIED",
        "recovery_available":False,"reopen_allowed":False,"retry_allowed":False,"execution_allowed":False,"grants_authority":False}
    return {**material,"entry_sha256":digest(material)}

def page(con,now,*,after="",limit=8):
    """Page by scanned task ID; empty pages may still have a continuation.
    Each page is a fresh transaction snapshot, not a frozen whole-registry view.
    """
    scheduler.tx(con);current=clock(now)
    if type(after) is not str or (after and (len(after)!=64 or any(c not in "0123456789abcdef" for c in after))) or type(limit) is not int or not 1<=limit<=32:
        raise ValueError("autonomy_dead_letter_page_invalid")
    if con.execute("SELECT COUNT(*) FROM (SELECT task_id FROM cognitive_autonomy_tasks LIMIT ?)",(tasks.MAX_TASKS+1,)).fetchone()[0]>tasks.MAX_TASKS:
        raise ValueError("autonomy_dead_letter_registry_limit")
    ids=con.execute("SELECT task_id FROM cognitive_autonomy_tasks WHERE task_id>? ORDER BY task_id LIMIT ?",(after,limit+1)).fetchall()
    # An orphan cannot be represented by a task page; fail closed instead of
    # returning a deceptively empty inventory.
    for table,key,parent,parent_key in (
        ("cognitive_autonomy_task_events","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_review_lease_history","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_review_leases","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_cancellations","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_dependencies","child_task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_attempts","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_attempt_acks","attempt_id","cognitive_autonomy_attempts","attempt_id"),
        ("cognitive_autonomy_retry_classifications","attempt_id","cognitive_autonomy_attempts","attempt_id"),
        ("cognitive_autonomy_retry_debits","attempt_id","cognitive_autonomy_attempts","attempt_id"),
        ("cognitive_autonomy_dispatch_holds","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_conflict_locks","task_id","cognitive_autonomy_tasks","task_id"),
        ("cognitive_autonomy_tasks","schedule_id","cognitive_autonomy_schedules","schedule_id")):
        if con.execute(f"SELECT 1 FROM {table} e LEFT JOIN {parent} p ON e.{key}=p.{parent_key} WHERE p.{parent_key} IS NULL LIMIT 1").fetchone():
            raise ValueError("autonomy_dead_letter_orphan_evidence")
    cache={};entries=[]
    for (tid,) in ids[:limit]:
        entry=inspect_task(con,tid,current,schedule_cache=cache)
        if entry is not None:
            entries.append(entry)
    return {"schema":SCHEMA,"observed_at":scheduler.stamp(current),"entries":entries,
        "scanned_count":min(limit,len(ids)),"next_after":ids[limit-1][0] if len(ids)>limit else None,
        "snapshot_stable_across_pages":False,"reopen_allowed":False,"execution_allowed":False,"grants_authority":False}
