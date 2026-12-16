"""Opt-in, bounded technical pipeline coordinator.

Only exact operator-authorized manifests and independent existing stage grants.
No auto-approval, external delivery, deployment or native ingest worker. Payloads
and bearer credentials are not stored in the coordinator. Stage adapters must
be replay-safe; interrupted reservations require explicit recovery.
"""
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import sqlite3

from services.identity.msc_identity_enrollment import opaque, fields, digest, stamp, authorize as authorize_identity
from services.identity import msc_technical_relationships as links
from services.relational import msc_technical_relational_memory as relational
from services.fabric import msc_technical_semantic_memory as semantic
from services.fabric import msc_technical_learning_review as learning
from services.fabric import msc_technical_event_journal as events

SCHEMA="MSC-TECHNICAL-RUN-1.0"
CONFIG="bounded-explicit-pipeline-v1"
ACTIONS={"plan","start","tick","control","view","recover"}
STAGES=("artifact","entity","link","relational","semantic","learning","handoff")
# Stages are selected explicitly, not inferred from input content.
CONTRACT={
    "artifact":("exact_bytes","checksum_receipt","coordinator"),
    "entity":("explicit_entity_registration","confirmed_entity_or_review_hold","identity"),
    "link":("declared_technical_reference","current_graph_assertion","relationship"),
    "relational":("destination_granted_occurrence","accepted_current_candidate_or_review_hold","relational"),
    "semantic":("exact_structured_source","reviewed_current_fact_or_review_hold","semantic"),
    "learning":("granted_technical_observation","reviewed_lesson_or_review_hold","learning"),
    "handoff":("explicit_internal_event","consumer_checkpoint_receipt","events"),
}
MAX_ITEMS=50
MAX_STEPS=100
MAX_BYTES=65536
MAX_MANIFEST=240*1024
MAX_TICK=10
MAX_ATTEMPTS=3
MIN_DISK=128*1024*1024
MIN_MEMORY=128*1024*1024
HASH=re.compile(r"[a-f0-9]{64}\Z")
TERMINAL={"completed","held","failed","cancelled"}
REVIEW_REASONS={"identity_review_required","relational_review_required","semantic_review_required","learning_review_required"}
RECOVERABLE=REVIEW_REASONS|{"credential_unavailable","resource_reserve","database_busy","stage_unavailable","interrupted_reservation","dependency_unavailable","handoff_not_current"}


@dataclass(frozen=True)
class Scope:
    project:str
    principal:str
    actions:frozenset
    manifests:frozenset
    expires_at:str

    def require(self,action):
        if action not in self.actions or self.expires_at<=stamp():
            raise PermissionError("run_action_denied")


def authorize(header,project):
    project=opaque(project)
    if not isinstance(header,str) or not header.startswith("Bearer ") or not 32<=len(header[7:])<=4096:
        raise PermissionError("run_auth_required")
    token=hashlib.sha256(header[7:].encode()).hexdigest()
    try:
        grants=json.loads(os.getenv("MSC_TECHNICAL_RUN_GRANTS","[]"))
        if not isinstance(grants,list) or len(grants)>100:
            raise ValueError()
        matches=[g for g in grants if isinstance(g,dict) and g.get("project")==project and
            isinstance(g.get("token_sha256"),str) and hmac.compare_digest(g["token_sha256"],token)]
        if len(matches)!=1:
            raise PermissionError("run_auth_required")
        g=matches[0]
        if not isinstance(g["actions"],list) or any(a not in ACTIONS for a in g["actions"]):
            raise ValueError()
        if not isinstance(g["manifest_digests"],list) or len(g["manifest_digests"])>100 or any(
            not isinstance(x,str) or not HASH.fullmatch(x) for x in g["manifest_digests"]):
            raise ValueError()
        expiry=datetime.fromisoformat(g["expires_at"])
        if expiry.tzinfo is None:
            raise ValueError()
        scope=Scope(project,opaque(g["principal"]),frozenset(g["actions"]),frozenset(g["manifest_digests"]),
            expiry.astimezone(timezone.utc).isoformat(timespec="microseconds"))
        if scope.expires_at<=stamp():
            raise PermissionError("run_credential_expired")
        return scope
    except (ValueError,TypeError,KeyError,RecursionError):
        raise PermissionError("run_grant_invalid") from None


