"""PR37-182: native local resource diagnosis candidates with hysteresis.

No worker, remediation, external probe or dispatch is authorized.
"""
from services.fabric.msc_autonomy_atomic import atomic
import json
from datetime import timedelta
from services.fabric import msc_autonomy_resource_admission as resources
from services.fabric import msc_autonomy_pause as pause
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock,status
from services.fabric.msc_plan_approval import expiry,HEX,unique
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-HEALTH-DIAGNOSIS-1.0"
MIN_SAMPLE_SECONDS=30
MAX_SAMPLE_GAP=120
COOLDOWN_SECONDS=300
MAX_SAMPLES=2048
METRICS=("cpu_headroom","memory_headroom","disk_headroom")
RECEIPT_FIELDS={"schema","sequence","previous_sha256","observed_at","sample","mode_sha256","control_sha256","state","events","execution_allowed","grants_authority","remediation_performed","worker_claimed","sample_sha256"}
# Bad below lower bound; recovered at or above upper bound.
THRESHOLDS={"cpu_headroom":(250,500),"memory_headroom":(256*resources.MIB,384*resources.MIB),
            "disk_headroom":(512*resources.MIB,768*resources.MIB)}
DDL="""CREATE TABLE IF NOT EXISTS cognitive_autonomy_health_samples(
    sequence INTEGER PRIMARY KEY CHECK(sequence BETWEEN 1 AND 2048),
    receipt_json TEXT NOT NULL);"""

def values(sample):
    resources.validate(sample)
    return {"cpu_headroom":sample["cpu_capacity_milli"]-sample["cpu_load_milli"],
            "memory_headroom":sample["memory_available_bytes"],"disk_headroom":sample["disk_free_bytes"]}

def initial():
    return {k:{"bad_streak":0,"good_streak":0,"active_diagnosis_id":None,"opened_at":None,"last_closed_at":None} for k in METRICS}

def advance(previous,sample,sequence,now,gap,mode_changed):
    state={k:dict(v) for k,v in previous.items()};events=[]
    for metric,value in values(sample).items():
        r=state[metric];low,high=THRESHOLDS[metric]
        if gap or mode_changed:
            r["bad_streak"]=r["good_streak"]=0
        r["bad_streak"]=min(2,r["bad_streak"]+1) if value<low else 0
        r["good_streak"]=min(2,r["good_streak"]+1) if value>=high else 0
        if r["active_diagnosis_id"] is not None and r["good_streak"]>=2:
            events.append({"metric":metric,"diagnosis_id":r["active_diagnosis_id"],"event":"RECOVERY_OBSERVED",
                "external_effect_verified":False})
            r.update(active_diagnosis_id=None,opened_at=None,last_closed_at=scheduler.stamp(now))
        elif r["active_diagnosis_id"] is None and r["bad_streak"]>=2:
            if r["last_closed_at"] is None or now>=expiry(r["last_closed_at"])+timedelta(seconds=COOLDOWN_SECONDS):
                pid=digest([SCHEMA,metric,sequence])
                r.update(active_diagnosis_id=pid,opened_at=scheduler.stamp(now))
                events.append({"metric":metric,"diagnosis_id":pid,"event":"DIAGNOSIS_PROPOSED",
                    "suggested_action":"inspect_runtime_contract","external_effect_verified":False})
    return state,events

def load(con):
    rows=con.execute("SELECT sequence,receipt_json FROM cognitive_autonomy_health_samples ORDER BY sequence LIMIT ?",(MAX_SAMPLES+1,)).fetchall()
    if len(rows)>MAX_SAMPLES:
        raise ValueError("autonomy_health_registry_limit")
    previous=None;state=initial()
    # Validate native admission histories before trusting sample context pins.
    from services.fabric import msc_autonomy_modes as modes
    modes.stored(con);pause.load(con)
    mode_rows=[json.loads(raw) for (raw,) in con.execute("SELECT receipt_json FROM cognitive_autonomy_modes ORDER BY revision")]
    control_rows=[pause.genesis()]+[json.loads(raw) for (raw,) in con.execute("SELECT receipt_json FROM cognitive_autonomy_admission_controls ORDER BY revision")]
    mode_pins={r["mode_sha256"]:r for r in mode_rows};control_pins={r["control_sha256"]:r for r in control_rows}
    for seq,raw in rows:
        if len(raw)>65536:
            raise ValueError("autonomy_health_receipt_limit")
        r=json.loads(raw,object_pairs_hook=unique)
        if (type(r) is not dict or set(r) not in (RECEIPT_FIELDS,RECEIPT_FIELDS|{"measurement_source"}) or r.get("schema")!=SCHEMA
            or r.get("measurement_source","legacy_unspecified") not in ("native_host","supplied_sample","legacy_unspecified")
            or any(type(r.get(k)) is not str or not HEX.fullmatch(r[k]) for k in ("mode_sha256","control_sha256")) or seq!=(previous["sequence"]+1 if previous else 1)
            or type(r.get("sequence")) is not int or r.get("sequence")!=seq or r.get("previous_sha256")!=(previous["sample_sha256"] if previous else None)
            or r.get("sample_sha256")!=digest({k:v for k,v in r.items() if k!="sample_sha256"})
            or any(r.get(k) is not False for k in ("execution_allowed","grants_authority","remediation_performed","worker_claimed"))):
            raise ValueError("autonomy_health_receipt_invalid")
        if r["mode_sha256"] not in mode_pins or r["control_sha256"] not in control_pins:
            raise ValueError("autonomy_health_context_history_missing")
        at=expiry(r["observed_at"]);m=mode_pins[r["mode_sha256"]];c=control_pins[r["control_sha256"]]
        if (m["mode"]=="OFF" or not expiry(m["changed_at"])<=at<expiry(m["expires_at"]) or c["state"]!="OPEN"
            or (c["revision"] and expiry(c["changed_at"])>at)
            or any(x["revision"]>m["revision"] and expiry(x["changed_at"])<at for x in mode_rows)
            or any(x["revision"]>c["revision"] and expiry(x["changed_at"])<at for x in control_rows)):
            raise ValueError("autonomy_health_context_clock_invalid")
        delta=at-expiry(previous["observed_at"]) if previous else None
        if delta is not None and delta<timedelta(seconds=MIN_SAMPLE_SECONDS):
            raise ValueError("autonomy_health_sample_cadence_invalid")
        state,events=advance(state,r["sample"],seq,at,delta is None or delta>timedelta(seconds=MAX_SAMPLE_GAP),
                             previous is not None and (previous["mode_sha256"],previous["control_sha256"],previous.get("measurement_source","legacy_unspecified"))!=(r["mode_sha256"],r["control_sha256"],r.get("measurement_source","legacy_unspecified")))
        if (r["state"],r["events"])!=(state,events):
            raise ValueError("autonomy_health_state_mismatch")
        previous=r
    return previous

