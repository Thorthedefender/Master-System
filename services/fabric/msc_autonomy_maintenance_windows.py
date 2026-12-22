"""PR37-179: explicit weekly local-time windows and bounded UTC exceptions."""
from datetime import timedelta
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry,ID
from services.fabric.msc_goal_normalization import digest

MAX_WINDOWS=16
MAX_EXCEPTIONS=16

def minute(value):
    if type(value) is not str or len(value)!=5 or value[2]!=":" or not value[:2].isascii() or not value[3:].isascii() or not value[:2].isdigit() or not value[3:].isdigit():
        raise ValueError("maintenance_time_invalid")
    h,m=int(value[:2]),int(value[3:])
    if h>23 or m>59:
        raise ValueError("maintenance_time_invalid")
    return h*60+m

def validate(policy):
    if type(policy) is not dict or set(policy)!={"timezone","weekly","exceptions"}:
        raise ValueError("maintenance_policy_invalid")
    zone=policy["timezone"]
    if type(zone) is not str or not 1<=len(zone)<=128 or zone.startswith(("/", "posix/", "right/")) or ".." in zone.split("/"):
        raise ValueError("maintenance_timezone_invalid")
    try:
        tz=ZoneInfo(zone)
    except (ZoneInfoNotFoundError,ValueError,OSError) as exc:
        raise ValueError("maintenance_timezone_invalid") from exc
    rows=policy["weekly"];exceptions=policy["exceptions"]
    if type(rows) is not list or len(rows)>MAX_WINDOWS or type(exceptions) is not list or len(exceptions)>MAX_EXCEPTIONS:
        raise ValueError("maintenance_policy_capacity")
    occupied=set()
    for row in rows:
        if type(row) is not dict or set(row)!={"weekday","start","end"} or type(row["weekday"]) is not int or not 0<=row["weekday"]<=6:
            raise ValueError("maintenance_window_invalid")
        start,end=minute(row["start"]),minute(row["end"])
        if start==end:
            raise ValueError("maintenance_window_empty_or_ambiguous")
        span=(end-start)%1440
        slots={(row["weekday"]*1440+start+i)%10080 for i in range(span)}
        if occupied&slots:
            raise ValueError("maintenance_window_overlap")
        occupied.update(slots)
    seen=set();ranges=[]
    for row in exceptions:
        if type(row) is not dict or set(row)!={"exception_id","start_at","end_at","allow"} or type(row["exception_id"]) is not str or not ID.fullmatch(row["exception_id"]) or type(row["allow"]) is not bool:
            raise ValueError("maintenance_exception_invalid")
        a,b=expiry(row["start_at"]),expiry(row["end_at"])
        if row["exception_id"] in seen or not a<b<=a+timedelta(hours=24) or any(a<y and x<b for x,y in ranges):
            raise ValueError("maintenance_exception_overlap_or_duration")
        seen.add(row["exception_id"]);ranges.append((a,b))
    return tz,occupied

def assess(definition,now):
    current=clock(now)
    if "maintenance_windows" not in definition:
        return {"allowed":True,"reason":"legacy_unrestricted","policy_sha256":None,"exception_id":None}
    policy=definition["maintenance_windows"];zone,slots=validate(policy)
    return _assess(policy,zone,slots,current)

def _assess(policy,zone,slots,current):
    local=current.astimezone(zone)
    slot=local.weekday()*1440+local.hour*60+local.minute
    allowed=slot in slots;reason="weekly_window" if allowed else "outside_window";eid=None
    for row in policy["exceptions"]:
        if expiry(row["start_at"])<=current<expiry(row["end_at"]):
            allowed=row["allow"];reason="explicit_allow" if allowed else "explicit_deny";eid=row["exception_id"]
            break
    return {"allowed":allowed,"reason":reason,"policy_sha256":digest(policy),"exception_id":eid,
        "local_time":local.isoformat(),"fold":local.fold,"timezone":policy["timezone"]}

def cap_lease(definition,now,until):
    """Short local review lease cannot cross a known closed window boundary."""
    current=clock(now);end=clock(until)
    if not current<end<=current+timedelta(seconds=30):
        raise ValueError("maintenance_lease_window_invalid")
    if "maintenance_windows" not in definition:
        return end
    policy=definition["maintenance_windows"];zone,slots=validate(policy)
    if not _assess(policy,zone,slots,current)["allowed"]:
        raise PermissionError("scheduler_outside_maintenance_window")
    boundaries={end}
    # TZif offsets/transitions have whole-second precision. Checking each
    # second over a maximum 30-second lease also covers historical offsets
    # not aligned to a UTC minute, and abrupt DST/offset changes.
    boundary=current.replace(microsecond=0)+timedelta(seconds=1)
    while boundary<end:
        boundaries.add(boundary)
        boundary+=timedelta(seconds=1)
    for row in policy["exceptions"]:
        for key in ("start_at","end_at"):
            at=expiry(row[key])
            if current<at<end:
                boundaries.add(at)
    for at in sorted(boundaries):
        if not _assess(policy,zone,slots,at)["allowed"]:
            return at
    return end

def require_allowed(definition,now):
    r=assess(definition,now)
    if not r["allowed"]:
        raise PermissionError("scheduler_outside_maintenance_window")
    return r


def require_continuous_lease(definition,now,until):
    """Fence a persisted lease against its exact exclusive maintenance boundary."""
    end=clock(until)
    if cap_lease(definition,now,end)!=end:
        raise PermissionError("maintenance_lease_boundary_changed")
    return end