def install(c):
    c.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS technical_run(
            run_id TEXT PRIMARY KEY, project TEXT NOT NULL, principal TEXT NOT NULL,
            manifest_digest TEXT NOT NULL, config TEXT NOT NULL, state TEXT NOT NULL,
            revision INTEGER NOT NULL, next_tick_at TEXT NOT NULL, created_at TEXT NOT NULL,
            changed_at TEXT NOT NULL, UNIQUE(project,principal,manifest_digest)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_technical_run_active
            ON technical_run(project,principal) WHERE state IN ('active','paused','cancelling','held');
        CREATE TABLE IF NOT EXISTS technical_run_step(
            run_id TEXT NOT NULL, item_id TEXT NOT NULL, ordinal INTEGER NOT NULL,
            source_id TEXT NOT NULL, source_revision TEXT NOT NULL, stage TEXT NOT NULL,
            input_digest TEXT NOT NULL, state TEXT NOT NULL, reason TEXT NOT NULL,
            attempts INTEGER NOT NULL, revision INTEGER NOT NULL, claim_digest TEXT,
            retry_at TEXT, outcome_digest TEXT, changed_at TEXT NOT NULL,
            PRIMARY KEY(run_id,item_id,ordinal), FOREIGN KEY(run_id) REFERENCES technical_run(run_id)
        );
        CREATE INDEX IF NOT EXISTS idx_technical_run_step_state
            ON technical_run_step(run_id,state,item_id,ordinal);
        CREATE TABLE IF NOT EXISTS technical_run_event(
            run_id TEXT NOT NULL, item_id TEXT NOT NULL, ordinal INTEGER NOT NULL,
            revision INTEGER NOT NULL, state TEXT NOT NULL, reason TEXT NOT NULL,
            input_digest TEXT NOT NULL, outcome_digest TEXT, recorded_at TEXT NOT NULL,
            PRIMARY KEY(run_id,item_id,ordinal,revision), FOREIGN KEY(run_id) REFERENCES technical_run(run_id)
        );
        CREATE TABLE IF NOT EXISTS technical_run_control(
            run_id TEXT NOT NULL, operation_key TEXT NOT NULL, request_digest TEXT NOT NULL,
            result_json TEXT NOT NULL, PRIMARY KEY(run_id,operation_key),
            FOREIGN KEY(run_id) REFERENCES technical_run(run_id)
        );
        CREATE TABLE IF NOT EXISTS technical_run_alert(
            run_id TEXT NOT NULL, alert_id TEXT NOT NULL, category TEXT NOT NULL,
            created_at TEXT NOT NULL, PRIMARY KEY(run_id,alert_id),
            FOREIGN KEY(run_id) REFERENCES technical_run(run_id)
        );
        CREATE TABLE IF NOT EXISTS technical_run_outcome_ref(
            run_id TEXT NOT NULL, item_id TEXT NOT NULL, ordinal INTEGER NOT NULL,
            revision INTEGER NOT NULL, ref_kind TEXT NOT NULL, ref_value TEXT NOT NULL,
            PRIMARY KEY(run_id,item_id,ordinal,revision,ref_kind,ref_value),
            FOREIGN KEY(run_id,item_id,ordinal,revision) REFERENCES technical_run_event(run_id,item_id,ordinal,revision)
        );
        COMMIT;
    """)


def manifest(value):
    fields(value,{"schema","config","component_revision","cadence_seconds","disk_reserve_bytes",
        "memory_reserve_bytes","accelerator","items"})
    if value["schema"]!=SCHEMA or value["config"]!=CONFIG:
        raise ValueError("unsupported_run_manifest")
    if not isinstance(value["component_revision"],str) or not re.fullmatch(r"[a-f0-9]{40,64}",value["component_revision"]):
        raise ValueError("invalid_component_revision")
    if type(value["cadence_seconds"]) is not int or not 5<=value["cadence_seconds"]<=3600:
        raise ValueError("invalid_run_cadence")
    for key,minimum in (("disk_reserve_bytes",MIN_DISK),("memory_reserve_bytes",MIN_MEMORY)):
        if type(value[key]) is not int or not minimum<=value[key]<=1024**4:
            raise ValueError("invalid_run_reserve")
    if value["accelerator"]!="cpu":
        raise ValueError("accelerator_unsupported_cpu_only")
    if not isinstance(value["items"],list) or not 1<=len(value["items"])<=MAX_ITEMS:
        raise ValueError("invalid_run_items")
    ids=set()
    rows=[]
    for item in value["items"]:
        fields(item,{"item_id","source_id","source_revision","source_sha256","steps"})
        ident,source,revision=(opaque(item[k]) for k in ("item_id","source_id","source_revision"))
        if ident in ids or not isinstance(item["source_sha256"],str) or not HASH.fullmatch(item["source_sha256"]):
            raise ValueError("invalid_run_source")
        ids.add(ident)
        if not isinstance(item["steps"],list) or not 1<=len(item["steps"])<=len(STAGES):
            raise ValueError("invalid_run_steps")
        seen=[]
        for n,step in enumerate(item["steps"]):
            fields(step,{"stage","input"})
            stage=step["stage"]
            payload=step["input"]
            if stage not in CONTRACT or not isinstance(payload,dict) or stage in seen:
                raise ValueError("invalid_run_stage")
            if seen and STAGES.index(stage)<=STAGES.index(seen[-1]):
                raise ValueError("invalid_run_stage_order")
            seen.append(stage)
            if stage=="artifact":
                fields(payload,{"content_base64"})
                _bytes(payload["content_base64"],item["source_sha256"])
            elif stage=="entity":
                if payload.get("kind")!="entity" or payload.get("source_id")!=source:
                    raise ValueError("run_entity_scope_mismatch")
            elif stage in ("link","relational","semantic","learning"):
                if payload.get("source_id")!=source or payload.get("source_revision")!=revision:
                    raise ValueError("run_source_scope_mismatch")
                if stage=="semantic":
                    _bytes(payload.get("content_base64"),item["source_sha256"])
            elif stage=="handoff":
                fields(payload,{"consumer","stream","event_id","confirm"})
            rows.append((ident,n,source,revision,stage,digest([item["source_sha256"],stage,payload])))
    if len(rows)>MAX_STEPS or len(json.dumps(value,ensure_ascii=False,allow_nan=False).encode())>MAX_MANIFEST:
        raise ValueError("run_manifest_limit")
    return digest(value),rows


def _bytes(encoded,expected):
    if not isinstance(encoded,str) or len(encoded)>((MAX_BYTES+2)//3)*4:
        raise ValueError("artifact_size_limit")
    raw=base64.b64decode(encoded,validate=True)
    if len(raw)>MAX_BYTES or hashlib.sha256(raw).hexdigest()!=expected:
        raise ValueError("artifact_checksum_mismatch")
    return raw


def _bind(scope,value):
    fp,rows=manifest(value)
    if fp not in scope.manifests:
        raise PermissionError("run_manifest_not_authorized")
    return fp,rows


def _run_id(scope,fp):
    return "run-"+digest([SCHEMA,scope.project,scope.principal,fp])


def _run(c,scope,rid):
    row=c.execute("SELECT * FROM technical_run WHERE run_id=? AND project=? AND principal=?",
        (opaque(rid),scope.project,scope.principal)).fetchone()
    if not row or row["manifest_digest"] not in scope.manifests or row["config"]!=CONFIG:
        raise PermissionError("run_unavailable")
    return dict(row)


def _memory_available():
    try:
        with open("/proc/meminfo",encoding="ascii") as f:
            available=next(int(x.split()[1])*1024 for x in f if x.startswith("MemAvailable:"))
        # cgroup v2 limit is a second independent bound when present.
        try:
            with open("/sys/fs/cgroup/memory.max",encoding="ascii") as f:
                ceiling=f.read().strip()
            if ceiling!="max":
                with open("/sys/fs/cgroup/memory.current",encoding="ascii") as f:
                    used=int(f.read())
                available=min(available,max(0,int(ceiling)-used))
        except FileNotFoundError:
            pass
        return available
    except (OSError,ValueError,StopIteration):
        return None


def resources(store,value):
    try:
        disk=shutil.disk_usage(store.db_path.parent).free
    except (OSError,AttributeError):
        disk=None
    memory=_memory_available()
    return {"disk_free_bytes":disk,"memory_available_bytes":memory,
        "ok":disk is not None and memory is not None and disk>=value["disk_reserve_bytes"] and memory>=value["memory_reserve_bytes"],
        "accelerator":"cpu","hard_process_limits_enforced":False}


def _stage_scope(scope,header,stage):
    auth={"entity":authorize_identity,"link":links.authorize_technical,"relational":links.authorize_technical,
        "semantic":semantic.authorize,"learning":learning.authorize,"handoff":events.authorize}.get(stage)
    if auth is None:
        return None
    sub=auth(header,scope.project)
    if sub.principal!=scope.principal:
        raise PermissionError("run_stage_principal_mismatch")
    for action in {"entity":("enroll",),"link":("declare","view_graph"),"relational":("memory_intake","memory_view"),
        "semantic":("stage","view"),"learning":("submit","view"),"handoff":("consume",)}[stage]:
        sub.require(action)
    return sub


def _check_input_grant(store,scope,header,item,step):
    stage,payload=step["stage"],step["input"]
    sub=_stage_scope(scope,header,stage)
    if stage=="artifact":
        _bytes(payload["content_base64"],item["source_sha256"])
    elif stage=="entity":
        source=sub.source(payload["source_id"])
        if source["identity_kind"]!="entity" or source["registration_key"]!=payload["registration_key"]:
            raise PermissionError("entity_grant_mismatch")
    elif stage in ("link","relational"):
        key=tuple(payload[k] for k in ("source_id","occurrence_id","source_revision"))
        grant=sub.declarations.get(key)
        if grant is None:
            raise PermissionError("link_grant_missing")
        if stage=="relational":
            if relational._grant(sub,key,payload["destination"]) is None:
                raise PermissionError("destination_grant_missing")
        pair=grant[0]
        if (payload["from_id"],payload["to_id"])!=(pair[1],pair[3]):
            raise PermissionError("link_endpoints_mismatch")
    elif stage=="semantic":
        key=(payload["source_id"],payload["source_revision"])
        grant=semantic._grant(sub,key)
        if grant["sha256"]!=item["source_sha256"] or stamp()[:10]>=grant["retain_until"]:
            raise PermissionError("semantic_grant_mismatch")
    elif stage=="learning":
        key=learning._key(payload)
        grant=learning._grant(sub,key)
        if learning.lesson(payload["lesson"])!=grant["lesson"] or digest(opaque(payload["evidence_receipt"]))!=grant["evidence_digest"] or stamp()[:10]>=grant["retain_until"]:
            raise PermissionError("learning_grant_mismatch")
    elif stage=="handoff":
        events._consumer(sub,payload["consumer"],payload["stream"])
        with closing(store.connect()) as c:
            row=events._event(c,sub,payload["event_id"])
            if row["correlation"]!=item["item_id"] or row["stream"]!=payload["stream"]:
                raise PermissionError("handoff_grant_mismatch")


def _readiness(store,scope,value,header):
    checks={}
    for stage in sorted({s["stage"] for i in value["items"] for s in i["steps"]}):
        try:
            _stage_scope(scope,header,stage)
            checks[stage]="grant_present"
        except PermissionError:
            checks[stage]="credential_unavailable"
    with closing(store.connect()) as c:
        required={"artifact":"technical_run","entity":"identity_enrollment","link":"technical_relationship_assertion",
            "relational":"technical_memory_source","semantic":"technical_semantic_source","learning":"technical_learning_candidate",
            "handoff":"technical_fabric_checkpoint"}
        for stage in checks:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(required[stage],)).fetchone():
                checks[stage]="dependency_unavailable"
    for item in value["items"]:
        for step in item["steps"]:
            stage=step["stage"]
            if checks[stage]!="grant_present":
                continue
            try:
                _check_input_grant(store,scope,header,item,step)
            except (ValueError,KeyError,PermissionError,sqlite3.Error):
                checks[stage]="input_grant_or_dependency_hold"
    return checks


def plan(store,scope,body,header):
    scope.require("plan")
    fields(body,{"manifest"})
    value=body["manifest"]
    fp,rows=_bind(scope,value)
    readiness=_readiness(store,scope,value,header)
    resource=resources(store,value)
    counts={}
    for row in rows:
        counts[row[4]]=counts.get(row[4],0)+1
    component_current=os.getenv("MSC_TECHNICAL_RUN_COMPONENT_REVISION")==value["component_revision"]
    return {"schema":SCHEMA,"manifest_digest":fp,"run_id":_run_id(scope,fp),"preview_token":digest([SCHEMA,fp,scope.project,scope.principal]),
        "items":len(value["items"]),"steps":len(rows),"stage_counts":counts,"readiness":readiness,
        "manifest_encoded_bytes":len(json.dumps(value,ensure_ascii=False).encode()),"max_steps_per_tick":MAX_TICK,
        "resources":resource,"protected_review_steps":sum(counts.get(s,0) for s in ("entity","relational","semantic","learning")),
        "ready":component_current and resource["ok"] and all(v=="grant_present" for v in readiness.values()),
        "component_revision_attested":component_current,
        "read_only":True,"native_deploy_ready":False}


def start(store,scope,body,header):
    scope.require("start")
    fields(body,{"manifest","preview_token","confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    value=body["manifest"]
    fp,rows=_bind(scope,value)
    rid=_run_id(scope,fp)
    if opaque(body["preview_token"])!=digest([SCHEMA,fp,scope.project,scope.principal]):
        raise ValueError("run_preview_changed")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        old=c.execute("SELECT run_id,state FROM technical_run WHERE run_id=?",(rid,)).fetchone()
        if old:
            _run(c,scope,rid)
            return {"schema":SCHEMA,"run_id":rid,"state":old["state"],"idempotent_replay":True}
        if c.execute("SELECT 1 FROM technical_run WHERE project=? AND principal=? AND state IN ('active','paused','held','cancelling')",
            (scope.project,scope.principal)).fetchone():
            raise ValueError("run_overlap")
        if os.getenv("MSC_TECHNICAL_RUN_COMPONENT_REVISION")!=value["component_revision"]:
            raise ValueError("run_component_revision_unverified")
        if not resources(store,value)["ok"]:
            raise ValueError("run_resource_reserve")
        if [r[0] for r in c.execute("PRAGMA quick_check")]!=["ok"]:
            raise ValueError("run_database_integrity_hold")
        now=stamp()
        c.execute("INSERT INTO technical_run VALUES(?,?,?,?,?,?,?,?,?,?)",
            (rid,scope.project,scope.principal,fp,CONFIG,"active",1,now,now,now))
        for ident,n,source,revision,stage,checksum in rows:
            c.execute("INSERT INTO technical_run_step VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (rid,ident,n,source,revision,stage,checksum,"pending","not_started",0,1,None,None,None,now))
            c.execute("INSERT INTO technical_run_event VALUES(?,?,?,?,?,?,?,?,?)",
                (rid,ident,n,1,"pending","not_started",checksum,None,now))
        return {"schema":SCHEMA,"run_id":rid,"state":"active","idempotent_replay":False}


def _transition(c,row,state,reason,*,claim=None,retry_at=None,outcome=None,increment=False,refs=()):
    now=stamp()
    rev=row["revision"]+1
    args=(row["run_id"],row["item_id"],row["ordinal"])
    c.execute("""UPDATE technical_run_step SET state=?,reason=?,attempts=?,revision=?,claim_digest=?,retry_at=?,
        outcome_digest=?,changed_at=? WHERE run_id=? AND item_id=? AND ordinal=?""",
        (state,reason,row["attempts"]+int(increment),rev,claim,retry_at,outcome,now,*args))
    c.execute("INSERT INTO technical_run_event VALUES(?,?,?,?,?,?,?,?,?)",
        (*args,rev,state,reason,row["input_digest"],outcome,now))
    c.executemany("INSERT INTO technical_run_outcome_ref VALUES(?,?,?,?,?,?)",
        [(*args,rev,kind,value) for kind,value in refs])
    if state in ("held","failed"):
        category=reason
        alert="alert-"+digest([*args,category])
        c.execute("INSERT OR IGNORE INTO technical_run_alert VALUES(?,?,?,?)",(row["run_id"],alert,category,now))


def _refresh(c,run):
    rid=run["run_id"]
    counts={r[0]:r[1] for r in c.execute("SELECT state,COUNT(*) FROM technical_run_step WHERE run_id=? GROUP BY state",(rid,))}
    current=run["state"]
    state=current
    if current=="cancelling" and not counts.get("running"):
        state="cancelled"
    elif current=="active" and not any(counts.get(s) for s in ("pending","running","retryable")):
        state="held" if counts.get("held") else "failed" if counts.get("failed") else "completed"
    elif current=="active" and not counts.get("running"):
        # Descendants of held or failed predecessors are not eligible work.
        possible=c.execute("""SELECT 1 FROM technical_run_step s WHERE run_id=? AND state IN ('pending','retryable')
            AND NOT EXISTS(SELECT 1 FROM technical_run_step p WHERE p.run_id=s.run_id AND p.item_id=s.item_id
            AND p.ordinal<s.ordinal AND p.state<>'completed') LIMIT 1""",(rid,)).fetchone()
        if not possible:
            state="held"
    if state!=current:
        c.execute("UPDATE technical_run SET state=?,revision=revision+1,changed_at=? WHERE run_id=?",(state,stamp(),rid))
    return state


def _claim(store,scope,rid,value):
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        run=_run(c,scope,rid)
        if run["state"]!="active":
            return None,None
        if os.getenv("MSC_TECHNICAL_RUN_COMPONENT_REVISION")!=value["component_revision"]:
            c.execute("UPDATE technical_run SET state='paused',revision=revision+1,changed_at=? WHERE run_id=?",(stamp(),rid))
            return None,"component_revision_changed"
        if c.execute("SELECT 1 FROM technical_run_step WHERE run_id=? AND state='running'",(rid,)).fetchone():
            return None,"running_reservation"
        if not resources(store,value)["ok"]:
            c.execute("UPDATE technical_run SET state='paused',revision=revision+1,changed_at=? WHERE run_id=?",(stamp(),rid))
            c.execute("INSERT OR IGNORE INTO technical_run_alert VALUES(?,?,?,?)",
                (rid,"alert-"+digest([rid,"resource_reserve"]),"resource_reserve",stamp()))
            return None,"resource_reserve"
        now=stamp()
        row=c.execute("""SELECT * FROM technical_run_step s WHERE run_id=? AND
            (state='pending' OR (state='retryable' AND retry_at<=?))
            AND NOT EXISTS(SELECT 1 FROM technical_run_step p WHERE p.run_id=s.run_id AND p.item_id=s.item_id
            AND p.ordinal<s.ordinal AND p.state<>'completed')
            ORDER BY ordinal,item_id LIMIT 1""",(rid,now)).fetchone()
        if row is None:
            _refresh(c,run)
            return None,None
        row=dict(row)
        current_event=c.execute("""SELECT state,reason,input_digest,outcome_digest FROM technical_run_event
            WHERE run_id=? AND item_id=? AND ordinal=? AND revision=?""",
            (rid,row["item_id"],row["ordinal"],row["revision"])).fetchone()
        if current_event is None or tuple(current_event)!=(row["state"],row["reason"],row["input_digest"],row["outcome_digest"]):
            raise ValueError("run_step_integrity_hold")
        token=secrets.token_hex(32)
        _transition(c,row,"running","reserved",claim=digest(token),increment=True)
        return row,token


def _classify(store,scope,header,item,step,*,verify_only=False):
    stage=step["stage"]
    payload=step["input"]
    sub=_stage_scope(scope,header,stage)
    if stage=="artifact":
        raw=_bytes(payload["content_base64"],item["source_sha256"])
        return "completed","checksum_verified",{"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)}
    if stage=="entity":
        result={} if verify_only else store.enrollment.register(sub,payload)
        with closing(store.connect()) as c,c:
            c.execute("BEGIN")
            row=c.execute("""SELECT s.identity_id,s.registration_digest FROM identity_enrollment_source s
                WHERE s.project=? AND s.principal=? AND s.source_id=? AND s.registration_key=?""",
                (sub.project,sub.principal,payload["source_id"],payload["registration_key"])).fetchone()
            if row and row["registration_digest"]==digest(payload):
                try:
                    valid=store.enrollment._confirmed(c,sub,row["identity_id"],person=False)["kind"]=="entity"
                except (PermissionError,KeyError):
                    valid=False
            else:
                valid=False
        return ("completed","entity_confirmed",result) if valid else ("held","identity_review_required",result)
    if stage=="link":
        result={} if verify_only else links.structured_reference(store,sub,payload)
        key=tuple(payload[k] for k in ("source_id","occurrence_id","source_revision"))
        with closing(store.connect()) as c,c:
            c.execute("BEGIN")
            row=links._authorized_row(c,sub,key)
            graph=links._graph_snapshot(c,sub,links._visible_rows(c,sub),stamp()[:10])
            valid=row and any(any(p["assertion_id"]==row["assertion_id"] for p in e["provenance"]) for e in graph)
        return ("completed","link_visible",result) if valid else ("held","protected_link_hold",result)
    if stage=="relational":
        result={} if verify_only else relational.intake(store,sub,payload)
        if verify_only or result.get("status")=="accepted":
            view=relational.candidate_status(store,sub,{k:payload[k] for k in relational.KEY_FIELDS})
            if view["active_now"]:
                return "completed","relational_current",view
        return "held","relational_review_required",result
    if stage=="semantic":
        result={} if verify_only else semantic.stage(store,sub,payload)
        key=(payload["source_id"],payload["source_revision"])
        with closing(store.connect()) as c,c:
            c.execute("BEGIN")
            source=semantic._source(c,sub,key)
            rows=[r for k,_,r in semantic._rows(c,sub,stamp()[:10]) if k==key]
            valid=source and semantic._current(source,stamp()[:10]) and rows and all(
                r["status"]=="accepted" and not semantic._conflict(c,sub,r,stamp()[:10]) for r in rows)
            expected=c.execute("SELECT COUNT(*) FROM technical_semantic_candidate WHERE project=? AND principal=? AND source_id=? AND source_revision=?",
                (sub.project,sub.principal,*key)).fetchone()[0]
            valid=valid and expected==len(rows)
        result={**result,"candidate_ids":[r["candidate_id"] for r in rows]}
        return ("completed","semantic_current",result) if valid else ("held","semantic_review_required",result)
    if stage=="learning":
        if verify_only:
            key=learning._key(payload)
            grant=learning._grant(sub,key)
            with closing(store.connect()) as c,c:
                c.execute("BEGIN")
                row=learning._observation(c,sub,key,grant)
                result={"candidate_id":row["candidate_id"],"state":row["state"]} if row and not learning._stale(c,sub,key) else {"state":"held"}
        else:
            result=learning.submit(store,sub,payload)
        if result["state"]=="accepted":
            with closing(store.connect()) as c,c:
                c.execute("BEGIN")
                p=learning._proposal(c,sub,result["candidate_id"],stamp()[:10])
                if p["eligible"] and learning._accepted_integrity(c,sub,p):
                    return "completed","learning_current",result
        return "held","learning_review_required",result
    if stage=="handoff":
        events._consumer(sub,payload["consumer"],payload["stream"])
        # Internal event checkpoint only, never an external delivery assertion.
        with closing(store.connect()) as c,c:
            c.execute("BEGIN")
            event=events._event(c,sub,payload["event_id"])
            if event["correlation"]!=item["item_id"] or event["stream"]!=payload["stream"]:
                raise PermissionError("run_handoff_correlation_mismatch")
            if verify_only:
                receipt=c.execute("""SELECT version FROM technical_fabric_consumer_receipt
                    WHERE project=? AND principal=? AND consumer=? AND event_id=? AND stream=?""",
                    (sub.project,sub.principal,payload["consumer"],payload["event_id"],payload["stream"])).fetchone()
                result={"event_id":payload["event_id"],"checkpoint":receipt[0]} if receipt and receipt[0]==event["version"] else {}
        if not verify_only:
            result=events.consume(store,sub,payload)
        if result.get("event_id")==payload["event_id"] and type(result.get("checkpoint")) is int:
            return "completed","internal_checkpoint_committed",result
        return "held","handoff_not_current",result
    raise ValueError("unsupported_run_stage")


def tick(store,scope,body,header):
    scope.require("tick")
    fields(body,{"manifest","limit","confirm"})
    if body["confirm"] is not True or type(body["limit"]) is not int or not 1<=body["limit"]<=MAX_TICK:
        raise ValueError("invalid_run_tick")
    value=body["manifest"]
    fp,rows=_bind(scope,value)
    rid=_run_id(scope,fp)
    index={(i["item_id"],n):(i,s) for i in value["items"] for n,s in enumerate(i["steps"])}
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        run=_run(c,scope,rid)
        persisted=[tuple(r) for r in c.execute("""SELECT item_id,ordinal,source_id,source_revision,stage,input_digest
            FROM technical_run_step WHERE run_id=? ORDER BY item_id,ordinal""",(rid,))]
        if persisted!=sorted(rows):
            raise ValueError("run_manifest_integrity_hold")
        if run["state"]!="active" or run["next_tick_at"]>stamp():
            return {"schema":SCHEMA,"run_id":rid,"state":run["state"],"processed":0,"reason":"not_due_or_paused"}
        if c.execute("SELECT 1 FROM technical_run_step WHERE run_id=? AND state='running'",(rid,)).fetchone():
            return {"schema":SCHEMA,"run_id":rid,"processed":0,"reason":"running_reservation"}
        due=(datetime.now(timezone.utc)+timedelta(seconds=value["cadence_seconds"])).isoformat(timespec="microseconds")
        c.execute("UPDATE technical_run SET next_tick_at=?,changed_at=? WHERE run_id=?",(due,stamp(),rid))
    results=[]
    for _ in range(body["limit"]):
        # Re-read authorization for every reservation, including expiration.
        current=authorize(header,scope.project)
        current.require("tick")
        if current.principal!=scope.principal or fp not in current.manifests:
            raise PermissionError("run_grant_changed")
        row,token=_claim(store,current,rid,value)
        if row is None:
            break
        item,step=index[(row["item_id"],row["ordinal"])]
        if (row["source_id"],row["source_revision"],row["stage"],row["input_digest"])!=(item["source_id"],item["source_revision"],step["stage"],digest([item["source_sha256"],step["stage"],step["input"]])):
            state,reason,outcome="held","integrity_hold",None
        else:
            try:
                for prior in item["steps"][:row["ordinal"]]:
                    if _classify(store,current,header,item,prior,verify_only=True)[0]!="completed":
                        raise PermissionError("run_predecessor_no_longer_current")
                state,reason,outcome=_classify(store,current,header,item,step)
            except PermissionError:
                state,reason,outcome="held","credential_unavailable",None
            except sqlite3.OperationalError as exc:
                transient=(getattr(exc,"sqlite_errorcode",0)&255) in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED)
                state="retryable" if transient and row["attempts"]+1<MAX_ATTEMPTS else "held"
                reason,outcome=("database_busy" if transient else "integrity_hold"),None
            except (ConnectionError,TimeoutError):
                state="retryable" if row["attempts"]+1<MAX_ATTEMPTS else "held"
                reason,outcome="stage_unavailable",None
            except (ValueError,KeyError):
                state,reason,outcome="held","stage_validation_hold",None
            except sqlite3.Error:
                state,reason,outcome="failed","database_integrity_failure",None
        with closing(store.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            run=_run(c,current,rid)
            saved=dict(c.execute("SELECT * FROM technical_run_step WHERE run_id=? AND item_id=? AND ordinal=?",
                (rid,row["item_id"],row["ordinal"])).fetchone())
            if saved["state"]!="running" or saved["claim_digest"]!=digest(token):
                raise PermissionError("run_claim_lost")
            retry=(datetime.now(timezone.utc)+timedelta(seconds=5*2**row["attempts"])).isoformat(timespec="microseconds") if state=="retryable" else None
            _transition(c,saved,state,reason,retry_at=retry,outcome=digest(outcome) if outcome is not None else None,
                refs=_outcome_refs(outcome))
            _refresh(c,run)
        results.append({"stage":row["stage"],"state":state,"reason":reason})
    return {"schema":SCHEMA,"run_id":rid,"processed":len(results),"items":results,"native_effect":False}


def control(store,scope,body):
    scope.require("control")
    fields(body,{"run_id","action","revision","operation_key","confirm"})
    if body["confirm"] is not True or body["action"] not in ("pause","resume","cancel") or type(body["revision"]) is not int:
        raise ValueError("invalid_run_control")
    rid=body["run_id"]
    operation=opaque(body["operation_key"])
    request=digest(body)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        run=_run(c,scope,rid)
        previous=c.execute("SELECT request_digest,result_json FROM technical_run_control WHERE run_id=? AND operation_key=?",(rid,operation)).fetchone()
        if previous:
            if previous[0]!=request:
                raise ValueError("run_operation_conflict")
            return {**json.loads(previous[1]),"idempotent_replay":True}
        if run["revision"]!=body["revision"]:
            raise ValueError("run_revision_changed")
        action=body["action"]
        if action=="pause" and run["state"]=="active":
            state="paused"
        elif action=="resume" and run["state"]=="paused":
            state="active"
        elif action=="cancel" and run["state"] in ("active","paused","held"):
            state="cancelling"
            for row in c.execute("SELECT * FROM technical_run_step WHERE run_id=? AND state IN ('pending','retryable')",(rid,)).fetchall():
                _transition(c,dict(row),"cancelled","owner_cancelled")
        else:
            raise ValueError("run_control_state")
        now=stamp()
        c.execute("UPDATE technical_run SET state=?,revision=revision+1,changed_at=? WHERE run_id=?",(state,now,rid))
        state=_refresh(c,_run(c,scope,rid))
        result={"schema":SCHEMA,"run_id":rid,"state":state,"revision":_run(c,scope,rid)["revision"]}
        c.execute("INSERT INTO technical_run_control VALUES(?,?,?,?)",(rid,operation,request,json.dumps(result,sort_keys=True)))
        return {**result,"idempotent_replay":False}


def recover_preview(store,scope,body):
    scope.require("recover")
    fields(body,{"run_id","item_id","ordinal"})
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        run=_run(c,scope,body["run_id"])
        row=_recover_row(c,run,body)
        return {"schema":SCHEMA,"preview_token":digest([run["revision"],row]),"state":row["state"],
            "reason":row["reason"],"attempts":row["attempts"],"requires_worker_quiescence":row["state"]=="running"}


def _recover_row(c,run,body):
    if run["state"] not in ("active","held","paused","cancelling"):
        raise ValueError("run_recovery_state")
    if type(body["ordinal"]) is not int:
        raise ValueError("invalid_run_ordinal")
    row=c.execute("SELECT * FROM technical_run_step WHERE run_id=? AND item_id=? AND ordinal=?",
        (run["run_id"],opaque(body["item_id"]),body["ordinal"])).fetchone()
    if not row or not (row["state"]=="running" or row["state"]=="held" and row["reason"] in RECOVERABLE):
        raise ValueError("run_step_not_recoverable")
    return dict(row)


def recover(store,scope,body):
    scope.require("recover")
    fields(body,{"run_id","item_id","ordinal","preview_token","worker_quiesced","correction_ref","confirm"})
    if body["confirm"] is not True or body["worker_quiesced"] is not True:
        raise ValueError("run_recovery_confirmation")
    correction=opaque(body["correction_ref"])
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        run=_run(c,scope,body["run_id"])
        row=_recover_row(c,run,body)
        if opaque(body["preview_token"])!=digest([run["revision"],row]):
            raise ValueError("run_recovery_preview_changed")
        # Operator confirms prior process stopped. Never automatically steal
        # a running reservation on a clock deadline.
        if run["state"]=="cancelling":
            _transition(c,row,"cancelled","operator_quiesced",outcome=digest(correction))
            state=_refresh(c,run)
            return {"schema":SCHEMA,"state":state,"resume_required":False,"native_effect":False}
        _transition(c,row,"pending","operator_revalidated",outcome=digest(correction))
        c.execute("UPDATE technical_run SET state='paused',revision=revision+1,changed_at=? WHERE run_id=?",
            (stamp(),run["run_id"]))
        return {"schema":SCHEMA,"state":"paused","resume_required":True,"native_effect":False}


def inventory(store,scope,rid):
    scope.require("view")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        run=_run(c,scope,rid)
        rows=[dict(r) for r in c.execute("SELECT * FROM technical_run_step WHERE run_id=? ORDER BY item_id,ordinal",(rid,))]
        counts={}
        stages={}
        integrity=0
        for row in rows:
            counts[row["state"]]=counts.get(row["state"],0)+1
            stage=stages.setdefault(row["stage"],{})
            stage[row["state"]]=stage.get(row["state"],0)+1
            event=c.execute("SELECT state,reason,input_digest,outcome_digest FROM technical_run_event WHERE run_id=? AND item_id=? AND ordinal=? AND revision=?",
                (rid,row["item_id"],row["ordinal"],row["revision"])).fetchone()
            if event is None or tuple(event)!=(row["state"],row["reason"],row["input_digest"],row["outcome_digest"]):
                integrity+=1
        return {"schema":SCHEMA,"run_id":rid,"state":run["state"],"revision":run["revision"],
            "counts":counts,"stage_counts":stages,"total_steps":len(rows),"integrity_holds":integrity,
            "all_completed":bool(rows) and counts.get("completed")==len(rows) and integrity==0,
            "items":[{k:r[k] for k in ("item_id","ordinal","stage","state","reason","attempts","revision")} for r in rows],
            "native_effect":False,"host_acceptance":False}


def _outcome_refs(outcome):
    if not isinstance(outcome,dict):
        return []
    refs=[]
    for name in ("sha256","identity_id","assertion_id","edge_id","candidate_id","memory_id","event_id","hold_id"):
        value=outcome.get(name)
        if isinstance(value,str):
            refs.append((name,opaque(value)))
    for value in outcome.get("candidate_ids",[]):
        refs.append(("candidate_id",opaque(value)))
    return sorted(set(refs))



def audit(store,scope,rid):
    scope.require("view")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        _run(c,scope,rid)
        rows=c.execute("""SELECT e.item_id,e.ordinal,e.revision,e.state,e.reason,e.input_digest,e.outcome_digest,e.recorded_at,
            s.source_id,s.source_revision,s.stage FROM technical_run_event e JOIN technical_run_step s
            ON s.run_id=e.run_id AND s.item_id=e.item_id AND s.ordinal=e.ordinal
            WHERE e.run_id=? ORDER BY e.item_id,e.ordinal,e.revision LIMIT 2001""",(rid,)).fetchall()
        items=[]
        for row in rows[:2000]:
            refs=[dict(r) for r in c.execute("""SELECT ref_kind,ref_value FROM technical_run_outcome_ref
                WHERE run_id=? AND item_id=? AND ordinal=? AND revision=? ORDER BY ref_kind,ref_value""",
                (rid,row["item_id"],row["ordinal"],row["revision"]))]
            items.append({**dict(row),"outcome_refs":refs})
        return {"schema":SCHEMA,"run_id":rid,"items":items,"truncated":len(rows)>2000,
            "raw_payloads_included":False,"external_effect_verified":False}


def alerts(store,scope,rid):
    scope.require("view")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        _run(c,scope,rid)
        return {"schema":SCHEMA,"counts":{r[0]:r[1] for r in c.execute(
            "SELECT category,COUNT(*) FROM technical_run_alert WHERE run_id=? GROUP BY category",(rid,))},
            "external_delivery":False}
