"""PR37-181: bounded, evidence-pinned curiosity suggestions only."""
from services.fabric.msc_autonomy_atomic import atomic
import json
from datetime import timedelta
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_pause as pause
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock,status
from services.fabric.msc_autonomy_allowlist import OBSERVE
from services.fabric.msc_plan_approval import expiry,HEX,unique
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-CURIOSITY-1.0"
MAX_PROPOSALS=512
MAX_PER_HOUR=4
KINDS=frozenset({"contract_review","feature_review","runtime_review"})
ACTION={"contract_review":"inspect_component_contracts","feature_review":"inspect_feature_matrix","runtime_review":"inspect_runtime_contract"}
DDL="""CREATE TABLE IF NOT EXISTS cognitive_autonomy_curiosity(
    proposal_id TEXT PRIMARY KEY,task_id TEXT NOT NULL REFERENCES cognitive_autonomy_tasks(task_id),
    created_at TEXT NOT NULL,receipt_json TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_autonomy_curiosity_time ON cognitive_autonomy_curiosity(created_at,proposal_id);"""

def load(con,pid):
    row=con.execute("SELECT task_id,created_at,receipt_json FROM cognitive_autonomy_curiosity WHERE proposal_id=?",(pid,)).fetchone()
    if row is None:
        raise PermissionError("autonomy_curiosity_missing")
    tid,at,raw=row
    if len(raw)>65536:
        raise ValueError("autonomy_curiosity_receipt_limit")
    r=json.loads(raw,object_pairs_hook=unique);task=tasks.load(con,tid)
    fields={"schema","proposal_id","task_id","nomination_sha256","project","owner","evidence_sha256","kind","suggested_action","mode_sha256","evidence_revision","evidence_event_sha256","created_at","status","execution_allowed","grants_authority","data_access_allowed","task_created","invocation_allowed","receipt_sha256"}
    if (type(r) is not dict or set(r) not in (fields,fields|{"source_review"}) or r.get("schema")!=SCHEMA or (r.get("proposal_id"),r.get("task_id"),r.get("created_at"))!=(pid,tid,at)
        or r.get("nomination_sha256")!=task["nomination_sha256"] or r.get("project")!=task["project"] or r.get("owner")!=task["owner"]
        or r.get("status")!="SUGGESTION_ONLY" or r.get("kind") not in KINDS or r.get("suggested_action")!=ACTION[r["kind"]]
        or pid!=proposal_identity(tid,r["kind"],r["evidence_sha256"],r.get("source_review"))
        or r.get("receipt_sha256")!=digest({k:v for k,v in r.items() if k!="receipt_sha256"})
        or any(r.get(k) is not False for k in ("execution_allowed","grants_authority","data_access_allowed","task_created","invocation_allowed"))):
        raise ValueError("autonomy_curiosity_receipt_invalid")
    from services.fabric import msc_autonomy_modes as modes
    modes.stored(con)
    historical_modes=[json.loads(raw) for (raw,) in con.execute("SELECT receipt_json FROM cognitive_autonomy_modes ORDER BY revision")]
    mode_at=expiry(r["created_at"])
    eligible=[m for m in historical_modes if expiry(m["changed_at"])<=mode_at and m["mode_sha256"]==r.get("mode_sha256")]
    if len(eligible)!=1 or eligible[0]["mode"] not in ("PROPOSE","SCOPED_EXECUTE") or mode_at>=expiry(eligible[0]["expires_at"]) or any(expiry(m["changed_at"])<mode_at and m["revision"]>eligible[0]["revision"] for m in historical_modes):
        raise ValueError("autonomy_curiosity_mode_origin_invalid")
    if type(r.get("evidence_revision")) is not int or not 1<=r["evidence_revision"]<=task["revision"]:
        raise ValueError("autonomy_curiosity_evidence_revision_invalid")
    event=con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? AND revision=?",(tid,r["evidence_revision"])).fetchone()
    if event is None or tasks.verify(event[0],"event_sha256")["event_sha256"]!=r["evidence_event_sha256"]:
        raise ValueError("autonomy_curiosity_evidence_event_changed")
    historical=tasks.at_revision(con,tid,r["evidence_revision"])
    if (historical["task_sha256"]!=r["evidence_sha256"] or historical["mode_sha256"]!=r["mode_sha256"]
        or not expiry(historical["changed_at"])<=expiry(at)<expiry(historical["expires_at"])
        or r.get("status")!="SUGGESTION_ONLY"):
        raise ValueError("autonomy_curiosity_historical_evidence_invalid")
    successor=con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? AND revision=?",(tid,r["evidence_revision"]+1)).fetchone()
    if successor and expiry(at)>expiry(tasks.verify(successor[0],"event_sha256")["changed_at"]):
        raise ValueError("autonomy_curiosity_proposal_after_evidence_end")
    if historical["state"] not in ("QUEUED","HELD","RESERVED") or historical["action"] not in OBSERVE:
        raise ValueError("autonomy_curiosity_evidence_state_invalid")
    if "source_review" in r and r["source_review"]!=review_evidence(con,historical,r["source_review"]["attempt_id"],expiry(at)):
        raise ValueError("autonomy_curiosity_review_evidence_changed")
    return r

