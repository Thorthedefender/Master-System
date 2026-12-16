"""Permission-scoped technical learning observations, not automatic learning effects.

Only exact operator-granted structured technical lessons may be submitted.
An observation receipt is an attestation, not independent proof of correctness.
No person profiles, behavioral predictions, free-text lessons or config writes.
"""
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import math
import os

from services.identity.msc_identity_enrollment import opaque, fields, digest, stamp

SCHEMA="MSC-TECHNICAL-LEARNING-1.0"
ACTIONS={"submit","view"}
LESSONS={"check_dependency","verify_version","inspect_failed_build","review_timeout","review_batch_limit"}
REASONS={"technical_error","ambiguity","policy_hold","owner_review"}
KINDS={"service","package","artifact"}
KEY_FIELDS={"source_id","source_revision","occurrence_id"}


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
            fields(o,KEY_FIELDS|{"lesson","permission_ref","evidence_receipt","retain_until"})
            key=tuple(opaque(o[k]) for k in ("source_id","source_revision","occurrence_id"))
            if key in observations:
                raise ValueError()
            from datetime import date
            expiry=o["retain_until"]
            if not isinstance(expiry,str) or date.fromisoformat(expiry).isoformat()!=expiry:
                raise ValueError()
            observations[key]={"lesson":lesson(o["lesson"]),"permission_digest":digest(opaque(o["permission_ref"])),
                "evidence_digest":digest(opaque(o["evidence_receipt"])),"retain_until":expiry}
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
        created=c.execute("INSERT OR IGNORE INTO technical_learning_candidate VALUES(?,?,?,?,?,?,?,?,?)",
            (cid,scope.project,scope.principal,subject,kind,code,"pending",now,now)).rowcount==1
        c.execute("INSERT INTO technical_learning_observation VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (scope.project,scope.principal,*key,cid,digest(grant),grant["evidence_digest"],reason,grant["retain_until"],now))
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
            if not row:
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
            states[state]=states.get(state,0)+1
            if state=="pending":
                ages.append(_age(now,item["first_visible_observation_at"]))
        ids=[k for k in sorted(items) if k>after]
        return {"schema":SCHEMA,"states":states,"active_review_count":states.get("pending",0),
            "accepted_count":states.get("accepted",0),"retired_count":states.get("retired",0),
            "visible_observation_count":sum(len(x["observations"]) for x in items.values()),
            "reason_counts":reasons,"integrity_holds":holds,"age_profile":_age_profile(ages),
            "items":[items[k] for k in ids[:limit]],"next":ids[limit-1] if len(ids)>limit else None,
            "legacy_queue_count":None,"automatic_effects":0,"scope":"exact_current_grants"}
