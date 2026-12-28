"""PR37-155: durable, server-configured schedule registry.

Nominations are local bookkeeping, never a worker claim or a dispatch.
Only the trusted internal coordinator may reconcile operator environment policy.
"""
from services.fabric.msc_autonomy_atomic import atomic
import json
import os
from datetime import timedelta
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_approval import unique,ID,HEX,expiry
from services.fabric.msc_autonomy_modes import clock,status as mode_status
from services.fabric.msc_autonomy_allowlist import ACTIONS,ALLOW
from services.fabric import msc_autonomy_cadence as cadence
from services.fabric import msc_autonomy_pause as admission
from services.fabric import msc_autonomy_missed_runs as missed_runs
from services.fabric import msc_autonomy_maintenance_windows as windows
from services.fabric.msc_autonomy_schedule_evidence import CadenceTimeline

SCHEMA="MSC-AUTONOMY-SCHEDULER-1.0"
ENV="MSC_MASTER_AUTONOMY_SCHEDULES"
MAX_SCHEDULES=32
MAX_REVISIONS=256
MAX_RETAINED_NOMINATIONS=4096
MIN_INTERVAL=cadence.MIN_INTERVAL
MAX_INTERVAL=cadence.MAX_INTERVAL
FIELDS={"schedule_id","owner","project","action","interval_seconds","enabled"}
DDL="""CREATE TABLE IF NOT EXISTS cognitive_autonomy_schedule_config(
    revision INTEGER PRIMARY KEY CHECK(revision BETWEEN 1 AND 256),
    receipt_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cognitive_autonomy_schedules(
    schedule_id TEXT PRIMARY KEY, owner TEXT NOT NULL, job_key TEXT NOT NULL UNIQUE,
    config_revision INTEGER NOT NULL REFERENCES cognitive_autonomy_schedule_config(revision),
    next_due TEXT NOT NULL, last_nomination_json TEXT, receipt_json TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_autonomy_schedule_due
    ON cognitive_autonomy_schedules(next_due,schedule_id);
CREATE TABLE IF NOT EXISTS cognitive_autonomy_nomination_history(
    schedule_id TEXT NOT NULL REFERENCES cognitive_autonomy_schedules(schedule_id),
    sequence INTEGER NOT NULL,receipt_json TEXT NOT NULL,
    PRIMARY KEY(schedule_id,sequence));""" + admission.DDL

def stamp(now):
    return clock(now).isoformat(timespec="microseconds")

def seal(r,key):
    return {**r,key:digest(r)}

def checked(raw,key):
    if type(raw) is not str or len(raw)>131072:
        raise ValueError("scheduler_receipt_limit")
    r=json.loads(raw,object_pairs_hook=unique)
    if (type(r) is not dict or r.get("schema")!=SCHEMA
        or r.get(key)!=digest({k:v for k,v in r.items() if k!=key})
        or r.get("execution_allowed") is not False or r.get("grants_authority") is not False):
        raise ValueError("scheduler_receipt_invalid")
    return r

def validate_rows(rows):
    if type(rows) is not list or len(rows)>MAX_SCHEDULES:
        raise ValueError("scheduler_policy_size_invalid")
    ids=set(); jobs=set()
    for r in rows:
        if type(r) is not dict or not FIELDS<=set(r) or not set(r)<=FIELDS|{"missed_run_policy","maintenance_windows","idle_only"}:
            raise ValueError("scheduler_definition_invalid")
        if any(type(r[k]) is not str or not ID.fullmatch(r[k]) for k in ("schedule_id","owner")):
            raise ValueError("scheduler_identity_invalid")
        if (r["project"]!="legacy-shared" or type(r["action"]) is not str or r["action"] not in ACTIONS
            or type(r["enabled"]) is not bool or type(r["interval_seconds"]) is not int
            or not MIN_INTERVAL<=r["interval_seconds"]<=MAX_INTERVAL):
            raise ValueError("scheduler_definition_invalid")
        if type(r.get("missed_run_policy",missed_runs.DEFAULT)) is not str or r.get("missed_run_policy",missed_runs.DEFAULT) not in missed_runs.POLICIES:
            raise ValueError("scheduler_missed_policy_invalid")
        if "maintenance_windows" in r:
            windows.validate(r["maintenance_windows"])
        if "idle_only" in r and (type(r["idle_only"]) is not bool or (r["idle_only"] and ACTIONS[r["action"]][4]!="metadata_read")):
            raise ValueError("scheduler_idle_definition_invalid")
        job=job_key(r)
        if r["schedule_id"] in ids or job in jobs:
            raise ValueError("scheduler_duplicate_identity_or_job")
        ids.add(r["schedule_id"]);jobs.add(job)
    cadence.assess(rows)
    return sorted(rows,key=lambda r:r["schedule_id"])

