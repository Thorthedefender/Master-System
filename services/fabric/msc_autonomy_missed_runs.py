"""PR37-178: constant-work missed-slot policy; never replay an outage backlog."""
from datetime import timedelta
from services.fabric.msc_plan_approval import expiry
from services.fabric.msc_autonomy_modes import clock

POLICIES=frozenset({"coalesce_one","skip_missed"})
DEFAULT="coalesce_one"
DECISION_FIELDS=frozenset({"missed_run_policy","lag_microseconds","elapsed_full_intervals","due_slot_count","skipped_slot_count","nomination_disposition","catch_up_count","automatic_replay"})

def assess(definition,due_at,now):
    current=clock(now);due=expiry(due_at)
    interval=definition["interval_seconds"]
    policy=definition.get("missed_run_policy",DEFAULT)
    if type(policy) is not str or policy not in POLICIES or type(interval) is not int or interval<=0:
        raise ValueError("scheduler_missed_policy_invalid")
    if current<due:
        raise PermissionError("scheduler_not_due")
    delta=current-due
    lag_us=(delta.days*86400+delta.seconds)*1000000+delta.microseconds
    missed=lag_us//(interval*1000000)
    # A full elapsed interval means a backlog. Skip policy drops all due
    # slots in that case; normal on-time/within-interval ticks still nominate.
    skip=policy=="skip_missed" and missed>0
    return {"missed_run_policy":policy,"lag_microseconds":lag_us,
        "elapsed_full_intervals":missed,"due_slot_count":missed+1,
        "skipped_slot_count":missed+1 if skip else missed,
        "nomination_disposition":"SKIPPED_MISSED" if skip else "NOMINATED",
        "catch_up_count":0,"automatic_replay":False}

def verify_retained(definition,receipt):
    """Recompute every missed-slot decision from its historical definition and timestamps."""
    present=DECISION_FIELDS.intersection(receipt)
    if not present and "config_sha256" not in receipt:
        return False  # legacy nomination, not verified missed-slot evidence
    if present!=DECISION_FIELDS:
        raise ValueError("scheduler_missed_receipt_incomplete")
    expected=assess(definition,receipt["due_at"],expiry(receipt["nominated_at"]))
    if any(type(receipt[k]) is not type(v) or receipt[k]!=v for k,v in expected.items()):
        raise ValueError("scheduler_missed_receipt_mismatch")
    return True
