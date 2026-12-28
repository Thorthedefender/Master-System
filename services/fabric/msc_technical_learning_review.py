"""Permission-scoped technical learning observations, not automatic learning effects.

Only exact operator-granted structured technical lessons may be submitted.
An observation receipt is an attestation, not independent proof of correctness.
No person profiles, behavioral predictions, free-text lessons or native config writes.
"""
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import math
import os
import sqlite3

from services.identity.msc_identity_enrollment import opaque, fields, digest, stamp

SCHEMA="MSC-TECHNICAL-LEARNING-1.0"
ACTIONS={"submit","view","review","configure","rollback","feedback","automation","retry"}
LESSONS={"check_dependency","verify_version","inspect_failed_build","review_timeout","review_batch_limit"}
REASONS={"technical_error","ambiguity","policy_hold","owner_review"}
KINDS={"service","package","artifact"}
KEY_FIELDS={"source_id","source_revision","occurrence_id"}
PARAMETERS={"review_timeout":(1,60,10),"review_batch_limit":(1,25,5)}
FIXTURE="technical-review-sandbox-v1"
MAX_ATTEMPTS=3
MAX_BATCH=20


@dataclass(frozen=True)
class LearningScope:
    project:str
    principal:str
    actions:frozenset
    grants:dict

    def require(self,action):
        if action not in self.actions:
            raise PermissionError("learning_action_denied")


def lesson(value):
    fields(value,{"subject","kind","lesson","reason"})
    subject=opaque(value["subject"])
    if value["kind"] not in KINDS or value["lesson"] not in LESSONS or value["reason"] not in REASONS:
        raise ValueError("unsupported_technical_lesson")
    return (subject,value["kind"],value["lesson"],value["reason"])


def authorize(header,project):
    project=opaque(project)
    if not isinstance(header,str) or not header.startswith("Bearer ") or not 32<=len(header[7:])<=4096:
        raise PermissionError("learning_auth_required")
    token=hashlib.sha256(header[7:].encode()).hexdigest()
    try:
        grants=json.loads(os.getenv("MSC_TECHNICAL_LEARNING_GRANTS","[]"))
        if not isinstance(grants,list) or len(grants)>100:
            raise ValueError()
        matches=[g for g in grants if isinstance(g,dict) and g.get("project")==project and
            isinstance(g.get("token_sha256"),str) and hmac.compare_digest(g["token_sha256"],token)]
        if len(matches)!=1:
            raise PermissionError("learning_auth_required")
        g=matches[0]
        principal=opaque(g["principal"])
        if not isinstance(g["actions"],list) or any(a not in ACTIONS for a in g["actions"]):
            raise ValueError()
        if not isinstance(g["observations"],list) or len(g["observations"])>1000:
            raise ValueError()
        observations={}
        for o in g["observations"]:
            fields(o,KEY_FIELDS|{"lesson","permission_ref","evidence_receipt","retain_until"},
                {"confidence","impact","proposed_value","urgency","supersedes_revision","feedback_receipt","automation_allowed"})
            key=tuple(opaque(o[k]) for k in ("source_id","source_revision","occurrence_id"))
            if key in observations:
                raise ValueError()
            from datetime import date
            expiry=o["retain_until"]
            if not isinstance(expiry,str) or date.fromisoformat(expiry).isoformat()!=expiry:
                raise ValueError()
            observations[key]={"lesson":lesson(o["lesson"]),"permission_digest":digest(opaque(o["permission_ref"])),
                "evidence_digest":digest(opaque(o["evidence_receipt"])),"retain_until":expiry}
            # Keep legacy grant fingerprints stable if optional fields are absent.
            for name in ("confidence","impact","proposed_value","urgency","supersedes_revision","automation_allowed"):
                if name in o:
                    value=o[name]
                    if name=="confidence" and (type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=1):
                        value="invalid"
                    elif name=="supersedes_revision":
                        value=opaque(value)
                        if value==key[1]:
                            raise ValueError("self_supersession")
                    elif name=="urgency" and value not in ("routine","urgent"):
                        raise ValueError("invalid_urgency")
                    elif name=="automation_allowed" and type(value) is not bool:
                        raise ValueError("invalid_automation_permission")
                    elif name=="impact" and value not in ("read_only","configuration","unknown"):
                        value="unknown"
                    elif name=="proposed_value" and type(value) is not int:
                        value="invalid"
                    observations[key][name]=value
            if "feedback_receipt" in o:
                observations[key]["feedback_digest"]=digest(opaque(o["feedback_receipt"]))
        return LearningScope(project,principal,frozenset(g["actions"]),observations)
    except (ValueError,TypeError,KeyError,RecursionError):
        raise PermissionError("learning_grant_invalid") from None