def job_key(r):
    return digest([r["project"],r["action"]])

def policy(environ=None):
    raw=(os.environ if environ is None else environ).get(ENV)
    try:
        if type(raw) is not str or len(raw)>32768:
            raise ValueError()
        return validate_rows(json.loads(raw,object_pairs_hook=unique))
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        raise PermissionError("scheduler_policy_unavailable") from None

def tx(con):
    if not con.in_transaction:
        raise RuntimeError("scheduler_transaction_required")

def genesis_config():
    return {"revision":0,"config_sha256":digest([SCHEMA,"genesis"]),"definitions":[]}

CONFIG_FIELDS={"schema","revision","previous_sha256","definitions","policy_sha256","changed_at",
    "execution_allowed","grants_authority","config_sha256"}
SCHEDULE_FIELDS={"schema","definition","config_revision","config_sha256","next_due","changed_at",
    "nomination_count","last_nomination_sha256","execution_allowed","grants_authority","schedule_sha256"}

def config_chain(con):
    previous=genesis_config()
    rows=con.execute("""SELECT revision,CASE WHEN typeof(receipt_json)='text'
        AND length(CAST(receipt_json AS BLOB))<=131072 THEN receipt_json END
        FROM cognitive_autonomy_schedule_config ORDER BY revision LIMIT 257""").fetchall()
    if len(rows)>MAX_REVISIONS:
        raise ValueError("scheduler_config_history_limit")
    identities={};jobs={};chain=[]
    for seq,raw in rows:
        r=checked(raw,"config_sha256")
        if (set(r) not in (CONFIG_FIELDS,CONFIG_FIELDS|{"impact_preview_sha256"})
            or ("impact_preview_sha256" in r and (type(r["impact_preview_sha256"]) is not str or not HEX.fullmatch(r["impact_preview_sha256"])))
            or seq!=previous["revision"]+1 or type(r["revision"]) is not int or r["revision"]!=seq or r["previous_sha256"]!=previous["config_sha256"]
            or r["definitions"]!=validate_rows(r["definitions"]) or r["policy_sha256"]!=digest(r["definitions"])):
            raise ValueError("scheduler_config_chain_invalid")
        if previous["revision"] and expiry(r["changed_at"])<expiry(previous["changed_at"]):
            raise ValueError("scheduler_config_clock_regressed")
        expiry(r["changed_at"])
        for d in r["definitions"]:
            sid=d["schedule_id"];job=job_key(d);identity=(d["owner"],job)
            if identities.get(sid,identity)!=identity or jobs.get(job,sid)!=sid:
                raise ValueError("scheduler_historical_identity_changed")
            identities[sid]=identity;jobs[job]=sid
        if len(identities)>MAX_SCHEDULES:
            raise ValueError("scheduler_historical_registry_capacity")
        previous=r;chain.append(r)
    return chain

def config(con):
    chain=config_chain(con)
    return chain[-1] if chain else genesis_config()