def proposal_identity(tid,kind,evidence,source):
    return digest([SCHEMA,tid,kind,evidence]+([source["ack_sha256"]] if source else []))

def review_evidence(con,task,aid,now):
    from services.fabric import msc_autonomy_attempts as attempts
    pair=attempts.load(con,aid)
    if pair is None:
        raise ValueError("autonomy_curiosity_review_evidence_missing")
    start,ack=pair["start"],pair["ack"]
    if (start["task_id"]!=task["task_id"] or start["task_revision"]>=task["revision"]
        or ack is None or ack["reason"]!="review_recorded"
        or expiry(ack["recorded_at"])>min(now,expiry(task["changed_at"]))):
        raise ValueError("autonomy_curiosity_review_evidence_invalid")
    return {"attempt_id":aid,"start_sha256":start["receipt_sha256"],"ack_sha256":ack["receipt_sha256"]}

@atomic
def propose(con,tid,expected_task_sha256,kind,now,*,environ=None,review_attempt_id=None):
    scheduler.tx(con);current=clock(now);pause.require_open(con)
    control=pause.load(con)
    if type(kind) is not str or kind not in KINDS or type(expected_task_sha256) is not str or not HEX.fullmatch(expected_task_sha256):
        raise PermissionError("autonomy_curiosity_unapproved_suggestion")
    mode=status(con,environ=environ,now=current)
    if mode["effective_mode"] not in ("PROPOSE","SCOPED_EXECUTE"):
        raise PermissionError("autonomy_curiosity_mode_denied")
    task=tasks.load(con,tid)
    if task["task_sha256"]!=expected_task_sha256 or task["action"] not in OBSERVE or task["state"] not in ("QUEUED","HELD","RESERVED"):
        raise PermissionError("autonomy_curiosity_evidence_changed")
    tasks.require_current(con,task,current,environ)
    tasks.require_no_pending_attempt(con,task["schedule_id"])
    source=review_evidence(con,task,review_attempt_id,current) if review_attempt_id is not None else None
    pid=proposal_identity(tid,kind,expected_task_sha256,source)
    rows=con.execute("SELECT proposal_id FROM cognitive_autonomy_curiosity ORDER BY created_at,proposal_id LIMIT ?",(MAX_PROPOSALS+1,)).fetchall()
    if len(rows)>MAX_PROPOSALS:
        raise ValueError("autonomy_curiosity_registry_limit")
    recent=0;existing=None
    for (other,) in rows:
        r=load(con,other);at=expiry(r["created_at"])
        if current<at:
            raise PermissionError("autonomy_curiosity_clock_regressed")
        if other==pid:
            existing=r
        if at>current-timedelta(hours=1):
            recent+=1
    if existing is not None:
        if pause.load(con)!=control or status(con,environ=environ,now=current)!=mode or tasks.load(con,tid)!=task:
            raise PermissionError("autonomy_curiosity_admission_changed")
        return existing
    if len(rows)>=MAX_PROPOSALS or recent>=MAX_PER_HOUR:
        raise PermissionError("autonomy_curiosity_budget_exhausted")
    material={"schema":SCHEMA,"proposal_id":pid,"task_id":tid,"nomination_sha256":task["nomination_sha256"],
        "project":task["project"],"owner":task["owner"],"evidence_sha256":expected_task_sha256,
        "kind":kind,"suggested_action":ACTION[kind],"mode_sha256":mode["mode_sha256"],
        "evidence_revision":task["revision"],"evidence_event_sha256":task["last_event_sha256"],
        **({"source_review":source} if source is not None else {}),
        "created_at":scheduler.stamp(current),"status":"SUGGESTION_ONLY","execution_allowed":False,
        "grants_authority":False,"data_access_allowed":False,"task_created":False,"invocation_allowed":False}
    r={**material,"receipt_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_autonomy_curiosity VALUES(?,?,?,?)",(pid,tid,r["created_at"],json.dumps(r,sort_keys=True)))
    if load(con,pid)!=r:
        raise ValueError("autonomy_curiosity_persistence_invalid")
    pause.require_open(con)
    if pause.load(con)!=control or status(con,environ=environ,now=current)!=mode or tasks.load(con,tid)!=task:
        raise PermissionError("autonomy_curiosity_admission_changed")
    return r