def install(conn):
    conn.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS technical_learning_candidate(
            candidate_id TEXT PRIMARY KEY, project TEXT NOT NULL, principal TEXT NOT NULL,
            subject TEXT NOT NULL, kind TEXT NOT NULL, lesson TEXT NOT NULL,
            state TEXT NOT NULL, created_at TEXT NOT NULL, changed_at TEXT NOT NULL,
            UNIQUE(project,principal,subject,kind,lesson)
        );
        CREATE TABLE IF NOT EXISTS technical_learning_observation(
            project TEXT NOT NULL, principal TEXT NOT NULL, source_id TEXT NOT NULL,
            source_revision TEXT NOT NULL, occurrence_id TEXT NOT NULL,
            candidate_id TEXT NOT NULL, grant_digest TEXT NOT NULL, evidence_digest TEXT NOT NULL,
            reason TEXT NOT NULL, retain_until TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,source_id,source_revision,occurrence_id),
            FOREIGN KEY(candidate_id) REFERENCES technical_learning_candidate(candidate_id)
        );
        CREATE INDEX IF NOT EXISTS idx_technical_learning_observation_candidate
            ON technical_learning_observation(candidate_id);
        CREATE TABLE IF NOT EXISTS technical_learning_supersession(
            project TEXT NOT NULL, principal TEXT NOT NULL, source_id TEXT NOT NULL,
            occurrence_id TEXT NOT NULL, old_revision TEXT NOT NULL, new_revision TEXT NOT NULL,
            created_at TEXT NOT NULL, PRIMARY KEY(project,principal,source_id,occurrence_id,old_revision)
        );
        CREATE TABLE IF NOT EXISTS technical_learning_event(
            candidate_id TEXT NOT NULL, sequence INTEGER NOT NULL, event_type TEXT NOT NULL,
            evidence_digest TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(candidate_id,sequence),
            FOREIGN KEY(candidate_id) REFERENCES technical_learning_candidate(candidate_id)
        );
        CREATE TABLE IF NOT EXISTS technical_learning_receipt(
            project TEXT NOT NULL, principal TEXT NOT NULL, operation_key TEXT NOT NULL,
            request_digest TEXT NOT NULL, result_json TEXT NOT NULL,
            PRIMARY KEY(project,principal,operation_key)
        );
        CREATE TABLE IF NOT EXISTS technical_learning_config(
            project TEXT NOT NULL, principal TEXT NOT NULL, subject TEXT NOT NULL,
            parameter TEXT NOT NULL, version INTEGER NOT NULL, value INTEGER NOT NULL,
            PRIMARY KEY(project,principal,subject,parameter)
        );
        CREATE TABLE IF NOT EXISTS technical_learning_config_history(
            project TEXT NOT NULL, principal TEXT NOT NULL, subject TEXT NOT NULL,
            parameter TEXT NOT NULL, version INTEGER NOT NULL, old_value INTEGER NOT NULL,
            new_value INTEGER NOT NULL, candidate_id TEXT NOT NULL, action TEXT NOT NULL,
            created_at TEXT NOT NULL, PRIMARY KEY(project,principal,subject,parameter,version)
        );
        CREATE TABLE IF NOT EXISTS technical_learning_notification(
            notification_id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL, sequence INTEGER NOT NULL,
            created_at TEXT NOT NULL, UNIQUE(candidate_id,sequence),
            FOREIGN KEY(candidate_id,sequence) REFERENCES technical_learning_event(candidate_id,sequence)
        );
        CREATE TABLE IF NOT EXISTS technical_learning_feedback(
            feedback_id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL, grant_digest TEXT NOT NULL,
            config_version INTEGER NOT NULL, outcome TEXT NOT NULL, evidence_digest TEXT NOT NULL,
            created_at TEXT NOT NULL, FOREIGN KEY(candidate_id) REFERENCES technical_learning_candidate(candidate_id)
        );
        CREATE TABLE IF NOT EXISTS technical_learning_switch(
            project TEXT NOT NULL, principal TEXT NOT NULL, enabled INTEGER NOT NULL,
            revision INTEGER NOT NULL, changed_at TEXT NOT NULL, PRIMARY KEY(project,principal)
        );
        CREATE TABLE IF NOT EXISTS technical_learning_attempt(
            project TEXT NOT NULL, principal TEXT NOT NULL, source_id TEXT NOT NULL,
            source_revision TEXT NOT NULL, occurrence_id TEXT NOT NULL, grant_digest TEXT NOT NULL,
            attempts INTEGER NOT NULL, state TEXT NOT NULL, reason TEXT NOT NULL, changed_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,source_id,source_revision,occurrence_id,grant_digest)
        );
        COMMIT;
    """)


def _key(body):
    return tuple(opaque(body[k]) for k in ("source_id","source_revision","occurrence_id"))


def _grant(scope,key):
    if key not in scope.grants:
        raise PermissionError("learning_source_not_authorized")
    return scope.grants[key]


def _candidate_id(scope,grant):
    return "learn-"+digest([SCHEMA,scope.project,scope.principal,*grant["lesson"][:3]])


def _observation(c,scope,key,grant):
    row=c.execute("""SELECT o.*,a.subject,a.kind,a.lesson,a.state,a.created_at AS candidate_created_at
        FROM technical_learning_observation o JOIN technical_learning_candidate a ON a.candidate_id=o.candidate_id
        AND a.project=o.project AND a.principal=o.principal
        WHERE o.project=? AND o.principal=? AND o.source_id=? AND o.source_revision=? AND o.occurrence_id=?""",
        (scope.project,scope.principal,*key)).fetchone()
    if not row:
        return None
    r=dict(row)
    if (r["candidate_id"]!=_candidate_id(scope,grant) or r["grant_digest"]!=digest(grant)
        or r["evidence_digest"]!=grant["evidence_digest"] or r["retain_until"]!=grant["retain_until"]
        or (r["subject"],r["kind"],r["lesson"],r["reason"])!=grant["lesson"]):
        raise PermissionError("learning_observation_integrity_hold")
    return r


def submit(store,scope,body):
    scope.require("submit")
    fields(body,KEY_FIELDS|{"lesson","evidence_receipt","confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    key=_key(body)
    grant=_grant(scope,key)
    now=stamp()
    if now[:10]>=grant["retain_until"] or lesson(body["lesson"])!=grant["lesson"] or digest(opaque(body["evidence_receipt"]))!=grant["evidence_digest"]:
        raise PermissionError("learning_evidence_not_authorized")
    cid=_candidate_id(scope,grant)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        previous=_observation(c,scope,key,grant)
        if previous:
            return {"schema":SCHEMA,"candidate_id":cid,"observation_created":False,"state":previous["state"],
                "effect_applied":False}
        subject,kind,code,reason=grant["lesson"]
        prior=grant.get("supersedes_revision")
        existing=c.execute("""SELECT source_revision,candidate_id FROM technical_learning_observation o
            WHERE project=? AND principal=? AND source_id=? AND occurrence_id=? AND NOT EXISTS(
                SELECT 1 FROM technical_learning_supersession s WHERE s.project=o.project AND s.principal=o.principal
                AND s.source_id=o.source_id AND s.occurrence_id=o.occurrence_id AND s.old_revision=o.source_revision)""",
            (scope.project,scope.principal,key[0],key[2])).fetchall()
        if existing:
            if len(existing)!=1 or existing[0]["source_revision"]!=prior:
                raise ValueError("learning_explicit_supersession_required")
            old_key=(key[0],prior,key[2])
            if _observation(c,scope,old_key,_grant(scope,old_key)) is None:
                raise PermissionError("learning_prior_not_authorized")
            c.execute("INSERT INTO technical_learning_supersession VALUES(?,?,?,?,?,?,?)",
                (scope.project,scope.principal,key[0],key[2],prior,key[1],now))
            _append_event(c,existing[0]["candidate_id"],"evidence_superseded",digest(key),now)
            if existing[0]["candidate_id"]!=cid:
                c.execute("UPDATE technical_learning_candidate SET state='held',changed_at=? WHERE candidate_id=? AND state IN ('pending','accepted')",
                    (now,existing[0]["candidate_id"]))
        elif prior is not None:
            raise ValueError("learning_prior_missing")
        created=c.execute("INSERT OR IGNORE INTO technical_learning_candidate VALUES(?,?,?,?,?,?,?,?,?)",
            (cid,scope.project,scope.principal,subject,kind,code,"pending",now,now)).rowcount==1
        c.execute("INSERT INTO technical_learning_observation VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (scope.project,scope.principal,*key,cid,digest(grant),grant["evidence_digest"],reason,grant["retain_until"],now))
        # Changed evidence invalidates prior acceptance; decline/retirement
        # remain terminal. No automatic reapplication or reversal of config.
        if not created:
            c.execute("UPDATE technical_learning_candidate SET state='held',changed_at=? WHERE candidate_id=? AND state='accepted'",(now,cid))
        _append_event(c,cid,"observation_added",digest([key,grant]),now)
        if created:
            seq=_sequence(c,cid)
            c.execute("INSERT INTO technical_learning_notification VALUES(?,?,?,?)",
                ("notice-"+digest([cid,seq]),cid,seq,now))
        row=_observation(c,scope,key,grant)
        return {"schema":SCHEMA,"candidate_id":cid,"candidate_created":created,"observation_created":True,
            "state":row["state"],"effect_applied":False}


def _age(now,value):
    dt=datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("learning_timestamp_invalid")
    return max(0,(now-dt.astimezone(timezone.utc)).total_seconds())


def _age_profile(ages):
    ages=sorted(ages)
    if not ages:
        return {"oldest_seconds":None,"median_seconds":None,"p95_seconds":None}
    n=len(ages)
    median=ages[n//2] if n%2 else (ages[n//2-1]+ages[n//2])/2
    return {"oldest_seconds":ages[-1],"median_seconds":median,"p95_seconds":ages[math.ceil(.95*n)-1]}


def inventory(store,scope,after="",limit=50):
    scope.require("view")
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid_learning_limit")
    if after:
        opaque(after)
    now=datetime.now(timezone.utc)
    today=now.date().isoformat()
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        items={}
        reasons={}
        holds=0
        for key,grant in sorted(scope.grants.items()):
            if today>=grant["retain_until"]:
                continue
            try:
                row=_observation(c,scope,key,grant)
            except PermissionError:
                holds+=1
                continue
            if not row or _stale(c,scope,key):
                continue
            item=items.setdefault(row["candidate_id"],{"candidate_id":row["candidate_id"],"subject":row["subject"],
                "kind":row["kind"],"lesson":row["lesson"],"state":row["state"],"observations":[],
                "first_visible_observation_at":row["created_at"]})
            item["first_visible_observation_at"]=min(item["first_visible_observation_at"],row["created_at"])
            item["observations"].append({"source_id":key[0],"source_revision":key[1],"occurrence_id":key[2],
                "evidence_digest":row["evidence_digest"],"reason":row["reason"],"created_at":row["created_at"]})
            reasons[row["reason"]]=reasons.get(row["reason"],0)+1
        states={}
        ages=[]
        for item in items.values():
            state=item["state"]
            try:
                policy=_proposal(c,scope,item["candidate_id"],today,require_complete=False)
            except PermissionError:
                holds+=1
                item["policy"]={"eligible":False,"reason":"observation_integrity_hold","urgency":"routine"}
                item["effective_state"]="held"
                states["held"]=states.get("held",0)+1
                ages.append(_age(now,item["first_visible_observation_at"]))
                continue
            item["policy"]=policy["policy"]
            item["review_revision"]=policy["sequence"]
            if state=="accepted" and not _accepted_integrity(c,scope,policy):
                state="held"
                item["policy"]={**item["policy"],"eligible":False,"reason":"accepted_projection_mismatch"}
                holds+=1
            if state in ("pending","accepted") and not policy["eligible"]:
                state="held"
            item["effective_state"]=state
            states[state]=states.get(state,0)+1
            if state in ("pending","held"):
                ages.append(_age(now,item["first_visible_observation_at"]))
        ids=sorted(items,key=lambda k:(items[k]["effective_state"] not in ("pending","held"),
            items[k]["policy"]["urgency"]!="urgent",items[k]["first_visible_observation_at"],k))
        if after:
            if after not in ids:
                raise ValueError("learning_cursor_changed")
            ids=ids[ids.index(after)+1:]
        return {"schema":SCHEMA,"states":states,"active_review_count":states.get("pending",0)+states.get("held",0),
            "accepted_count":states.get("accepted",0),"retired_count":states.get("retired",0),
            "visible_observation_count":sum(len(x["observations"]) for x in items.values()),
            "reason_counts":reasons,"integrity_holds":holds,"age_profile":_age_profile(ages),
            "items":[items[k] for k in ids[:limit]],"next":ids[limit-1] if len(ids)>limit else None,
            "legacy_queue_count":None,"automatic_effects":0,"scope":"exact_current_grants"}


def _sequence(c,cid):
    return c.execute("SELECT COALESCE(MAX(sequence),0) FROM technical_learning_event WHERE candidate_id=?",(cid,)).fetchone()[0]


def _append_event(c,cid,event,evidence,now):
    seq=_sequence(c,cid)+1
    c.execute("INSERT INTO technical_learning_event VALUES(?,?,?,?,?)",(cid,seq,event,evidence,now))
    return seq


def _stale(c,scope,key):
    return c.execute("""SELECT 1 FROM technical_learning_supersession WHERE project=? AND principal=?
        AND source_id=? AND occurrence_id=? AND old_revision=?""",(scope.project,scope.principal,key[0],key[2],key[1])).fetchone() is not None


def _config(c,scope,subject,parameter):
    row=c.execute("SELECT version,value FROM technical_learning_config WHERE project=? AND principal=? AND subject=? AND parameter=?",
        (scope.project,scope.principal,subject,parameter)).fetchone()
    return (row["version"],row["value"]) if row else (0,PARAMETERS[parameter][2])


def evaluate(parameter,old,new):
    """Deterministic simulated review workload, not native host performance."""
    lo,hi,_=PARAMETERS[parameter]
    if type(new) is not int or not lo<=new<=hi:
        raise ValueError("learning_configuration_out_of_range")
    def metrics(value):
        if parameter=="review_batch_limit":
            return {"rounds_for_100_items":math.ceil(100/value),"max_items_per_round":value}
        durations=(1,2,4,8,12,20,40)
        return {"completed_fixture_items":sum(x<=value for x in durations),
            "timeout_fixture_items":sum(x>value for x in durations),"maximum_wait_seconds":value}
    return {"fixture":FIXTURE,"baseline":metrics(old),"candidate":metrics(new),"live_evaluation":False}


def _proposal(c,scope,cid,today,require_complete=True):
    cid=opaque(cid)
    candidate=c.execute("SELECT * FROM technical_learning_candidate WHERE candidate_id=? AND project=? AND principal=?",
        (cid,scope.project,scope.principal)).fetchone()
    if not candidate:
        raise PermissionError("learning_candidate_unavailable")
    candidate=dict(candidate)
    visible=[]
    for key,grant in scope.grants.items():
        if _candidate_id(scope,grant)!=cid or today>=grant["retain_until"] or _stale(c,scope,key):
            continue
        row=_observation(c,scope,key,grant)
        if row:
            visible.append((key,grant,row))
    if not visible:
        raise PermissionError("learning_candidate_unavailable")
    # Global decision cannot mutate an observation outside this exact scope.
    total=c.execute("""SELECT count(*) FROM technical_learning_observation o
        WHERE o.candidate_id=? AND o.retain_until>? AND NOT EXISTS(
            SELECT 1 FROM technical_learning_supersession s WHERE s.project=o.project AND s.principal=o.principal
            AND s.source_id=o.source_id AND s.occurrence_id=o.occurrence_id AND s.old_revision=o.source_revision)""",(cid,today)).fetchone()[0]
    complete=total==len(visible)
    if require_complete and not complete:
        raise PermissionError("learning_review_scope_incomplete")
    grants=[g for _,g,_ in visible]
    scores=[g.get("confidence") for g in grants]
    confidence_valid=all(type(x) in (int,float) and math.isfinite(x) and 0<=x<=1 for x in scores)
    impacts={g.get("impact","unknown") for g in grants}
    impact=next(iter(impacts)) if len(impacts)==1 else "unknown"
    parameter=candidate["lesson"] if candidate["lesson"] in PARAMETERS else None
    proposed={g.get("proposed_value") for g in grants}
    value=next(iter(proposed)) if len(proposed)==1 else None
    conflict=len(impacts)>1 or (parameter is not None and len(proposed)>1)
    # Separate candidates suggesting the same parameter for this subject share
    # a single logical ID; conflicting values are held inside that ID.
    eligible=True
    reason="explicit_review_required"
    if not complete:
        eligible,reason=False,"scope_incomplete"
    elif not confidence_valid:
        eligible,reason=False,"confidence_missing_or_invalid"
    elif conflict:
        eligible,reason=False,"conflicting_observations"
    elif impact=="unknown" or (impact=="configuration")!=(parameter is not None):
        eligible,reason=False,"impact_unknown_or_mismatch"
    elif any(g["lesson"][3] in ("ambiguity","policy_hold") for g in grants):
        eligible,reason=False,"protected_evidence_hold"
    elif impact=="configuration" and (type(value) is not int or not PARAMETERS[parameter][0]<=value<=PARAMETERS[parameter][1]):
        eligible,reason=False,"configuration_value_invalid"
    version,current=_config(c,scope,candidate["subject"],parameter) if parameter else (None,None)
    evaluation=evaluate(parameter,current,value) if eligible and parameter else None
    auto_allowed=bool(eligible and impact=="read_only" and all(g.get("automation_allowed") is True
        and g["lesson"][3]=="technical_error" for g in grants))
    sequence=_sequence(c,cid)
    policy={"eligible":eligible,"reason":reason,"confidence_valid":confidence_valid,
        "minimum_reported_confidence":min(scores) if confidence_valid else None,
        "impact":impact,"protected_review":True,"automation_eligible":auto_allowed,
        "automatic_effect_permitted":False,"urgency":"urgent" if any(g.get("urgency")=="urgent" for g in grants) else "routine"}
    return {"candidate":candidate,"sequence":sequence,"eligible":eligible,"policy":policy,
        "parameter":parameter,"proposed_value":value,"config_version":version,"current_value":current,
        "evaluation":evaluation,"evidence_digest":digest(sorted((list(k),digest(g)) for k,g,_ in visible))}


def _token(scope,p,action):
    return digest([SCHEMA,scope.project,scope.principal,p["candidate"]["candidate_id"],p["candidate"]["state"],
        p["sequence"],p["evidence_digest"],p["policy"],p["config_version"],p["current_value"],p["proposed_value"],action])


def _preview(c,scope,cid,action,today):
    if action not in ("accept","decline","hold","retire"):
        raise ValueError("invalid_learning_decision")
    p=_proposal(c,scope,cid,today)
    if action=="accept" and p["parameter"]:
        scope.require("configure")
    return {"schema":SCHEMA,"candidate_id":cid,"state":p["candidate"]["state"],"sequence":p["sequence"],
        "policy":p["policy"],"parameter":p["parameter"],"proposed_value":p["proposed_value"],
        "current_value":p["current_value"],"config_version":p["config_version"],"evaluation":p["evaluation"],
        "action":action,"preview_token":_token(scope,p,action),"native_effect":False}


def preview(store,scope,body):
    scope.require("review")
    fields(body,{"candidate_id","action"})
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        return _preview(c,scope,body["candidate_id"],body["action"],stamp()[:10])


def _receipt(c,scope,operation,request):
    row=c.execute("SELECT request_digest,result_json FROM technical_learning_receipt WHERE project=? AND principal=? AND operation_key=?",
        (scope.project,scope.principal,operation)).fetchone()
    if row:
        if row["request_digest"]!=request:
            raise ValueError("learning_operation_key_conflict")
        return {**json.loads(row["result_json"]),"idempotent_replay":True}
    return None


def _save_receipt(c,scope,operation,request,result):
    c.execute("INSERT INTO technical_learning_receipt VALUES(?,?,?,?,?)",
        (scope.project,scope.principal,operation,request,json.dumps(result,sort_keys=True,separators=(",",":"))))
    return {**result,"idempotent_replay":False}


def _write_config(c,scope,p,action,value,now):
    subject,parameter=p["candidate"]["subject"],p["parameter"]
    version,old=_config(c,scope,subject,parameter)
    evaluate(parameter,old,value)
    args=(scope.project,scope.principal,subject,parameter)
    c.execute("""INSERT INTO technical_learning_config VALUES(?,?,?,?,?,?)
        ON CONFLICT(project,principal,subject,parameter) DO UPDATE SET version=excluded.version,value=excluded.value""",
        (*args,version+1,value))
    c.execute("INSERT INTO technical_learning_config_history VALUES(?,?,?,?,?,?,?,?,?,?)",
        (*args,version+1,old,value,p["candidate"]["candidate_id"],action,now))
    return {"parameter":parameter,"old_value":old,"new_value":value,"version":version+1,"native_effect":False}


def _apply(c,scope,p,action,now):
    state=p["candidate"]["state"]
    if state not in ("pending","held"):
        raise ValueError("learning_candidate_not_reviewable")
    if action=="accept" and not p["eligible"]:
        raise ValueError("learning_candidate_requires_review")
    cid=p["candidate"]["candidate_id"]
    change=None
    if action=="accept" and p["parameter"]:
        scope.require("configure")
        change=_write_config(c,scope,p,"approve",p["proposed_value"],now)
    state={"accept":"accepted","decline":"declined","hold":"held","retire":"retired"}[action]
    seq=_append_event(c,cid,"review_"+state,p["evidence_digest"],now)
    c.execute("UPDATE technical_learning_candidate SET state=?,changed_at=? WHERE candidate_id=?",(state,now,cid))
    return {"schema":SCHEMA,"candidate_id":cid,"state":state,"sequence":seq,"configuration":change,
        "native_effect":False,"automatic_effect":False}


def decide(store,scope,body):
    scope.require("review")
    fields(body,{"candidate_id","action","preview_token","operation_key","confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    operation=opaque(body["operation_key"])
    now=stamp()
    request=digest(body)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        p=_proposal(c,scope,body["candidate_id"],now[:10])
        if body["action"]=="accept" and p["parameter"]:
            scope.require("configure")
        prior=_receipt(c,scope,operation,request)
        if prior:
            return prior
        if _token(scope,p,body["action"])!=opaque(body["preview_token"]):
            raise ValueError("learning_preview_changed")
        if body["action"] not in ("accept","decline","hold","retire"):
            raise ValueError("invalid_learning_decision")
        return _save_receipt(c,scope,operation,request,_apply(c,scope,p,body["action"],now))


def _batch_plan(c,scope,ids,action,today):
    if action not in ("accept","decline","hold","retire"):
        raise ValueError("invalid_learning_decision")
    if not isinstance(ids,list) or not 1<=len(ids)<=MAX_BATCH or len(set(ids))!=len(ids):
        raise ValueError("invalid_learning_batch")
    previews=[_preview(c,scope,cid,action,today) for cid in sorted(ids)]
    eligible=[p for p in previews if p["state"] in ("pending","held") and (action!="accept" or p["policy"]["eligible"])]
    excluded=len(previews)-len(eligible)
    return previews,eligible,excluded,digest([SCHEMA,action,[p["preview_token"] for p in previews]])


def batch_preview(store,scope,body):
    scope.require("review")
    fields(body,{"candidate_ids","action"})
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        p,e,x,t=_batch_plan(c,scope,body["candidate_ids"],body["action"],stamp()[:10])
        return {"schema":SCHEMA,"items":p,"eligible":len(e),"excluded":x,"preview_token":t}


def batch_decide(store,scope,body):
    scope.require("review")
    fields(body,{"candidate_ids","action","preview_token","operation_key","confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    now=stamp()
    operation=opaque(body["operation_key"])
    request=digest(body)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        previews,eligible,excluded,token=_batch_plan(c,scope,body["candidate_ids"],body["action"],now[:10])
        previous=_receipt(c,scope,operation,request)
        if previous:
            return previous
        if token!=opaque(body["preview_token"]):
            raise ValueError("learning_batch_preview_changed")
        results=[]
        for p in eligible:
            current=_proposal(c,scope,p["candidate_id"],now[:10])
            if _token(scope,current,body["action"])!=p["preview_token"]:
                raise ValueError("learning_batch_conflict")
            results.append(_apply(c,scope,current,body["action"],now))
        return _save_receipt(c,scope,operation,request,{"schema":SCHEMA,"items":results,"excluded":excluded,
            "applied":len(results),"native_effect":False})


def _rollback_plan(c,scope,cid,today):
    p=_proposal(c,scope,cid,today)
    if p["candidate"]["state"] not in ("accepted","held") or p["parameter"] is None:
        raise ValueError("learning_rollback_unavailable")
    history=c.execute("""SELECT * FROM technical_learning_config_history WHERE project=? AND principal=?
        AND subject=? AND parameter=? AND version=? AND candidate_id=? AND action='approve'""",
        (scope.project,scope.principal,p["candidate"]["subject"],p["parameter"],p["config_version"],cid)).fetchone()
    if history is None or history["new_value"]!=p["current_value"]:
        raise ValueError("learning_rollback_version_changed")
    token=digest([_token(scope,p,"rollback"),history["old_value"],history["version"]])
    return p,history,token


def rollback_preview(store,scope,body):
    scope.require("rollback")
    scope.require("configure")
    fields(body,{"candidate_id"})
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        p,h,t=_rollback_plan(c,scope,body["candidate_id"],stamp()[:10])
        return {"schema":SCHEMA,"candidate_id":body["candidate_id"],"parameter":p["parameter"],
            "version":h["version"],"current_value":h["new_value"],"restore_value":h["old_value"],"preview_token":t}


def rollback_commit(store,scope,body):
    scope.require("rollback")
    scope.require("configure")
    fields(body,{"candidate_id","preview_token","operation_key","confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    now=stamp()
    operation=opaque(body["operation_key"])
    request=digest(body)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        _proposal(c,scope,body["candidate_id"],now[:10])
        previous=_receipt(c,scope,operation,request)
        if previous:
            return previous
        p,h,t=_rollback_plan(c,scope,body["candidate_id"],now[:10])
        if t!=opaque(body["preview_token"]):
            raise ValueError("learning_rollback_preview_changed")
        change=_write_config(c,scope,p,"rollback",h["old_value"],now)
        cid=body["candidate_id"]
        seq=_append_event(c,cid,"configuration_rolled_back",p["evidence_digest"],now)
        c.execute("UPDATE technical_learning_candidate SET state='retired',changed_at=? WHERE candidate_id=?",(now,cid))
        return _save_receipt(c,scope,operation,request,{"schema":SCHEMA,"candidate_id":cid,"state":"retired",
            "sequence":seq,"configuration":change,"native_effect":False})


def feedback(store,scope,body):
    scope.require("feedback")
    fields(body,KEY_FIELDS|{"candidate_id","config_version","outcome","feedback_receipt","confirm"})
    if body["confirm"] is not True or body["outcome"] not in ("improved","unchanged","regressed","unknown") or type(body["config_version"]) is not int:
        raise ValueError("invalid_learning_feedback")
    key=_key(body)
    grant=_grant(scope,key)
    now=stamp()
    if now[:10]>=grant["retain_until"] or digest(opaque(body["feedback_receipt"]))!=grant.get("feedback_digest"):
        raise PermissionError("learning_feedback_not_authorized")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        row=_observation(c,scope,key,grant)
        if row is None or _stale(c,scope,key) or row["candidate_id"]!=body["candidate_id"]:
            raise PermissionError("learning_feedback_not_authorized")
        p=_proposal(c,scope,row["candidate_id"],now[:10])
        if p["parameter"] is None or not c.execute("""SELECT 1 FROM technical_learning_config_history
            WHERE project=? AND principal=? AND subject=? AND parameter=? AND version=? AND candidate_id=? AND action='approve'""",
            (scope.project,scope.principal,p["candidate"]["subject"],p["parameter"],body["config_version"],row["candidate_id"])).fetchone():
            raise ValueError("learning_feedback_version_missing")
        fid="feedback-"+digest([SCHEMA,scope.project,scope.principal,key,grant["feedback_digest"]])
        previous=c.execute("SELECT outcome,config_version FROM technical_learning_feedback WHERE feedback_id=?",(fid,)).fetchone()
        if previous:
            if tuple(previous)!=(body["outcome"],body["config_version"]):
                raise ValueError("learning_feedback_receipt_conflict")
            return {"schema":SCHEMA,"feedback_id":fid,"idempotent_replay":True,"new_lesson":False}
        c.execute("INSERT INTO technical_learning_feedback VALUES(?,?,?,?,?,?,?)",
            (fid,row["candidate_id"],digest(grant),body["config_version"],body["outcome"],grant["feedback_digest"],now))
        return {"schema":SCHEMA,"feedback_id":fid,"idempotent_replay":False,"new_lesson":False}


def automation_switch(store,scope,body):
    scope.require("automation")
    fields(body,{"enabled","revision","confirm"})
    if type(body["enabled"]) is not bool or type(body["revision"]) is not int or body["confirm"] is not True:
        raise ValueError("invalid_automation_switch")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT revision FROM technical_learning_switch WHERE project=? AND principal=?",(scope.project,scope.principal)).fetchone()
        revision=row[0] if row else 0
        if revision!=body["revision"]:
            raise ValueError("learning_switch_revision_changed")
        c.execute("""INSERT INTO technical_learning_switch VALUES(?,?,?,?,?)
            ON CONFLICT(project,principal) DO UPDATE SET enabled=excluded.enabled,revision=excluded.revision,
            changed_at=excluded.changed_at""",(scope.project,scope.principal,int(body["enabled"]),revision+1,stamp()))
        return {"schema":SCHEMA,"enabled":body["enabled"],"revision":revision+1,"automatic_worker_active":False}


def retry_submit(store,scope,body):
    """Explicit bounded attempt reservation; no retry of policy/validation errors."""
    scope.require("retry")
    scope.require("submit")
    fields(body,KEY_FIELDS|{"lesson","evidence_receipt","confirm"})
    key=_key(body)
    grant=_grant(scope,key)
    if body["confirm"] is not True or lesson(body["lesson"])!=grant["lesson"] or digest(opaque(body["evidence_receipt"]))!=grant["evidence_digest"] or stamp()[:10]>=grant["retain_until"]:
        raise PermissionError("learning_evidence_not_authorized")
    args=(scope.project,scope.principal,*key,digest(grant))
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("""SELECT attempts,state FROM technical_learning_attempt WHERE project=? AND principal=?
            AND source_id=? AND source_revision=? AND occurrence_id=? AND grant_digest=?""",args).fetchone()
        attempts=row["attempts"] if row else 0
        if row and row["state"]=="running":
            # A committed observation is durable proof of completed intake.
            # Otherwise never steal a possibly active reservation.
            if _observation(c,scope,key,grant) is not None:
                c.execute("""UPDATE technical_learning_attempt SET state='completed',reason='observation_committed',
                    changed_at=? WHERE project=? AND principal=? AND source_id=? AND source_revision=?
                    AND occurrence_id=? AND grant_digest=?""",(stamp(),*args))
                return {"schema":SCHEMA,"state":"completed","attempts":attempts,"idempotent_replay":True}
            return {"schema":SCHEMA,"state":"held","reason":"interrupted_or_running_attempt","attempts":attempts}
        if row and row["state"]=="completed":
            previous=_observation(c,scope,key,grant)
            if previous:
                return {"schema":SCHEMA,"state":"completed","attempts":attempts,"idempotent_replay":True}
        if row and row["state"] in ("rejected","held"):
            return {"schema":SCHEMA,"state":"held","reason":"nonretryable_request","attempts":attempts}
        if attempts>=MAX_ATTEMPTS:
            return {"schema":SCHEMA,"state":"dead_letter","reason":"retry_budget_exhausted","attempts":attempts}
        c.execute("""INSERT INTO technical_learning_attempt VALUES(?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(project,principal,source_id,source_revision,occurrence_id,grant_digest) DO UPDATE SET
            attempts=excluded.attempts,state=excluded.state,reason=excluded.reason,changed_at=excluded.changed_at""",
            (*args,attempts+1,"running","attempt_reserved",stamp()))
    try:
        result=submit(store,scope,body)
        state,reason="completed","observation_committed"
    except sqlite3.OperationalError as exc:
        if getattr(exc,"sqlite_errorcode",0)&255 in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):
            state,reason=("dead_letter","retry_budget_exhausted") if attempts+1>=MAX_ATTEMPTS else ("retryable","database_busy")
        else:
            state,reason="held","database_fault_requires_review"
    except (ValueError,PermissionError):
        state,reason="rejected","nonretryable_request"
    except sqlite3.Error:
        state,reason="held","database_fault_requires_review"
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("""UPDATE technical_learning_attempt SET state=?,reason=?,changed_at=? WHERE project=? AND principal=?
            AND source_id=? AND source_revision=? AND occurrence_id=? AND grant_digest=?""",(state,reason,stamp(),*args))
    return {"schema":SCHEMA,"state":state,"reason":reason,"attempts":attempts+1}


def retry_inventory(store,scope):
    scope.require("view")
    counts={}
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        for key,grant in scope.grants.items():
            if stamp()[:10]>=grant["retain_until"]:
                continue
            row=c.execute("""SELECT state,reason FROM technical_learning_attempt WHERE project=? AND principal=?
                AND source_id=? AND source_revision=? AND occurrence_id=? AND grant_digest=?""",
                (scope.project,scope.principal,*key,digest(grant))).fetchone()
            if row:
                counts[row["reason"]]=counts.get(row["reason"],0)+1
    return {"schema":SCHEMA,"reasons":counts,"read_only":True,"automatic_worker_active":False}


def calibration(samples):
    """Synthetic score-bin reliability, never a score of a person."""
    bins=[{"lower":i/5,"upper":(i+1)/5,"count":0,"sum_confidence":0.0,"correct":0} for i in range(5)]
    invalid=0
    for score,correct in samples:
        if type(score) not in (float,int) or not math.isfinite(score) or not 0<=score<=1 or type(correct) is not bool:
            invalid+=1
            continue
        b=bins[min(4,int(score*5))]
        b["count"]+=1
        b["sum_confidence"]+=score
        b["correct"]+=int(correct)
    return {"fixture":FIXTURE,"invalid":invalid,"bins":[{**b,
        "mean_confidence":b["sum_confidence"]/b["count"] if b["count"] else None,
        "accuracy":b["correct"]/b["count"] if b["count"] else None} for b in bins]}


def notifications(store,scope,limit=50):
    """Stable pending/held notice IDs, no external delivery or fanout."""
    scope.require("view")
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid_learning_limit")
    today=stamp()[:10]
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        items=[]
        ids=sorted({_candidate_id(scope,g) for g in scope.grants.values()})
        for cid in ids:
            try:
                p=_proposal(c,scope,cid,today,require_complete=False)
            except PermissionError:
                continue
            if p["candidate"]["state"] not in ("pending","held"):
                continue
            row=c.execute("SELECT notification_id,created_at FROM technical_learning_notification WHERE candidate_id=? ORDER BY sequence LIMIT 1",(cid,)).fetchone()
            if row:
                items.append({**dict(row),"candidate_id":cid})
        items.sort(key=lambda x:(x["created_at"],x["notification_id"]))
        return {"schema":SCHEMA,"items":items[:limit],"more":len(items)>limit,"external_delivery":False}


def automation_status(store,scope):
    scope.require("automation")
    with closing(store.connect()) as c,c:
        row=c.execute("SELECT enabled,revision FROM technical_learning_switch WHERE project=? AND principal=?",
            (scope.project,scope.principal)).fetchone()
        return {"schema":SCHEMA,"enabled":bool(row["enabled"]) if row else False,
            "revision":row["revision"] if row else 0,"automatic_worker_active":False,
            "protected_approval_required":True}


def _accepted_integrity(c,scope,p):
    cid=p["candidate"]["candidate_id"]
    last=c.execute("""SELECT event_type,evidence_digest FROM technical_learning_event
        WHERE candidate_id=? ORDER BY sequence DESC LIMIT 1""",(cid,)).fetchone()
    if last is None or tuple(last)!=("review_accepted",p["evidence_digest"]):
        return False
    if p["parameter"] is None:
        return True
    row=c.execute("""SELECT new_value,candidate_id,action FROM technical_learning_config_history
        WHERE project=? AND principal=? AND subject=? AND parameter=? AND version=?""",
        (scope.project,scope.principal,p["candidate"]["subject"],p["parameter"],p["config_version"])).fetchone()
    return row is not None and tuple(row)==(p["current_value"],cid,"approve")


def audit(store,scope):
    """Aggregate only; same read snapshot as inventory, no candidate/evidence IDs."""
    result=inventory(store,scope,limit=1)
    allowed=("states","active_review_count","accepted_count","retired_count","visible_observation_count",
        "reason_counts","integrity_holds","age_profile","legacy_queue_count","automatic_effects")
    return {"schema":SCHEMA,"read_only":True,"scope":"exact_current_grants",
        **{k:result[k] for k in allowed}}


def routine_pass(store,scope,items):
    """Explicit bounded synthetic-safe intake pass; never approves or applies effects."""
    scope.require("submit")
    scope.require("automation")
    if not automation_status(store,scope)["enabled"]:
        raise PermissionError("learning_automation_disabled")
    if not isinstance(items,list) or not 1<=len(items)<=MAX_BATCH:
        raise ValueError("invalid_learning_batch")
    results=[]
    for body in items:
        key=_key(body)
        grant=_grant(scope,key)
        score=grant.get("confidence")
        if (grant.get("impact")!="read_only" or grant.get("automation_allowed") is not True
            or grant["lesson"][3]!="technical_error" or grant["lesson"][2] in PARAMETERS
            or type(score) not in (int,float) or not math.isfinite(score) or not 0<=score<=1):
            results.append({"state":"held","reason":"protected_review_required"})
            continue
        result=submit(store,scope,body)
        results.append({"state":result["state"],"observation_created":result["observation_created"]})
    return {"schema":SCHEMA,"items":results,"native_effect":False,"automatic_approval":False}