def schedule_row(con,sid):
    row=con.execute("""SELECT owner,job_key,config_revision,next_due,
        CASE WHEN typeof(last_nomination_json)='text' AND length(CAST(last_nomination_json AS BLOB))<=131072 THEN last_nomination_json END,
        CASE WHEN typeof(receipt_json)='text' AND length(CAST(receipt_json AS BLOB))<=131072 THEN receipt_json END,
        last_nomination_json IS NOT NULL FROM cognitive_autonomy_schedules WHERE schedule_id=?""",(sid,)).fetchone()
    if row is None:
        return None
    owner,job,revision,due,last_raw,raw,has_last=row
    r=checked(raw,"schedule_sha256")
    if (set(r) not in (SCHEDULE_FIELDS,SCHEDULE_FIELDS|{"history_start_sequence"})
        or r["definition"]["schedule_id"]!=sid or r["definition"]["owner"]!=owner or job_key(r["definition"])!=job
        or type(r["config_revision"]) is not int or r["config_revision"]!=revision or validate_rows([r["definition"]])!=[r["definition"]]
        or r["next_due"]!=due):
        raise ValueError("scheduler_row_binding_invalid")
    expiry(due)
    if type(r.get("nomination_count")) is not int or not 0<=r["nomination_count"]<=1000000:
        raise ValueError("scheduler_row_count_invalid")
    chain=config_chain(con)
    if not chain or revision!=chain[-1]["revision"]:
        raise ValueError("scheduler_registry_config_stale")
    config_receipt=chain[-1]
    defs=[d for d in config_receipt["definitions"] if d["schedule_id"]==sid]
    if (config_receipt["revision"]!=revision or config_receipt["config_sha256"]!=r["config_sha256"]
        or (defs!=[r["definition"]] if defs else r["definition"]["enabled"] is not False)):
        raise ValueError("scheduler_row_config_binding_invalid")
    if not defs:
        historical=None
        for historical_config in reversed(chain[:-1]):
            historical=next((d for d in historical_config["definitions"] if d["schedule_id"]==sid),None)
            if historical is not None:
                break
        if historical is None or r["definition"]!={**historical,"enabled":False}:
            raise ValueError("scheduler_row_tombstone_binding_invalid")
    last=checked(last_raw,"nomination_sha256") if has_last else None
    if last is not None:
        if (last["schedule_id"]!=sid or last["owner"]!=owner or last["job_key"]!=job
            or last["sequence"]!=r["nomination_count"] or r["last_nomination_sha256"]!=last["nomination_sha256"]
            or last["worker_claimed"] is not False or last["dispatch_performed"] is not False
            or type(last["sequence"]) is not int or last["sequence"]<1 or expiry(last["due_at"])>expiry(last["nominated_at"])
            or expiry(last["nominated_at"])>=expiry(due)
            or ("expires_at" in last and expiry(last["expires_at"])>expiry(due))):
            raise ValueError("scheduler_nomination_binding_invalid")
    elif r["nomination_count"]!=0 or r["last_nomination_sha256"] is not None:
        raise ValueError("scheduler_nomination_missing")
    timeline=CadenceTimeline(chain,sid)
    validate_history_head(con,r,last,timeline)
    timeline.finish(r)
    return r,last

def validate_history_head(con,r,last,timeline):
    sid=r["definition"]["schedule_id"];floor=r.get("history_start_sequence")
    n,lo,hi=con.execute("SELECT COUNT(*),MIN(sequence),MAX(sequence) FROM cognitive_autonomy_nomination_history WHERE schedule_id=?",(sid,)).fetchone()
    if floor is None:
        if n:
            raise ValueError("scheduler_unbound_nomination_history")
        if last is not None:
            timeline.consume(last,truncated_start=last["sequence"]>1)
        return
    if (type(floor) is not int or not 1<=floor<=r["nomination_count"] or last is None
        or n!=r["nomination_count"]-floor+1 or n>MAX_RETAINED_NOMINATIONS
        or (lo,hi)!=(floor,r["nomination_count"])):
        raise ValueError("scheduler_nomination_history_gap")
    previous=None;configs={}
    for seq,raw in con.execute("""SELECT sequence,CASE WHEN typeof(receipt_json)='text'
            AND length(CAST(receipt_json AS BLOB))<=131072 THEN receipt_json END
            FROM cognitive_autonomy_nomination_history WHERE schedule_id=? ORDER BY sequence""",(sid,)):
        receipt=checked(raw,"nomination_sha256")
        if (type(receipt.get("sequence")) is not int or receipt["sequence"]!=seq
            or receipt["schedule_id"]!=sid or receipt["owner"]!=r["definition"]["owner"]
            or receipt["job_key"]!=job_key(r["definition"])
            or receipt.get("worker_claimed") is not False or receipt.get("dispatch_performed") is not False
            or expiry(receipt["due_at"])>expiry(receipt["nominated_at"])):
            raise ValueError("scheduler_nomination_history_binding_invalid")
        revision=receipt.get("config_revision")
        if type(revision) is not int or not 1<=revision<=r["config_revision"]:
            raise ValueError("scheduler_nomination_history_config_invalid")
        if revision not in configs:
            cfg=timeline.configs[revision-1]
            definitions=[d for d in cfg["definitions"] if d["schedule_id"]==sid]
            if cfg["revision"]!=revision or len(definitions)!=1 or not definitions[0]["enabled"]:
                raise ValueError("scheduler_history_config_changed")
            configs[revision]=(cfg,definitions[0])
        cfg,d=configs[revision]
        if (expiry(receipt["nominated_at"])<expiry(cfg["changed_at"])
            or ("config_sha256" in receipt and (receipt["config_sha256"]!=cfg["config_sha256"]
                or receipt.get("definition_sha256")!=digest(d)
                or expiry(receipt["expires_at"])!=expiry(receipt["nominated_at"])+timedelta(seconds=d["interval_seconds"])))):
            raise ValueError("scheduler_history_config_changed")
        missed_runs.verify_retained(d,receipt)
        if previous is not None and (seq!=previous["sequence"]+1
            or receipt.get("previous_nomination_sha256")!=previous["nomination_sha256"]
            or expiry(receipt["due_at"])<=expiry(previous["nominated_at"])
            or receipt["config_revision"]<previous["config_revision"]):
            raise ValueError("scheduler_nomination_history_chain_invalid")
        timeline.consume(receipt,truncated_start=previous is None and floor>1)
        previous=receipt
    if previous!=last:
        raise ValueError("scheduler_nomination_history_head_changed")

