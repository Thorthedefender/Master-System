"""PR37-159: bounded, owner-fair local review reservation selection."""
from services.fabric.msc_autonomy_atomic import atomic
from collections import defaultdict
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry

MAX_RESERVED=2
MAX_PER_OWNER=1

def occupied_tasks(con):
    return {r[0] for r in con.execute("""SELECT task_id FROM cognitive_autonomy_conflict_locks
        UNION SELECT task_id FROM cognitive_autonomy_dispatch_holds
        UNION SELECT task_id FROM cognitive_autonomy_task_events WHERE json_extract(receipt_json,'$.reason')='dispatch_uncertain'
        UNION SELECT a.task_id FROM cognitive_autonomy_attempts a LEFT JOIN cognitive_autonomy_attempt_acks k
        ON a.attempt_id=k.attempt_id WHERE k.attempt_id IS NULL
        UNION SELECT task_id FROM cognitive_autonomy_tasks WHERE state='RESERVED' LIMIT ?""",(tasks.MAX_TASKS+1,))}

def require_capacity(con,task,*,now=None):
    # Shared by direct internal transitions and fair selection.
    occupied=occupied_tasks(con)
    registered={r[0] for r in con.execute("SELECT task_id FROM cognitive_autonomy_tasks LIMIT ?",(tasks.MAX_TASKS+1,))}
    if not occupied<=registered:
        raise ValueError("autonomy_fairness_orphan_capacity")
    if len(registered)>tasks.MAX_TASKS or len(occupied)>tasks.MAX_TASKS:
        raise ValueError("autonomy_fairness_registry_limit")
    if task["task_id"] in occupied:
        raise PermissionError("autonomy_fairness_retained_capacity")
    from services.fabric import msc_autonomy_resource_admission as resources
    if resources.occupied(con,now=now)!=occupied:
        raise ValueError("autonomy_fairness_capacity_inventory_changed")
    active=[tasks.load(con,tid) for tid in occupied]
    if len(active)>=MAX_RESERVED or sum((t["project"],t["owner"])==(task["project"],task["owner"]) for t in active)>=MAX_PER_OWNER:
        raise PermissionError("autonomy_fairness_capacity_exhausted")

def inspect(con,now,*,environ=None):
    """All retained tasks participate; no caller-supplied priority or owner.
    Existing reservations (including stale ones) consume capacity until reconciled.
    Fairness is conditional on repeated review turns and eligible queued work.
    """
    scheduler.tx(con);current=clock(now)
    ids=con.execute("SELECT task_id FROM cognitive_autonomy_tasks ORDER BY task_id LIMIT ?",(tasks.MAX_TASKS+1,)).fetchall()
    if len(ids)>tasks.MAX_TASKS:
        raise ValueError("autonomy_fairness_registry_limit")
    active=defaultdict(int);counts=defaultdict(int);last={};eligible=[];held=0;reserved=0
    # Retained locks, uncertainty and unacknowledged attempts consume capacity
    # even when the task is no longer in RESERVED state.
    occupied=occupied_tasks(con)
    from services.fabric import msc_autonomy_resource_admission as resources
    if resources.occupied(con,now=current)!=occupied:
        raise ValueError("autonomy_fairness_capacity_inventory_changed")
    if not occupied<={r[0] for r in ids}:
        raise ValueError("autonomy_fairness_orphan_capacity")
    for (tid,) in ids:
        task=tasks.load(con,tid);owner=(task["project"],task["owner"])
        if current<expiry(task["changed_at"]):
            raise PermissionError("autonomy_fairness_clock_regressed")
        for (raw,) in con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? ORDER BY revision",(tid,)):
            e=tasks.verify(raw,"event_sha256")
            if e["to_state"]=="RESERVED":
                at=expiry(e["changed_at"])
                if at>current:
                    raise PermissionError("autonomy_fairness_clock_regressed")
                counts[owner]+=1
                last[owner]=max(last.get(owner,at),at)
        if task["state"]=="RESERVED":
            reserved+=1
        if task["state"]=="RESERVED" or tid in occupied:
            active[owner]+=1
        if task["state"]!="QUEUED":
            continue
        if current<expiry(task["changed_at"]):
            raise PermissionError("autonomy_fairness_clock_regressed")
        # Leave room for a release or uncertainty hold plus a terminal event.
        if task["revision"]>tasks.MAX_EVENTS-3:
            held+=1;continue
        try:
            from services.fabric import msc_autonomy_pause as admission
            admission.require_open(con)
            from services.fabric import msc_autonomy_cancellation as cancellation
            cancellation.require_not_cancelled(con,task)
            tasks.require_no_pending_attempt(con,task["schedule_id"])
            tasks.require_current(con,task,current,environ)
            tasks.require_retry_admission(con,task["schedule_id"],current)
            from services.fabric import msc_autonomy_dependencies as dependencies
            dependencies.require_satisfied(con,task,current)
            from services.fabric import msc_autonomy_conflict_locks as conflicts
            conflicts.require_available(con,task)
        except PermissionError:
            held+=1;continue
        eligible.append(task)
    available=[t for t in eligible if t["task_id"] not in occupied and active[(t["project"],t["owner"])]<MAX_PER_OWNER]
    def rank(t):
        owner=(t["project"],t["owner"])
        return (owner in last,last.get(owner,expiry(t["created_at"])),counts[owner],
                expiry(t["created_at"]),t["task_id"])
    available.sort(key=rank)
    capacity_used=sum(active.values())
    selected=available[0] if available and capacity_used<MAX_RESERVED else None
    oldest=max((int((current-expiry(t["created_at"])).total_seconds()) for t in eligible),default=0)
    return {"selected":selected,"eligible_count":len(eligible),"policy_held_count":held,
            "reserved_count":reserved,"occupied_capacity_count":capacity_used,"oldest_eligible_age_seconds":oldest,
            "owner_capacity_blocked":len(eligible)-len(available),
            "global_capacity_blocked":capacity_used>=MAX_RESERVED,
            "execution_allowed":False,"grants_authority":False}

@atomic
def reserve(con,task_id,expected_revision,expected_task_sha256,now,*,environ=None):
    """Selection and mutation must share one immediate transaction."""
    if type(expected_revision) is not int or expected_revision<1:
        raise PermissionError("autonomy_fairness_selection_changed")
    choice=inspect(con,now,environ=environ)["selected"]
    if choice is None or (choice["task_id"],choice["revision"],choice["task_sha256"])!=(task_id,expected_revision,expected_task_sha256):
        raise PermissionError("autonomy_fairness_selection_changed")
    before=occupied_tasks(con)
    reserved=tasks.transition(con,task_id,expected_revision,expected_task_sha256,
                            "RESERVED","review_reservation",now,environ=environ)
    from services.fabric import msc_autonomy_resource_admission as resources
    if occupied_tasks(con)!=before|{task_id} or resources.occupied(con,now=clock(now))!=before|{task_id}:
        raise ValueError("autonomy_fairness_reservation_capacity_changed")
    return reserved
