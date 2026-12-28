"""PR37-079: bounded instant, order and elapsed-duration verification."""
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fractions import Fraction
from services.fabric.msc_constraint_verification import digest, projection
from services.fabric.msc_numerical_verification import quantity, Unverified, rational_text

SCHEMA="MSC-TEMPORAL-CHECK-1.0"
FIELD="temporal_checks"
MAX_CHECKS=32
LOCAL=re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?")
OFFSET=re.compile(LOCAL.pattern+r"(?:Z|[+-][0-9]{2}:[0-9]{2})")
ZONE=re.compile(r"[A-Za-z0-9_+/-]{1,100}")

def instant(value):
    if type(value) is str and OFFSET.fullmatch(value):
        if not value.endswith("Z") and (int(value[-5:-3])>23 or int(value[-2:])>59):
            raise Unverified("invalid_utc_offset")
        if value.endswith("-00:00"):
            raise Unverified("unknown_utc_offset")
        return datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(timezone.utc)
    if type(value) is not dict or set(value) not in ({"local","zone"},{"local","zone","fold"}):
        raise Unverified("explicit_timezone_required")
    local,zone=value["local"],value["zone"]
    if (type(local) is not str or not LOCAL.fullmatch(local) or type(zone) is not str
            or not ZONE.fullmatch(zone) or zone.startswith("/") or ".." in zone.split("/")):
        raise Unverified("invalid_local_timestamp")
    if "fold" in value and (type(value["fold"]) is not int or value["fold"] not in (0,1)):
        raise Unverified("invalid_fold")
    naive=datetime.fromisoformat(local)
    tz=ZoneInfo(zone)
    choices={}
    for fold in (0,1):
        utc=naive.replace(tzinfo=tz,fold=fold).astimezone(timezone.utc)
        back=utc.astimezone(tz)
        if back.replace(tzinfo=None)==naive and back.fold==fold:
            choices[fold]=utc
    if not choices:
        raise Unverified("nonexistent_local_time")
    if len(choices)>1 and "fold" not in value:
        raise Unverified("ambiguous_local_time_requires_fold")
    selected=value.get("fold",0)
    if selected not in choices:
        raise Unverified("invalid_local_fold")
    return choices[selected]

def event(facts,key):
    if type(key) is not str or key==FIELD or key not in facts:
        raise Unverified("missing_event")
    return instant(facts[key])

def evaluate(spec,facts):
    if type(spec) is not dict or type(spec.get("operation")) is not str:
        raise Unverified("invalid_temporal_check")
    op=spec["operation"]
    expected={"operation","start","end","target"} if op=="duration" else {"operation","start","end"}
    if op not in {"duration","before","not_after"} or set(spec)!=expected:
        raise Unverified("unsupported_temporal_check")
    if spec["start"]==spec["end"]:
        raise Unverified("self_referential_event")
    start,end=event(facts,spec["start"]),event(facts,spec["end"])
    delta=end-start
    elapsed=Fraction(delta.days*86400+delta.seconds)+Fraction(delta.microseconds,1000000)
    details={"start_utc":start.isoformat(),"end_utc":end.isoformat(),"elapsed_seconds":rational_text(elapsed)}
    if op=="before":
        return elapsed>0,details
    if op=="not_after":
        return elapsed>=0,details
    if spec["target"] in (spec["start"],spec["end"]):
        raise Unverified("self_referential_duration")
    actual,dimension,_=quantity(facts,spec["target"])
    if dimension!="time":
        raise Unverified("duration_requires_time_unit")
    details["reported_seconds"]=rational_text(actual)
    return elapsed>=0 and actual==elapsed,details

def check(observations,facts):
    if type(observations) is not dict or type(facts) is not dict:
        raise ValueError("invalid_temporal_projection")
    specs=observations.get(FIELD,[])
    original=digest(specs)
    if type(specs) is not list or len(specs)>MAX_CHECKS or (FIELD in observations and not specs):
        specs=[None]
    rows=[]
    for i,spec in enumerate(specs):
        row={"index":i,"spec_sha256":digest(spec)}
        try:
            passed,details=evaluate(spec,facts)
            row.update(status="matched" if passed else "mismatch",details=details)
        except (ValueError,TypeError,OverflowError,ZoneInfoNotFoundError) as exc:
            row.update(status="unverified",reason=str(exc) if isinstance(exc,Unverified) else "invalid_timestamp_or_timezone")
        rows.append(row)
    return {"schema":SCHEMA,"specifications_sha256":original,"projection_sha256":digest(facts),
            "checks":rows,"review_hold":any(x["status"]!="matched" for x in rows),
            "elapsed_time_basis":"UTC","timezone_rules":"installed_zoneinfo",
            "all_temporal_claims_verified":False,"external_truth_verified":False,"grants_authority":False}

def verify_cycle_temporal(cycle):
    ev=cycle["evidence"]
    expected=check(cycle["observations"],projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"]))
    if expected!=ev["temporal_verification"]:
        raise ValueError("temporal_receipt_stale")
    return expected