def archive(con,sid,receipt):
    con.execute("INSERT INTO cognitive_autonomy_nomination_history VALUES(?,?,?)",
                (sid,receipt["sequence"],json.dumps(receipt,sort_keys=True)))

def historical_nomination(con,sid,sequence):
    if type(sequence) is not int or sequence<1:
        raise ValueError("scheduler_nomination_sequence_invalid")
    prior=schedule_row(con,sid)
    if prior is None:
        raise PermissionError("scheduler_unknown_schedule")
    r,last=prior
    row=con.execute("SELECT receipt_json FROM cognitive_autonomy_nomination_history WHERE schedule_id=? AND sequence=?",(sid,sequence)).fetchone()
    if row is None:
        if last is not None and last["sequence"]==sequence and r.get("history_start_sequence") is None:
            return last
        raise PermissionError("scheduler_historical_nomination_unavailable")
    n=checked(row[0],"nomination_sha256")
    if (n["schedule_id"],n["sequence"],n["owner"],n["job_key"])!=(sid,sequence,r["definition"]["owner"],job_key(r["definition"])):
        raise ValueError("scheduler_history_binding_invalid")
    if "config_sha256" in n:
        raw=con.execute("SELECT receipt_json FROM cognitive_autonomy_schedule_config WHERE revision=?",(n["config_revision"],)).fetchone()
        if raw is None:
            raise ValueError("scheduler_history_config_missing")
        cfg=checked(raw[0],"config_sha256")
        defs=[d for d in cfg["definitions"] if d["schedule_id"]==sid]
        if (cfg["config_sha256"]!=n["config_sha256"] or len(defs)!=1 or digest(defs[0])!=n["definition_sha256"]
            or not defs[0]["enabled"] or expiry(n["expires_at"])!=expiry(n["nominated_at"])+timedelta(seconds=defs[0]["interval_seconds"])):
            raise ValueError("scheduler_history_config_changed")
        if "maintenance_window" in n:
            window=n["maintenance_window"]
            if window!=windows.assess(defs[0],expiry(n["nominated_at"])) or window.get("allowed") is not True:
                raise ValueError("scheduler_history_window_binding_invalid")
        if defs[0].get("idle_only") is True:
            idle=n.get("idle_catalog")
            if (type(idle) is not dict or idle.get("definition_sha256")!=n["definition_sha256"]
                or idle.get("mode_sha256")!=n["mode_sha256"] or expiry(idle["grant_expires_at"])<=expiry(n["nominated_at"])
                or idle.get("execution_allowed") is not False or idle.get("grants_authority") is not False):
                raise ValueError("scheduler_history_idle_binding_invalid")
        if "nomination_disposition" in n:
            expected=missed_runs.assess(defs[0],n["due_at"],expiry(n["nominated_at"]))
            if any(n.get(k)!=v for k,v in expected.items()):
                raise ValueError("scheduler_history_missed_policy_changed")
        if sequence>r["history_start_sequence"]:
            raw=con.execute("SELECT receipt_json FROM cognitive_autonomy_nomination_history WHERE schedule_id=? AND sequence=?",(sid,sequence-1)).fetchone()
            if raw is None or checked(raw[0],"nomination_sha256")["nomination_sha256"]!=n["previous_nomination_sha256"]:
                raise ValueError("scheduler_history_predecessor_changed")
    if sequence<r["nomination_count"]:
        successor=con.execute("SELECT receipt_json FROM cognitive_autonomy_nomination_history WHERE schedule_id=? AND sequence=?",(sid,sequence+1)).fetchone()
        if successor is None or checked(successor[0],"nomination_sha256").get("previous_nomination_sha256")!=n["nomination_sha256"]:
            raise ValueError("scheduler_history_successor_changed")
    return n

