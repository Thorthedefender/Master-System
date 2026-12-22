"""PR37-174: measured local review admission; not a worker quota manager."""
import os
import math
import shutil
from pathlib import Path
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-RESOURCE-ADMISSION-1.0"
MIB=1024*1024
MIN_MEMORY=256*MIB
MIN_DISK=512*MIB
MEMORY_PER_REVIEW=128*MIB
DISK_PER_REVIEW=64*MIB
CPU_PER_REVIEW=250
MAX_ACTIVE=2
FIELDS={"cpu_capacity_milli","cpu_load_milli","memory_available_bytes","disk_free_bytes"}

def measure(con):
    """Linux host/cgroup-v2 snapshot; unknown data denies admission.
    Load average is a runnable-work proxy, not CPU utilization.
    """
    try:
        capacity=len(os.sched_getaffinity(0))*1000
        load=math.ceil(os.getloadavg()[0]*1000)
        available=int(next(line.split()[1] for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:")))*1024
        root=Path("/sys/fs/cgroup").resolve()
        paths=[line.split(":",2)[2] for line in Path("/proc/self/cgroup").read_text().splitlines() if line.startswith("0::")]
        if len(paths)!=1:
            raise ValueError("cgroup_v2_required")
        group=(root/paths[0].lstrip("/")).resolve()
        if not group.is_relative_to(root) or not group.is_dir():
            raise ValueError("cgroup_scope_unavailable")
        while True:
            quota,period=(group/"cpu.max").read_text().split()
            if quota!="max":
                capacity=min(capacity,int(quota)*1000//int(period))
            ceiling=(group/"memory.max").read_text().strip()
            high=group/"memory.high"
            ceilings=[int(v) for v in (ceiling,high.read_text().strip() if high.exists() else "max") if v!="max"]
            if ceilings:
                available=min(available,max(0,min(ceilings)-int((group/"memory.current").read_text().strip())))
            if group==root:
                break
            group=group.parent
        main=[row[2] for row in con.execute("PRAGMA database_list") if row[1]=="main"]
        if len(main)!=1 or not main[0]:
            raise ValueError("database_volume_unavailable")
        sample={"cpu_capacity_milli":capacity,"cpu_load_milli":load,
                "memory_available_bytes":available,"disk_free_bytes":shutil.disk_usage(Path(main[0]).resolve().parent).free}
        validate(sample)
        return sample
    except (OSError,ValueError,TypeError,KeyError,OverflowError,ZeroDivisionError,AttributeError,StopIteration) as exc:
        raise PermissionError("autonomy_resource_measurement_unavailable") from exc

def validate(sample):
    if type(sample) is not dict or set(sample)!=FIELDS or any(type(v) is not int or not 0<=v<=2**63-1 for v in sample.values()) or sample["cpu_capacity_milli"]<=0:
        raise ValueError("autonomy_resource_sample_invalid")

def evaluate(sample,active):
    validate(sample)
    if type(active) is not int or active<0:
        raise ValueError("autonomy_resource_count_invalid")
    needed=active+1
    blockers=[]
    if needed>MAX_ACTIVE:
        blockers.append("reservation_capacity")
    if sample["cpu_capacity_milli"]-sample["cpu_load_milli"]<needed*CPU_PER_REVIEW:
        blockers.append("cpu_reserve")
    if sample["memory_available_bytes"]<MIN_MEMORY+needed*MEMORY_PER_REVIEW:
        blockers.append("memory_reserve")
    if sample["disk_free_bytes"]<MIN_DISK+needed*DISK_PER_REVIEW:
        blockers.append("disk_reserve")
    return blockers

def occupied(con,*,now=None):
    from services.fabric.msc_plan_approval import expiry
    from services.fabric import msc_autonomy_tasks as tasks
    rows=con.execute("""SELECT task_id FROM cognitive_autonomy_tasks WHERE state='RESERVED'
        UNION SELECT task_id FROM cognitive_autonomy_conflict_locks
        UNION SELECT task_id FROM cognitive_autonomy_dispatch_holds
        UNION SELECT task_id FROM cognitive_autonomy_task_events WHERE json_extract(receipt_json,'$.reason')='dispatch_uncertain'
        UNION SELECT a.task_id FROM cognitive_autonomy_attempts a LEFT JOIN cognitive_autonomy_attempt_acks k
            ON a.attempt_id=k.attempt_id WHERE k.attempt_id IS NULL LIMIT ?""",(tasks.MAX_TASKS+1,)).fetchall()
    if len(rows)>tasks.MAX_TASKS:
        raise ValueError("autonomy_resource_registry_limit")
    ids={tid for (tid,) in rows}
    from services.fabric import msc_autonomy_conflict_locks as conflicts
    from services.fabric import msc_autonomy_dispatch_uncertainty as uncertainty
    from services.fabric import msc_autonomy_attempts as attempts
    for tid in ids:
        task=tasks.load(con,tid)
        lock=conflicts.load(con,tid)
        hold=uncertainty.load(con,tid)
        pending=con.execute("""SELECT a.attempt_id FROM cognitive_autonomy_attempts a LEFT JOIN cognitive_autonomy_attempt_acks k ON a.attempt_id=k.attempt_id WHERE a.task_id=? AND k.attempt_id IS NULL LIMIT ?""",(tid,attempts.MAX_ATTEMPTS+1)).fetchall()
        if len(pending)>attempts.MAX_ATTEMPTS:
            raise ValueError("autonomy_resource_attempt_limit")
        for (aid,) in pending:
            pair=attempts.load(con,aid)
            if pair is None or pair["ack"] is not None or (now is not None and expiry(pair["start"]["recorded_at"])>now):
                raise ValueError("autonomy_resource_pending_attempt_invalid")
        if now is not None and any(expiry(at)>now for at in (task["changed_at"],lock["acquired_at"] if lock else task["changed_at"],hold["reported_at"] if hold else task["changed_at"])):
            raise PermissionError("autonomy_resource_clock_regressed")
    return ids

def inspect(con,now,*,sample=None):
    scheduler.tx(con);current=clock(now)
    before=occupied(con,now=current)
    actual=measure(con) if sample is None else sample
    if occupied(con,now=current)!=before:
        raise PermissionError("autonomy_resource_inventory_changed")
    active=len(before)
    blockers=evaluate(actual,active)
    material={"schema":SCHEMA,"measured_at":scheduler.stamp(current),"sample":dict(actual),
        "active_reservations":active,"blockers":blockers,"admitted":not blockers,
        "execution_allowed":False,"grants_authority":False}
    return {**material,"resource_sha256":digest(material)}

def require_capacity(con,now,*,sample=None):
    r=inspect(con,now,sample=sample)
    if not r["admitted"]:
        raise PermissionError("autonomy_resource_capacity_denied")
    return r

def require_start_capacity(con,task,lease,now,*,sample=None):
    """Measure again before a new attempt; count its own reservation only once."""
    scheduler.tx(con);current=clock(now)
    require_pinned(lease)
    from services.fabric import msc_autonomy_tasks as tasks
    from services.fabric import msc_autonomy_review_leases as leases
    from services.fabric.msc_plan_approval import expiry
    if (tasks.load(con,task["task_id"])!=task or leases.load(con,task["task_id"])!=lease
        or (lease["task_id"],lease["task_revision"],lease["task_sha256"])!=(task["task_id"],task["revision"],task["task_sha256"])
        or not expiry(lease["issued_at"])<=current<expiry(lease["expires_at"])):
        raise PermissionError("autonomy_resource_reservation_changed")
    ids=occupied(con,now=current)
    if task["task_id"] not in ids or task["state"]!="RESERVED":
        raise PermissionError("autonomy_resource_reservation_missing")
    actual=measure(con) if sample is None else sample
    if occupied(con,now=current)!=ids or tasks.load(con,task["task_id"])!=task or leases.load(con,task["task_id"])!=lease:
        raise PermissionError("autonomy_resource_inventory_changed")
    if evaluate(actual,len(ids)-1):
        raise PermissionError("autonomy_resource_start_capacity_denied")
    material={"schema":SCHEMA,"task_sha256":task["task_sha256"],"lease_sha256":lease["lease_sha256"],
        "measured_at":scheduler.stamp(current),"sample":dict(actual),"active_reservations":len(ids),
        "execution_allowed":False,"grants_authority":False}
    return {**material,"resource_sha256":digest(material)}

def verify_start_capacity(receipt,start):
    if (type(receipt) is not dict or set(receipt)!={"schema","task_sha256","lease_sha256","measured_at","sample",
            "active_reservations","execution_allowed","grants_authority","resource_sha256"}
        or receipt["schema"]!=SCHEMA or receipt["resource_sha256"]!=digest({k:v for k,v in receipt.items() if k!="resource_sha256"})
        or receipt["task_sha256"]!=start["task_sha256"] or receipt["lease_sha256"]!=start["lease_sha256"]
        or receipt["measured_at"]!=start["recorded_at"] or receipt["execution_allowed"] is not False
        or receipt["grants_authority"] is not False or type(receipt["active_reservations"]) is not int
        or receipt["active_reservations"]<1 or evaluate(receipt["sample"],receipt["active_reservations"]-1)):
        raise ValueError("autonomy_resource_start_receipt_invalid")
    return receipt

def require_pinned(lease):
    r=lease.get("resource_admission")
    if (type(r) is not dict or set(r)!={"schema","measured_at","sample","active_reservations","blockers","admitted","execution_allowed","grants_authority","resource_sha256"} or r.get("schema")!=SCHEMA
        or r.get("resource_sha256")!=digest({k:v for k,v in r.items() if k!="resource_sha256"})
        or r.get("admitted") is not True or r.get("blockers")!=[]
        or r.get("execution_allowed") is not False or r.get("grants_authority") is not False
        or r.get("measured_at")!=lease["issued_at"]
        or evaluate(r["sample"],r["active_reservations"])):
        raise PermissionError("autonomy_resource_admission_unfenced")
    return r