@atomic
def record(con,now,*,environ=None,sample=None):
    scheduler.tx(con);current=clock(now);pause.require_open(con)
    mode=status(con,environ=environ,now=current)
    if mode["effective_mode"]=="OFF":
        raise PermissionError("autonomy_health_mode_denied")
    control=pause.load(con)
    if control["revision"] and current<expiry(control["changed_at"]):
        raise PermissionError("autonomy_health_clock_regressed")
    old=load(con)
    seq=old["sequence"]+1 if old else 1
    delta=current-expiry(old["observed_at"]) if old else None
    if delta is not None and delta<timedelta(seconds=MIN_SAMPLE_SECONDS):
        raise PermissionError("autonomy_health_sample_too_soon_or_clock_regressed")
    if seq>MAX_SAMPLES:
        raise PermissionError("autonomy_health_registry_capacity")
    actual=resources.measure(con) if sample is None else sample
    if load(con)!=old or status(con,environ=environ,now=current)!=mode or pause.load(con)!=control:
        raise PermissionError("autonomy_health_measurement_context_changed")
    source="native_host" if sample is None else "supplied_sample"
    state,events=advance(old["state"] if old else initial(),actual,seq,current,delta is None or delta>timedelta(seconds=MAX_SAMPLE_GAP),
                         old is not None and (old["mode_sha256"],old["control_sha256"],old.get("measurement_source","legacy_unspecified"))!=(mode["mode_sha256"],control["control_sha256"],source))
    material={"schema":SCHEMA,"sequence":seq,"previous_sha256":old["sample_sha256"] if old else None,
        "observed_at":scheduler.stamp(current),"sample":dict(actual),"mode_sha256":mode["mode_sha256"],"control_sha256":control["control_sha256"],
        "measurement_source":source,
        "state":state,"events":events,"execution_allowed":False,"grants_authority":False,
        "remediation_performed":False,"worker_claimed":False}
    r={**material,"sample_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_autonomy_health_samples VALUES(?,?)",(seq,json.dumps(r,sort_keys=True)))
    if load(con)!=r:
        raise ValueError("autonomy_health_persistence_invalid")
    if status(con,environ=environ,now=current)!=mode or pause.load(con)!=control:
        raise PermissionError("autonomy_health_measurement_context_changed")
    return r

def inventory(con,now=None,*,environ=None):
    scheduler.tx(con);r=load(con);state=r["state"] if r else initial()
    freshness={}
    if now is not None:
        current=clock(now);mode=status(con,environ=environ,now=current);control=pause.load(con)
        if r and current<expiry(r["observed_at"]):
            raise PermissionError("autonomy_health_clock_regressed")
        fresh=bool(r and current-expiry(r["observed_at"])<=timedelta(seconds=MAX_SAMPLE_GAP)
            and mode["effective_mode"]!="OFF" and control["state"]=="OPEN"
            and (r["mode_sha256"],r["control_sha256"])==(mode.get("mode_sha256"),control["control_sha256"]))
        freshness={"current_sample_verified":fresh,"latest_observed_at":r["observed_at"] if r else None,
            "measurement_source":r.get("measurement_source","legacy_unspecified") if r else None,
            "current_native_measurement":bool(fresh and r.get("measurement_source")=="native_host"),
            "currently_confirmed_metrics":[k for k,v in state.items() if fresh and v["active_diagnosis_id"] and v["bad_streak"]>=2],
            "diagnosis_actionable":False,"sample_status":"current" if fresh else "stale_or_unavailable"}
    return {**freshness,"schema":SCHEMA,"latest_sample_sha256":r["sample_sha256"] if r else None,
        "active":[{"metric":k,"diagnosis_id":v["active_diagnosis_id"],"opened_at":v["opened_at"],
                   "suggested_action":"inspect_runtime_contract"} for k,v in state.items() if v["active_diagnosis_id"]],
        "execution_allowed":False,"grants_authority":False,"remediation_performed":False}