def preview(con,*,environ=None):
    desired=policy(environ);old=config(con)
    ids=[r[0] for r in con.execute("SELECT schedule_id FROM cognitive_autonomy_schedules ORDER BY schedule_id LIMIT 33")]
    by_id={r["schedule_id"]:r for r in desired}
    # A removed definition remains a durable identity tombstone, not a reusable slot.
    historical={}
    for (raw,) in con.execute("SELECT receipt_json FROM cognitive_autonomy_schedule_config ORDER BY revision LIMIT 256"):
        for d in checked(raw,"config_sha256")["definitions"]:
            historical[d["schedule_id"]]=d
    if not set(historical)<=set(ids):
        raise ValueError("scheduler_registry_row_missing")
    if len(ids)>MAX_SCHEDULES or len(set(ids)|set(by_id))>MAX_SCHEDULES:
        raise PermissionError("scheduler_registry_capacity")
    rows=[];changes=[];jobs={}
    for sid in sorted(set(ids)|set(by_id)):
        prior=schedule_row(con,sid)
        if prior and (prior[0]["config_revision"]!=old["revision"] or prior[0]["config_sha256"]!=old["config_sha256"]):
            raise ValueError("scheduler_registry_config_stale")
        before=prior[0]["definition"] if prior else None
        if before is not None and (sid not in historical or (sid not in {d["schedule_id"] for d in old["definitions"]} and before!={**historical[sid],"enabled":False})):
            raise ValueError("scheduler_registry_tombstone_changed")
        after=by_id.get(sid)
        if before is not None and after is not None and (before["owner"],job_key(before))!=(after["owner"],job_key(after)):
            raise PermissionError("scheduler_owner_or_job_changed")
        effective=after or {**before,"enabled":False}
        key=job_key(effective)
        if key in jobs:
            raise PermissionError("scheduler_duplicate_job")
        jobs[key]=sid
        rows.append([sid,prior[0]["schedule_sha256"] if prior else None])
        change="add" if before is None else "remove_disable" if after is None else "unchanged" if before==after else "update"
        changes.append({"schedule_id":sid,"change":change,"previous_enabled":before["enabled"] if before else None,
            "next_enabled":effective["enabled"],"previous_interval_seconds":before["interval_seconds"] if before else None,
            "next_interval_seconds":effective["interval_seconds"],
            "previous_missed_run_policy":before.get("missed_run_policy",missed_runs.DEFAULT) if before else None,
            "next_missed_run_policy":effective.get("missed_run_policy",missed_runs.DEFAULT),
            "existing_due_time_preserved_if_unchanged":change=="unchanged"})
    result={"schema":SCHEMA,"config_revision":old["revision"],"config_sha256":old["config_sha256"],
        "desired_policy_sha256":digest(desired),"registry_sha256":digest(rows),"changes":changes,
        "cadence":cadence.assess(desired),"execution_allowed":False,"grants_authority":False}
    return seal(result,"preview_sha256")

