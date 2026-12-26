"""PR37-159/174: validate retained attempt settlement before admitting capacity.

A SQL acknowledgment row is not proof that the corresponding attempt was
settled. Verify the bounded native attempt ledger, including acknowledged
attempts outside the currently occupied set. No dispatch or worker authority.
"""
from collections import Counter
from services.fabric.msc_plan_approval import expiry

def pending_tasks(con,*,now=None):
    from services.fabric import msc_autonomy_tasks as tasks
    from services.fabric import msc_autonomy_attempts as attempts

    # An acknowledgment without its original attempt cannot establish settlement.
    if con.execute("""SELECT 1 FROM cognitive_autonomy_attempt_acks k
        LEFT JOIN cognitive_autonomy_attempts a ON a.attempt_id=k.attempt_id
        WHERE a.attempt_id IS NULL LIMIT 1""").fetchone():
        raise ValueError("autonomy_resource_orphan_ack")
    registered={r[0] for r in con.execute("SELECT task_id FROM cognitive_autonomy_tasks LIMIT ?",(tasks.MAX_TASKS+1,))}
    if len(registered)>tasks.MAX_TASKS:
        raise ValueError("autonomy_resource_registry_limit")
    rows=con.execute("""SELECT a.task_id,a.attempt_id,k.attempt_id IS NOT NULL
        FROM cognitive_autonomy_attempts a LEFT JOIN cognitive_autonomy_attempt_acks k
        ON a.attempt_id=k.attempt_id ORDER BY a.task_id,a.generation LIMIT ?""",
        (tasks.MAX_TASKS*attempts.MAX_ATTEMPTS+1,)).fetchall()
    if len(rows)>tasks.MAX_TASKS*attempts.MAX_ATTEMPTS:
        raise ValueError("autonomy_resource_attempt_limit")
    counts=Counter()
    pending=set()
    for tid,aid,has_ack in rows:
        counts[tid]+=1
        if tid not in registered or counts[tid]>attempts.MAX_ATTEMPTS:
            raise ValueError("autonomy_resource_attempt_registry_invalid")
        pair=attempts.load(con,aid)
        if (pair is None or pair["start"]["task_id"]!=tid
            or (pair["ack"] is not None)!=bool(has_ack)):
            raise ValueError("autonomy_resource_attempt_binding_invalid")
        if now is not None and (expiry(pair["start"]["recorded_at"])>now
                or (pair["ack"] is not None and expiry(pair["ack"]["recorded_at"])>now)):
            raise PermissionError("autonomy_resource_attempt_clock_regressed")
        if pair["ack"] is None:
            pending.add(tid)
    return pending
