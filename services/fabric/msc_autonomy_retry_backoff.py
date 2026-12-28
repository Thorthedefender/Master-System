"""PR37-164: restart-stable bounded review retry timing; no dispatcher."""
from datetime import timedelta
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_retry_budget as budget
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-RETRY-BACKOFF-1.0"
BASE_SECONDS=4
CAP_SECONDS=30
MAX_TRANSIENT_FAILURES=budget.LIMIT

def delay(schedule_id,attempt_id,ordinal):
    if any(type(v) is not str or not 1<=len(v)<=160 for v in (schedule_id,attempt_id)):
        raise ValueError("autonomy_retry_identity_invalid")
    if type(ordinal) is not int or not 1<=ordinal<=MAX_TRANSIENT_FAILURES:
        raise ValueError("autonomy_retry_ordinal_invalid")
    base=min(CAP_SECONDS,BASE_SECONDS*2**(ordinal-1))
    spread=min(base-1,CAP_SECONDS-base)
    jitter=int(digest([SCHEMA,schedule_id,attempt_id,ordinal])[:16],16)%(spread+1)
    return base+jitter

def inspect(con,sid,now):
    """Retained, validated classification history determines all timing.
    No caller-controlled retry count, random seed, delay or clock on native entry.
    All failures count across nominations; success/requeue does not clear history.
    """
    scheduler.tx(con);current=clock(now)
    schedule=scheduler.schedule_row(con,sid)
    if schedule is None:
        raise PermissionError("autonomy_retry_unknown_schedule")
    if current<expiry(schedule[0]["changed_at"]):
        raise PermissionError("autonomy_retry_clock_regressed")
    tasks.require_no_dispatch_hold(con,sid)
    rows=tasks.require_no_pending_attempt(con,sid)
    journal=budget.validate(con,sid,rows,current)
    # The debit chain is the authoritative causal order, including equal timestamps.
    by_id={r["attempt_id"]:r for r in rows}
    rows=[by_id[aid] for aid in journal["ordered_attempt_ids"]]
    count=len(rows);not_before=None;last_delay=None
    if any(expiry(r["recorded_at"])>current for r in rows):
        raise PermissionError("autonomy_retry_clock_regressed")
    from services.fabric import msc_autonomy_attempts as attempts
    for i,r in enumerate(rows[:MAX_TRANSIENT_FAILURES],1):
        pair=attempts.load(con,r["attempt_id"])
        if pair is None or (not_before is not None and expiry(pair["start"]["recorded_at"])<not_before):
            raise ValueError("autonomy_retry_started_before_backoff")
        seconds=delay(sid,r["attempt_id"],i)
        when=expiry(r["recorded_at"])+timedelta(seconds=seconds)
        not_before=when if not_before is None else max(not_before,when)
        last_delay=seconds
    exhausted=count>=MAX_TRANSIENT_FAILURES
    # Report the next nomination boundary separately from the retry gate.
    # A timing receipt never overrides policy, maintenance windows or task expiry.
    next_due=expiry(schedule[0]["next_due"])
    earliest=max(current,next_due,not_before or current)
    if scheduler.schedule_row(con,sid)!=schedule or budget.validate(con,sid,tasks.require_no_pending_attempt(con,sid),current)!=journal:
        raise ValueError("autonomy_retry_evidence_changed")
    return {"schema":SCHEMA,"schedule_id":sid,"transient_failure_count":count,
        "budget_head_sha256":journal["head_sha256"],"remaining_failure_budget":journal["remaining"],
        "max_transient_failures":MAX_TRANSIENT_FAILURES,"budget_exhausted":exhausted,
        "not_before":scheduler.stamp(not_before) if not_before is not None else None,
        "earliest_next_nomination_at":scheduler.stamp(earliest) if not exhausted and schedule[0]["definition"]["enabled"] else None,
        "last_delay_seconds":last_delay,"remaining_wait_seconds":max(0,(not_before-current).total_seconds()) if not_before is not None else 0,
        "local_review_eligible":schedule[0]["definition"]["enabled"] and not exhausted and (not_before is None or current>=not_before),
        "automatic_retry":False,"execution_allowed":False,"grants_authority":False}

def require_admission(con,sid,now):
    r=inspect(con,sid,now)
    if r["budget_exhausted"]:
        raise PermissionError("autonomy_retry_budget_exhausted")
    if r["earliest_next_nomination_at"] is None:
        raise PermissionError("autonomy_retry_schedule_disabled")
    if not r["local_review_eligible"]:
        raise PermissionError("autonomy_retry_backoff_active")
    return r