@atomic
def reconcile(con,expected_revision,now,*,environ=None,expected_preview_sha256=None):
    """Apply only exact server policy; caller cannot supply schedules or owner."""
    tx(con); current=clock(now); desired=policy(environ); old=config(con)
    impact=preview(con,environ=environ)
    if impact["desired_policy_sha256"]!=digest(desired):
        raise PermissionError("scheduler_policy_changed_during_preview")
    if expected_preview_sha256 is not None and expected_preview_sha256!=impact["preview_sha256"]:
        raise PermissionError("scheduler_preview_stale")
    if type(expected_revision) is not int or old["revision"]!=expected_revision:
        raise PermissionError("scheduler_config_revision_changed")
    if old["revision"] and current<expiry(old["changed_at"]):
        raise PermissionError("scheduler_clock_regressed")
    if old["revision"] and old["definitions"]==desired:
        if policy(environ)!=desired or config(con)!=old or preview(con,environ=environ)!=impact:
            raise PermissionError("scheduler_noop_reconcile_changed")
        return old
    if old["revision"]>=MAX_REVISIONS:
        raise PermissionError("scheduler_config_history_limit")
    # Identity/job tombstones are retained; changing an owner's identity or
    # renaming a logical job must not reset its nomination history.
    ids=[r[0] for r in con.execute("SELECT schedule_id FROM cognitive_autonomy_schedules LIMIT 33")]
    if len(ids)>MAX_SCHEDULES or len(set(ids)|{r["schedule_id"] for r in desired})>MAX_SCHEDULES:
        raise PermissionError("scheduler_registry_capacity")
    revision=old["revision"]+1
    material={"schema":SCHEMA,"revision":revision,"previous_sha256":old["config_sha256"],
        "definitions":desired,"policy_sha256":digest(desired),"changed_at":stamp(current),
        "impact_preview_sha256":impact["preview_sha256"],
        "execution_allowed":False,"grants_authority":False}
    receipt=seal(material,"config_sha256")
    by_id={r["schedule_id"]:r for r in desired}
    changes=[]
    history_before=con.execute("SELECT schedule_id,sequence,receipt_json FROM cognitive_autonomy_nomination_history ORDER BY schedule_id,sequence LIMIT ?",(MAX_SCHEDULES*MAX_RETAINED_NOMINATIONS+1,)).fetchall()
    for sid in sorted(set(ids)|set(by_id)):
        prior=schedule_row(con,sid)
        if prior:
            previous,last=prior
            old_def=previous["definition"]
            definition=by_id.get(sid,{**old_def,"enabled":False})
            if (definition["owner"],job_key(definition))!=(old_def["owner"],job_key(old_def)):
                raise PermissionError("scheduler_owner_or_job_changed")
            if current<expiry(previous["changed_at"]) or (last and current<expiry(last["nominated_at"])):
                raise PermissionError("scheduler_clock_regressed")
            next_due=expiry(previous["next_due"]) if definition==old_def else max(expiry(previous["next_due"]),current+timedelta(seconds=definition["interval_seconds"]))
            count=previous["nomination_count"]; last_sha=previous["last_nomination_sha256"]
        else:
            definition=by_id[sid];last=None;count=0;last_sha=None
            if con.execute("SELECT 1 FROM cognitive_autonomy_schedules WHERE job_key=?",(job_key(definition),)).fetchone():
                raise PermissionError("scheduler_duplicate_job")
            next_due=current+timedelta(seconds=definition["interval_seconds"])
        floor=previous.get("history_start_sequence") if prior else None
        if prior and last is not None and floor is None:
            floor=last["sequence"]
        r=seal({"schema":SCHEMA,"definition":definition,"config_revision":revision,
            **({"history_start_sequence":floor} if floor is not None else {}),
            "config_sha256":receipt["config_sha256"],"next_due":stamp(next_due),"changed_at":stamp(current),
            "nomination_count":count,"last_nomination_sha256":last_sha,"execution_allowed":False,
            "grants_authority":False},"schedule_sha256")
        changes.append((sid,definition,prior,r))
    con.execute("INSERT INTO cognitive_autonomy_schedule_config VALUES(?,?)",(revision,json.dumps(receipt,sort_keys=True)))
    expected_archive_additions=set()
    for sid,definition,prior,r in changes:
        if prior:
            previous,last=prior
            if last is not None and previous.get("history_start_sequence") is None:
                archive(con,sid,last)
                expected_archive_additions.add((sid,last["sequence"]))
            if con.execute("UPDATE cognitive_autonomy_schedules SET config_revision=?,next_due=?,receipt_json=? WHERE schedule_id=? AND receipt_json=?",
                (revision,r["next_due"],json.dumps(r,sort_keys=True),sid,json.dumps(previous,sort_keys=True))).rowcount!=1:
                raise PermissionError("scheduler_reconcile_schedule_conflict")
        else:
            con.execute("INSERT INTO cognitive_autonomy_schedules VALUES(?,?,?,?,?,NULL,?)",
                (sid,definition["owner"],job_key(definition),revision,r["next_due"],json.dumps(r,sort_keys=True)))
    if config(con)!=receipt or {sid for (sid,) in con.execute("SELECT schedule_id FROM cognitive_autonomy_schedules LIMIT 33")}!={sid for sid,_,_,_ in changes} or any(schedule_row(con,sid)!=(r,prior[1] if prior else None) for sid,_,prior,r in changes):
        raise ValueError("scheduler_reconcile_readback")
    history_after=con.execute("SELECT schedule_id,sequence,receipt_json FROM cognitive_autonomy_nomination_history ORDER BY schedule_id,sequence LIMIT ?",(MAX_SCHEDULES*MAX_RETAINED_NOMINATIONS+1,)).fetchall()
    prior_history={(row[0],row[1]):row[2] for row in history_before}
    after_history={(row[0],row[1]):row[2] for row in history_after}
    if len(history_before)>MAX_SCHEDULES*MAX_RETAINED_NOMINATIONS or len(history_after)>MAX_SCHEDULES*MAX_RETAINED_NOMINATIONS or set(after_history)-set(prior_history)!=expected_archive_additions-set(prior_history) or any(after_history.get(k)!=v for k,v in prior_history.items()):
        raise ValueError("scheduler_reconcile_history_changed")
    if policy(environ)!=desired:
        raise PermissionError("scheduler_policy_changed_during_reconcile")
    return receipt