@atomic
def discover(con,now,*,after="",limit=8,environ=None):
    """Generate bounded catalog suggestions from retained local review acknowledgments."""
    from services.fabric import msc_autonomy_attempts as attempts
    scheduler.tx(con);current=clock(now);pause.require_open(con)
    if status(con,environ=environ,now=current)["effective_mode"] not in ("PROPOSE","SCOPED_EXECUTE"):
        raise PermissionError("autonomy_curiosity_mode_denied")
    if type(after) is not str or (after and not HEX.fullmatch(after)) or type(limit) is not int or not 1<=limit<=32:
        raise ValueError("autonomy_curiosity_discovery_page_invalid")
    rows=con.execute("SELECT task_id FROM cognitive_autonomy_tasks WHERE task_id>? AND state IN ('QUEUED','HELD') ORDER BY task_id LIMIT ?",(after,limit+1)).fetchall()
    proposals=[];held=[]
    followup={"inspect_runtime_contract":"contract_review","inspect_component_contracts":"feature_review","inspect_feature_matrix":"runtime_review"}
    for (tid,) in rows[:limit]:
        task=tasks.load(con,tid)
        if task["action"] not in followup:
            continue
        ids=con.execute("SELECT attempt_id FROM cognitive_autonomy_attempts WHERE task_id=? ORDER BY generation LIMIT ?",(tid,attempts.MAX_ATTEMPTS+1)).fetchall()
        if len(ids)>attempts.MAX_ATTEMPTS:
            raise ValueError("autonomy_curiosity_attempt_limit")
        if not ids:
            continue
        latest=attempts.load(con,ids[-1][0])
        if latest is None or latest["ack"] is None or latest["ack"]["reason"]!="review_recorded":
            continue
        if current<expiry(latest["ack"]["recorded_at"]):
            raise PermissionError("autonomy_curiosity_clock_regressed")
        try:
            tasks.require_no_pending_attempt(con,task["schedule_id"])
            proposals.append(propose(con,tid,task["task_sha256"],followup[task["action"]],current,environ=environ,review_attempt_id=ids[-1][0]))
        except PermissionError as exc:
            held.append({"task_id":tid,"reason":str(exc)})
    return {"proposals":proposals,"held":held,"next_after":rows[limit-1][0] if len(rows)>limit else None,
            "task_created":False,"execution_allowed":False,"grants_authority":False}

def page(con,*,after="",limit=8):
    scheduler.tx(con)
    if type(after) is not str or (after and not HEX.fullmatch(after)) or type(limit) is not int or not 1<=limit<=32:
        raise ValueError("autonomy_curiosity_page_invalid")
    if con.execute("SELECT COUNT(*) FROM (SELECT proposal_id FROM cognitive_autonomy_curiosity LIMIT ?)",(MAX_PROPOSALS+1,)).fetchone()[0]>MAX_PROPOSALS:
        raise ValueError("autonomy_curiosity_registry_limit")
    rows=con.execute("SELECT proposal_id FROM cognitive_autonomy_curiosity WHERE proposal_id>? ORDER BY proposal_id LIMIT ?",(after,limit+1)).fetchall()
    return {"items":[load(con,pid) for (pid,) in rows[:limit]],"next_after":rows[limit-1][0] if len(rows)>limit else None,
        "execution_allowed":False,"grants_authority":False}