@atomic
def nominate(con,schedule_id,expected_config_revision,expected_schedule_sha256,now,*,environ=None):
    """CAS consumes one due slot, never creates/claims a worker. No catch-up burst."""
    tx(con);current=clock(now);admission.require_open(con);cfg=config(con)
    control=admission.load(con)
    desired=policy(environ)
    if type(expected_config_revision) is not int or cfg["revision"]!=expected_config_revision or cfg.get("policy_sha256")!=digest(desired):
        raise PermissionError("scheduler_config_stale")
    prior=schedule_row(con,schedule_id)
    if prior is None:
        raise PermissionError("scheduler_unknown_schedule")
    r,last=prior;definition=r["definition"]
    if (r["schedule_sha256"]!=expected_schedule_sha256 or r["config_revision"]!=cfg["revision"]
        or r["config_sha256"]!=cfg["config_sha256"] or definition not in desired or not definition["enabled"]):
        raise PermissionError("scheduler_schedule_stale_or_disabled")
    mode=mode_status(con,environ=environ,now=current)
    if definition["action"] not in ALLOW[mode["effective_mode"]]:
        raise PermissionError("scheduler_mode_denied")
    if current<expiry(r["changed_at"]) or current<expiry(r["next_due"]):
        raise PermissionError("scheduler_not_due_or_clock_regressed")
    if last and current<expiry(last["nominated_at"]):
        raise PermissionError("scheduler_clock_regressed")
    window=windows.require_allowed(definition,current)
    idle_receipt=None
    if definition.get("idle_only") is True:
        from services.fabric import msc_autonomy_idle_catalog as idle
        idle_receipt=idle.require_idle(con,definition,current,environ=environ)
    count=r["nomination_count"]+1
    if count>1000000:
        raise PermissionError("scheduler_nomination_limit")
    floor=r.get("history_start_sequence",last["sequence"] if last else count)
    if count-floor+1>MAX_RETAINED_NOMINATIONS:
        raise PermissionError("scheduler_nomination_history_capacity")
    receipt=seal({"schema":SCHEMA,"schedule_id":schedule_id,"owner":definition["owner"],
        "job_key":job_key(definition),"sequence":count,"config_revision":cfg["revision"],
        "schedule_sha256":r["schedule_sha256"],"due_at":r["next_due"],"nominated_at":stamp(current),
        "config_sha256":cfg["config_sha256"],"definition_sha256":digest(definition),
        "expires_at":stamp(current+timedelta(seconds=definition["interval_seconds"])),
        "previous_nomination_sha256":last["nomination_sha256"] if last else None,
        **missed_runs.assess(definition,r["next_due"],current),
        "maintenance_window":window,
        **({"idle_catalog":idle_receipt} if idle_receipt else {}),
        "mode_sha256":mode["mode_sha256"],"worker_claimed":False,"dispatch_performed":False,
        "execution_allowed":False,"grants_authority":False},"nomination_sha256")
    new=seal({**{k:v for k,v in r.items() if k!="schedule_sha256"},
        "next_due":stamp(current+timedelta(seconds=definition["interval_seconds"])),
        "nomination_count":count,"last_nomination_sha256":receipt["nomination_sha256"],"history_start_sequence":floor},"schedule_sha256")
    if con.execute("UPDATE cognitive_autonomy_schedules SET next_due=?,last_nomination_json=?,receipt_json=? WHERE schedule_id=? AND receipt_json=?",
        (new["next_due"],json.dumps(receipt,sort_keys=True),json.dumps(new,sort_keys=True),schedule_id,json.dumps(r,sort_keys=True))).rowcount!=1:
        raise PermissionError("scheduler_nomination_conflict")
    if last is not None and r.get("history_start_sequence") is None:
        archive(con,schedule_id,last)
    archive(con,schedule_id,receipt)
    if schedule_row(con,schedule_id)!=(new,receipt) or historical_nomination(con,schedule_id,count)!=receipt:
        raise ValueError("scheduler_nomination_readback")
    admission.require_open(con)
    if admission.load(con)!=control or config(con)!=cfg or windows.require_allowed(definition,current)!=window or policy(environ)!=desired or mode_status(con,environ=environ,now=current)!=mode:
        raise PermissionError("scheduler_policy_changed_during_nomination")
    return receipt


@atomic
def settle_missed(con,now,*,after="",limit=8,environ=None):
    """Consume only explicitly skip_missed backlog slots, never create tasks."""
    tx(con);current=clock(now)
    from services.fabric import msc_autonomy_pause as admission
    admission.require_open(con)
    if type(after) is not str or (after and not ID.fullmatch(after)) or type(limit) is not int or not 1<=limit<=32:
        raise ValueError("scheduler_missed_page_invalid")
    cfg=config(con);desired=policy(environ);control=admission.load(con)
    if cfg.get("policy_sha256")!=digest(desired):
        raise PermissionError("scheduler_config_stale")
    # An altered due-time index must not hide a missed slot. Verify bounded registry before filtering.
    preview(con,environ=environ)
    registered=con.execute("SELECT schedule_id FROM cognitive_autonomy_schedules LIMIT ?",(MAX_SCHEDULES+1,)).fetchall()
    if len(registered)>MAX_SCHEDULES:
        raise ValueError("scheduler_missed_registry_limit")
    for (sid,) in registered:
        schedule_row(con,sid)
    rows=con.execute("SELECT schedule_id FROM cognitive_autonomy_schedules WHERE schedule_id>? AND next_due<=? ORDER BY schedule_id LIMIT ?",(after,stamp(current),limit+1)).fetchall()
    skipped=[];held=[]
    for (sid,) in rows[:limit]:
        r,_=schedule_row(con,sid);d=r["definition"]
        if not d["enabled"] or d.get("missed_run_policy")!="skip_missed":
            continue
        if missed_runs.assess(d,r["next_due"],current)["nomination_disposition"]!="SKIPPED_MISSED":
            continue
        try:
            receipt=nominate(con,sid,cfg["revision"],r["schedule_sha256"],current,environ=environ)
        except PermissionError as exc:
            held.append({"schedule_id":sid,"reason":str(exc)});continue
        if (receipt["nomination_disposition"]!="SKIPPED_MISSED"
            or not missed_runs.verify_retained(d,receipt)
            or schedule_row(con,sid)[1]!=receipt):
            raise ValueError("scheduler_missed_settlement_mismatch")
        skipped.append(receipt)
    if admission.load(con)!=control or config(con)!=cfg or policy(environ)!=desired:
        raise PermissionError("scheduler_missed_settlement_context_changed")
    if any(historical_nomination(con,r["schedule_id"],r["sequence"])!=r for r in skipped):
        raise ValueError("scheduler_missed_batch_receipt_changed")
    return {"skipped":skipped,"held":held,"next_after":rows[limit-1][0] if len(rows)>limit else None,
            "task_created":False,"execution_allowed":False,"grants_authority":False}
