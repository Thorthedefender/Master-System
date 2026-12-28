"""Explicit technical fabric event journal with transactional state and delivery.

This opt-in lane does not reinterpret legacy fabric_events or automatically
subscribe existing runtime producers. No arbitrary payloads or personal data.
"""
from contextlib import closing
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
import math
import secrets
from datetime import datetime, timezone, timedelta
from services.identity.msc_identity_enrollment import opaque, fields, digest, stamp

SCHEMA="MSC-FABRIC-EVENT-1.0"
SIGNATURE="technical-state-v1"
ORIGINS={"ingest","memory","learning","orchestration","maintenance"}
TYPES={"state_transition","observation","retry","health"}
STATES={"pending","running","completed","held","failed","retired"}
ACTIONS={"append","consume","view","recover","archive","lease"}
MAX_CHAIN=64
LOOP_LIMIT=16
PENDING_LIMIT=1000
FAILURE_LIMIT=3
MAX_BATCH=100
RETENTION_DAYS=30
ALERT_WINDOW_HOURS=24
DUPLICATE_THRESHOLD=0.5


@dataclass(frozen=True)
class Scope:
    project:str
    principal:str
    actions:frozenset
    streams:dict
    consumers:dict

    def require(self,action):
        if action not in self.actions:
            raise PermissionError("fabric_event_action_denied")


def authorize(header,project):
    project=opaque(project)
    if not isinstance(header,str) or not header.startswith("Bearer ") or not 32<=len(header[7:])<=4096:
        raise PermissionError("fabric_event_auth_required")
    token=hashlib.sha256(header[7:].encode()).hexdigest()
    try:
        grants=json.loads(os.getenv("MSC_TECHNICAL_EVENT_GRANTS","[]"))
        if not isinstance(grants,list) or len(grants)>100:
            raise ValueError()
        matches=[g for g in grants if isinstance(g,dict) and g.get("project")==project
            and isinstance(g.get("token_sha256"),str) and hmac.compare_digest(g["token_sha256"],token)]
        if len(matches)!=1:
            raise PermissionError("fabric_event_auth_required")
        g=matches[0]
        if not isinstance(g["actions"],list) or any(a not in ACTIONS for a in g["actions"]):
            raise ValueError()
        streams={}
        if not isinstance(g["streams"],list) or len(g["streams"])>1000:
            raise ValueError()
        for row in g["streams"]:
            fields(row,{"stream","origin","permission_ref"})
            stream=opaque(row["stream"])
            if stream in streams or row["origin"] not in ORIGINS:
                raise ValueError()
            streams[stream]=(row["origin"],digest(opaque(row["permission_ref"])))
        consumers={}
        rows=g.get("consumers",[])
        if not isinstance(rows,list) or len(rows)>100:
            raise ValueError()
        for row in rows:
            fields(row,{"consumer","streams"})
            consumer=opaque(row["consumer"])
            if consumer in consumers or not isinstance(row["streams"],list) or any(s not in streams for s in row["streams"]):
                raise ValueError()
            consumers[consumer]=frozenset(row["streams"])
        return Scope(project,opaque(g["principal"]),frozenset(g["actions"]),streams,consumers)
    except (ValueError,TypeError,KeyError,RecursionError):
        raise PermissionError("fabric_event_grant_invalid") from None


def install(c):
    c.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS technical_fabric_stream(
            project TEXT NOT NULL, principal TEXT NOT NULL, stream TEXT NOT NULL,
            permission_digest TEXT NOT NULL, origin TEXT NOT NULL, version INTEGER NOT NULL,
            state TEXT NOT NULL, signature TEXT NOT NULL,
            PRIMARY KEY(project,principal,stream)
        );
        CREATE TABLE IF NOT EXISTS technical_fabric_event(
            event_id TEXT PRIMARY KEY, project TEXT NOT NULL, principal TEXT NOT NULL,
            stream TEXT NOT NULL, permission_digest TEXT NOT NULL, schema_version TEXT NOT NULL,
            event_type TEXT NOT NULL, origin TEXT NOT NULL, operation_key TEXT NOT NULL,
            correlation TEXT NOT NULL, parent_id TEXT, version INTEGER NOT NULL,
            payload_digest TEXT NOT NULL, state TEXT, signature TEXT, created_at TEXT NOT NULL,
            UNIQUE(project,principal,stream,operation_key),
            UNIQUE(project,principal,stream,version),
            FOREIGN KEY(parent_id) REFERENCES technical_fabric_event(event_id)
        );
        CREATE INDEX IF NOT EXISTS idx_technical_fabric_event_scope
            ON technical_fabric_event(project,principal,stream,version);
        CREATE TABLE IF NOT EXISTS technical_fabric_occurrence(
            project TEXT NOT NULL, principal TEXT NOT NULL, stream TEXT NOT NULL,
            occurrence_key TEXT NOT NULL, operation_key TEXT NOT NULL, request_digest TEXT NOT NULL,
            event_id TEXT, disposition TEXT NOT NULL, receipt_json TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,stream,occurrence_key)
        );
        CREATE TABLE IF NOT EXISTS technical_fabric_operation(
            project TEXT NOT NULL, principal TEXT NOT NULL, stream TEXT NOT NULL,
            operation_key TEXT NOT NULL, payload_digest TEXT NOT NULL, receipt_json TEXT NOT NULL,
            PRIMARY KEY(project,principal,stream,operation_key)
        );
        CREATE TABLE IF NOT EXISTS technical_fabric_outbox(
            event_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
            FOREIGN KEY(event_id) REFERENCES technical_fabric_event(event_id)
        );
        CREATE TABLE IF NOT EXISTS technical_fabric_checkpoint(
            project TEXT NOT NULL, principal TEXT NOT NULL, consumer TEXT NOT NULL,
            stream TEXT NOT NULL, version INTEGER NOT NULL,
            PRIMARY KEY(project,principal,consumer,stream)
        );
        CREATE TABLE IF NOT EXISTS technical_fabric_consumer_receipt(
            project TEXT NOT NULL, principal TEXT NOT NULL, consumer TEXT NOT NULL,
            event_id TEXT NOT NULL, stream TEXT NOT NULL, version INTEGER NOT NULL,
            state TEXT, created_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,consumer,event_id),
            FOREIGN KEY(event_id) REFERENCES technical_fabric_event(event_id)
        );
        CREATE TABLE IF NOT EXISTS technical_fabric_loop(
            project TEXT NOT NULL, principal TEXT NOT NULL, stream TEXT NOT NULL,
            correlation TEXT NOT NULL, epoch INTEGER NOT NULL, iterations INTEGER NOT NULL,
            held INTEGER NOT NULL, changed_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,stream,correlation)
        );
        CREATE TABLE IF NOT EXISTS technical_fabric_recovery(
            recovery_id TEXT PRIMARY KEY, project TEXT NOT NULL, principal TEXT NOT NULL,
            stream TEXT NOT NULL, kind TEXT NOT NULL, request_digest TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS technical_fabric_subscription(
            project TEXT NOT NULL, principal TEXT NOT NULL, stream TEXT NOT NULL,
            consumer TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,stream,consumer)
        );
        CREATE TABLE IF NOT EXISTS technical_fabric_lease(
            project TEXT NOT NULL, principal TEXT NOT NULL, stream TEXT NOT NULL,
            consumer TEXT NOT NULL, generation INTEGER NOT NULL, token_digest TEXT NOT NULL,
            expires_at TEXT NOT NULL, PRIMARY KEY(project,principal,stream,consumer)
        );
        CREATE TABLE IF NOT EXISTS technical_fabric_failure(
            project TEXT NOT NULL, principal TEXT NOT NULL, stream TEXT NOT NULL,
            consumer TEXT NOT NULL, event_id TEXT NOT NULL, attempts INTEGER NOT NULL,
            state TEXT NOT NULL, reason TEXT NOT NULL, changed_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,stream,consumer,event_id)
        );
        CREATE TABLE IF NOT EXISTS technical_fabric_failure_receipt(
            project TEXT NOT NULL, principal TEXT NOT NULL, stream TEXT NOT NULL,
            consumer TEXT NOT NULL, operation_key TEXT NOT NULL, request_digest TEXT NOT NULL,
            result_json TEXT NOT NULL, PRIMARY KEY(project,principal,stream,consumer,operation_key)
        );
        CREATE TABLE IF NOT EXISTS technical_fabric_occurrence_archive(
            project TEXT NOT NULL, principal TEXT NOT NULL, stream TEXT NOT NULL,
            occurrence_key TEXT NOT NULL, operation_key TEXT NOT NULL, request_digest TEXT NOT NULL,
            event_id TEXT, disposition TEXT NOT NULL, receipt_json TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,stream,occurrence_key)
        );
        CREATE INDEX IF NOT EXISTS idx_fabric_event_parent ON technical_fabric_event(parent_id);
        CREATE INDEX IF NOT EXISTS idx_fabric_occurrence_window ON technical_fabric_occurrence(project,principal,stream,created_at);
        CREATE INDEX IF NOT EXISTS idx_fabric_archive_window ON technical_fabric_occurrence_archive(project,principal,stream,created_at);
        CREATE INDEX IF NOT EXISTS idx_fabric_failure_state ON technical_fabric_failure(project,principal,stream,consumer,state);
        CREATE INDEX IF NOT EXISTS idx_fabric_loop_hold ON technical_fabric_loop(project,principal,stream,held);
        CREATE TABLE IF NOT EXISTS technical_fabric_alert(
            alert_id TEXT PRIMARY KEY, project TEXT NOT NULL, principal TEXT NOT NULL, stream TEXT NOT NULL,
            kind TEXT NOT NULL, signature TEXT NOT NULL, window_start TEXT NOT NULL, created_at TEXT NOT NULL
        );
        COMMIT;
    """)


class Journal:
    def __init__(self,connect):
        self.connect=connect


def _stream(scope,stream):
    stream=opaque(stream)
    if stream not in scope.streams:
        raise PermissionError("fabric_event_stream_denied")
    return (scope.project,scope.principal,stream)


def _state(c,scope,stream):
    args=_stream(scope,stream)
    origin,permission=scope.streams[stream]
    row=c.execute("SELECT * FROM technical_fabric_stream WHERE project=? AND principal=? AND stream=?",args).fetchone()
    if row and (row["origin"],row["permission_digest"])!=(origin,permission):
        raise PermissionError("fabric_event_permission_changed")
    return dict(row) if row else {"version":0,"state":"pending","signature":digest([SIGNATURE,"pending"])}


def _event(c,scope,eid):
    row=c.execute("SELECT * FROM technical_fabric_event WHERE event_id=? AND project=? AND principal=?",
        (opaque(eid),scope.project,scope.principal)).fetchone()
    if row is None or row["stream"] not in scope.streams:
        raise PermissionError("fabric_event_unavailable")
    if (row["origin"],row["permission_digest"])!=scope.streams[row["stream"]] or row["schema_version"]!=SCHEMA:
        raise PermissionError("fabric_event_unverified")
    expected="event-"+digest([SCHEMA,scope.project,scope.principal,row["stream"],row["operation_key"]])
    if eid!=expected:
        raise PermissionError("fabric_event_identity_changed")
    expected_payload=digest([SCHEMA,scope.project,scope.principal,row["stream"],row["permission_digest"],row["origin"],
        row["operation_key"],row["event_type"],row["correlation"],row["parent_id"],row["version"]-1,row["state"]])
    if (row["payload_digest"]!=expected_payload or row["event_type"] not in ("observation","state_transition")
        or (row["event_type"]=="state_transition" and (row["state"] not in STATES or row["signature"]!=digest([SIGNATURE,row["state"]])))
        or (row["event_type"]=="observation" and (row["state"] is not None or row["signature"] is not None))):
        raise ValueError("fabric_event_integrity_hold")
    return dict(row)


def _causal(c,scope,parent,correlation,new_id):
    seen={new_id}
    depth=0
    while parent is not None:
        if parent in seen:
            raise ValueError("fabric_causal_cycle")
        if depth>=MAX_CHAIN:
            raise ValueError("fabric_causal_depth_limit")
        seen.add(parent)
        row=_event(c,scope,parent)
        if row["correlation"]!=correlation:
            raise ValueError("fabric_correlation_mismatch")
        parent=row["parent_id"]
        depth+=1


def append(store,scope,body):
    scope.require("append")
    fields(body,{"stream","operation_key","occurrence_key","event_type","correlation","expected_version","confirm"},
        {"parent_id","state","schema_version","worker","lease_token"})
    if body["confirm"] is not True or type(body["expected_version"]) is not int or body["expected_version"]<0:
        raise ValueError("invalid_fabric_append")
    if body.get("schema_version",SCHEMA)!=SCHEMA:
        raise ValueError("unsupported_fabric_event_schema")
    stream=opaque(body["stream"])
    args=_stream(scope,stream)
    origin,permission=scope.streams[stream]
    operation=opaque(body["operation_key"])
    occurrence=opaque(body["occurrence_key"])
    correlation=opaque(body["correlation"])
    parent=body.get("parent_id")
    if parent is not None:
        opaque(parent)
    typ=body["event_type"]
    if typ not in TYPES:
        raise ValueError("unsupported_fabric_event_type")
    state=body.get("state")
    if (typ=="state_transition" and state not in STATES) or (typ!="state_transition" and state is not None):
        raise ValueError("invalid_fabric_event_state")
    fingerprint=digest([SCHEMA,*args,permission,origin,operation,typ,correlation,parent,body["expected_version"],state])
    eid="event-"+digest([SCHEMA,*args,operation])
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        current=_state(c,scope,stream)
        # Bind permission even for a telemetry-only or no-op stream, so a
        # later credential cannot inherit occurrence receipts by reusing a name.
        c.execute("INSERT OR IGNORE INTO technical_fabric_stream VALUES(?,?,?,?,?,?,?,?)",
            (*args,permission,origin,current["version"],current["state"],current["signature"]))
        _register_subscriptions(c,scope,stream)
        if "worker" in body or "lease_token" in body:
            worker=body.get("worker")
            _consumer(scope,worker,stream)
            _lease_guard(c,scope,worker,stream,body.get("lease_token"),required=True)
            # An explicitly identified derivative publisher must prove that it
            # consumed an authorized useful parent. Observations/telemetry are
            # not a license to schedule another mutation.
            if parent is None:
                raise ValueError("fabric_derivative_parent_required")
            parent_event=_event(c,scope,parent)
            _consumer(scope,worker,parent_event["stream"])
            if parent_event["event_type"]!="state_transition" or not c.execute(
                """SELECT 1 FROM technical_fabric_consumer_receipt WHERE project=? AND principal=?
                AND consumer=? AND event_id=? AND stream=? AND version=?""",
                (*args[:2],worker,parent,parent_event["stream"],parent_event["version"])).fetchone():
                raise PermissionError("fabric_derivative_parent_not_consumed")
        old=c.execute("""SELECT request_digest,receipt_json FROM technical_fabric_occurrence
            WHERE project=? AND principal=? AND stream=? AND occurrence_key=?
            UNION ALL SELECT request_digest,receipt_json FROM technical_fabric_occurrence_archive
            WHERE project=? AND principal=? AND stream=? AND occurrence_key=?""",(*args,occurrence,*args,occurrence)).fetchone()
        if old:
            if old["request_digest"]!=fingerprint:
                raise ValueError("fabric_occurrence_collision")
            return {**json.loads(old["receipt_json"]),"idempotent_replay":True}
        previous=c.execute("""SELECT payload_digest,receipt_json FROM technical_fabric_operation
            WHERE project=? AND principal=? AND stream=? AND operation_key=?""",(*args,operation)).fetchone()
        now=stamp()
        if previous:
            if previous["payload_digest"]!=fingerprint:
                raise ValueError("fabric_payload_collision")
            receipt=json.loads(previous["receipt_json"])
            disposition="duplicate"
        else:
            _causal(c,scope,parent,correlation,eid)
            if body["expected_version"]!=current["version"]:
                raise ValueError("fabric_missing_predecessor" if body["expected_version"]>current["version"] else "fabric_stale_version")
            signature=digest([SIGNATURE,state]) if state is not None else None
            if typ=="state_transition" and signature==current["signature"]:
                disposition="noop"
                receipt={"schema":SCHEMA,"event_id":None,"version":current["version"],"disposition":disposition,
                    "state_changed":False,"scheduled":False}
            elif typ in ("retry","health"):
                disposition="telemetry"
                receipt={"schema":SCHEMA,"event_id":None,"version":current["version"],"disposition":disposition,
                    "state_changed":False,"scheduled":False}
            elif _loop_blocked(c,args,correlation,now):
                disposition="loop_held"
                receipt={"schema":SCHEMA,"event_id":None,"version":current["version"],"disposition":disposition,
                    "state_changed":False,"scheduled":False}
            elif _backlog(c,args,current["version"])>=PENDING_LIMIT:
                # Do not burn the logical operation key on transient backpressure.
                return {"schema":SCHEMA,"disposition":"backpressure","reason":"pending_limit",
                    "version":current["version"],"scheduled":False,"retryable":True}
            else:
                disposition="appended"
                version=current["version"]+1
                effective=state if typ=="state_transition" else current["state"]
                effective_signature=signature if typ=="state_transition" else current["signature"]
                c.execute("""INSERT INTO technical_fabric_stream VALUES(?,?,?,?,?,?,?,?)
                    ON CONFLICT(project,principal,stream) DO UPDATE SET version=excluded.version,
                    state=excluded.state,signature=excluded.signature""",
                    (*args,permission,origin,version,effective,effective_signature))
                c.execute("INSERT INTO technical_fabric_event VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (eid,*args,permission,SCHEMA,typ,origin,operation,correlation,parent,version,fingerprint,state,signature,now))
                c.execute("INSERT INTO technical_fabric_outbox VALUES(?,?)",(eid,now))
                _loop_increment(c,args,correlation,now)
                receipt={"schema":SCHEMA,"event_id":eid,"version":version,"disposition":disposition,
                    "state_changed":typ=="state_transition","scheduled":True}
            c.execute("INSERT INTO technical_fabric_operation VALUES(?,?,?,?,?,?)",
                (*args,operation,fingerprint,json.dumps(receipt,sort_keys=True)))
        c.execute("INSERT INTO technical_fabric_occurrence VALUES(?,?,?,?,?,?,?,?,?,?)",
            (*args,occurrence,operation,fingerprint,receipt["event_id"],disposition,json.dumps(receipt,sort_keys=True),now))
        return {**receipt,"occurrence_disposition":disposition,"idempotent_replay":previous is not None}


def _consumer(scope,consumer,stream):
    scope.require("consume")
    consumer=opaque(consumer)
    if stream not in scope.consumers.get(consumer,frozenset()):
        raise PermissionError("fabric_consumer_scope_denied")
    return _stream(scope,stream)


def _checkpoint(c,scope,consumer,stream):
    row=c.execute("SELECT version FROM technical_fabric_checkpoint WHERE project=? AND principal=? AND consumer=? AND stream=?",
        (scope.project,scope.principal,consumer,stream)).fetchone()
    return row[0] if row else 0


def pending(store,scope,consumer,stream,limit=50):
    args=_consumer(scope,consumer,stream)
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid_fabric_page_limit")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        _state(c,scope,stream)
        cursor=_checkpoint(c,scope,consumer,stream)
        blocked=_blocked(c,args,consumer)
        if blocked:
            return {"schema":SCHEMA,"items":[],"checkpoint":cursor,"gap":False,"blocked":True,"reason":blocked,
                "delivery":"scoped_pull","external_effect":False}
        rows=c.execute("""SELECT e.event_id FROM technical_fabric_event e JOIN technical_fabric_outbox o ON o.event_id=e.event_id
            WHERE e.project=? AND e.principal=? AND e.stream=? AND e.version>? ORDER BY e.version LIMIT ?""",(*args,cursor,limit)).fetchall()
        items=[]
        expected=cursor+1
        for row in rows:
            event=_event(c,scope,row["event_id"])
            if event["version"]!=expected:
                break
            public={k:event[k] for k in ("event_id","stream","version","event_type","state","correlation","parent_id")}
            if event["parent_id"] is not None:
                try:
                    _event(c,scope,event["parent_id"])
                except PermissionError:
                    public["parent_id"]=None
                    public["parent_unavailable"]=True
            items.append(public)
            expected+=1
        current=_state(c,scope,stream)
        gap=len(items)<len(rows) or (len(rows)<limit and expected<=current["version"])
        return {"schema":SCHEMA,"items":items,"checkpoint":cursor,"gap":gap,
            "delivery":"scoped_pull","external_effect":False}


def consume(store,scope,body):
    fields(body,{"consumer","stream","event_id","confirm"},{"lease_token"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    consumer,stream=body["consumer"],body["stream"]
    args=_consumer(scope,consumer,stream)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        _state(c,scope,stream)
        _register_subscriptions(c,scope,stream)
        _lease_guard(c,scope,consumer,stream,body.get("lease_token"))
        event=_event(c,scope,body["event_id"])
        if event["stream"]!=stream:
            raise PermissionError("fabric_consumer_scope_denied")
        receipt=c.execute("""SELECT version FROM technical_fabric_consumer_receipt
            WHERE project=? AND principal=? AND consumer=? AND event_id=?""",
            (*args[:2],consumer,event["event_id"])).fetchone()
        cursor=_checkpoint(c,scope,consumer,stream)
        if receipt:
            if receipt["version"]!=event["version"] or cursor<event["version"]:
                raise ValueError("fabric_checkpoint_integrity_hold")
            return {"schema":SCHEMA,"event_id":event["event_id"],"checkpoint":cursor,"idempotent_replay":True,"external_effect":False}
        blocked=_blocked(c,args,consumer)
        if blocked:
            return {"schema":SCHEMA,"state":"held","reason":blocked,"checkpoint":cursor,"external_effect":False}
        if event["version"]!=cursor+1:
            return {"schema":SCHEMA,"state":"held","reason":"missing_predecessor" if event["version"]>cursor+1 else "stale_event",
                "checkpoint":cursor,"external_effect":False}
        if not c.execute("SELECT 1 FROM technical_fabric_outbox WHERE event_id=?",(event["event_id"],)).fetchone():
            raise ValueError("fabric_outbox_missing")
        c.execute("UPDATE technical_fabric_failure SET state='resolved',changed_at=? WHERE project=? AND principal=? AND stream=? AND consumer=? AND event_id=?",(stamp(),*args,consumer,event["event_id"]))
        c.execute("INSERT INTO technical_fabric_consumer_receipt VALUES(?,?,?,?,?,?,?,?)",
            (*args[:2],consumer,event["event_id"],stream,event["version"],event["state"],stamp()))
        c.execute("""INSERT INTO technical_fabric_checkpoint VALUES(?,?,?,?,?)
            ON CONFLICT(project,principal,consumer,stream) DO UPDATE SET version=excluded.version""",
            (*args[:2],consumer,stream,event["version"]))
        return {"schema":SCHEMA,"event_id":event["event_id"],"checkpoint":event["version"],"idempotent_replay":False,"external_effect":False}


def census(store,scope):
    scope.require("view")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        types={}
        origins={}
        dispositions={}
        logical=physical=0
        for stream in sorted(scope.streams):
            args=_stream(scope,stream)
            _state(c,scope,stream)
            origin,permission=scope.streams[stream]
            for r in c.execute("""SELECT event_type,origin,count(*) AS n FROM technical_fabric_event WHERE project=? AND principal=?
                AND stream=? AND permission_digest=? AND schema_version=? GROUP BY event_type,origin""",(*args,permission,SCHEMA)):
                typ=r["event_type"] if r["event_type"] in TYPES else "unknown"
                src=r["origin"] if r["origin"] in ORIGINS else "unknown"
                types[typ]=types.get(typ,0)+r["n"]
                origins[src]=origins.get(src,0)+r["n"]
                logical+=r["n"]
            for r in c.execute("""SELECT disposition,count(*) AS n FROM (SELECT disposition FROM technical_fabric_occurrence
                WHERE project=? AND principal=? AND stream=? UNION ALL SELECT disposition FROM technical_fabric_occurrence_archive
                WHERE project=? AND principal=? AND stream=?) GROUP BY disposition""",(*args,*args)):
                label=r["disposition"] if r["disposition"] in ("appended","duplicate","noop","telemetry","loop_held") else "unknown"
                dispositions[label]=dispositions.get(label,0)+r["n"]
                physical+=r["n"]
        return {"schema":SCHEMA,"logical_events":logical,"physical_occurrence_receipts":physical,
            "event_types":types,"origins":origins,"dispositions":dispositions,
            "legacy_event_count":None,"read_only":True,"scope":"current_stream_grants"}


def _register_subscriptions(c,scope,stream):
    args=_stream(scope,stream)
    c.executemany("INSERT OR IGNORE INTO technical_fabric_subscription VALUES(?,?,?,?,?)",
        [(*args,consumer,stamp()) for consumer,streams in scope.consumers.items() if stream in streams])


def _backlog(c,args,version):
    row=c.execute("""SELECT MIN(COALESCE(p.version,0)) FROM technical_fabric_subscription s
        LEFT JOIN technical_fabric_checkpoint p ON p.project=s.project AND p.principal=s.principal
        AND p.stream=s.stream AND p.consumer=s.consumer
        WHERE s.project=? AND s.principal=? AND s.stream=?""",args).fetchone()
    return max(0,version-(row[0] or 0))


def _loop(c,args,correlation):
    row=c.execute("""SELECT epoch,iterations,held,changed_at FROM technical_fabric_loop
        WHERE project=? AND principal=? AND stream=? AND correlation=?""",(*args,correlation)).fetchone()
    return dict(row) if row else {"epoch":0,"iterations":0,"held":0,"changed_at":None}


def _loop_blocked(c,args,correlation,now):
    row=_loop(c,args,correlation)
    if row["held"] or row["iterations"]>=LOOP_LIMIT:
        if not row["held"]:
            c.execute("UPDATE technical_fabric_loop SET held=1,changed_at=? WHERE project=? AND principal=? AND stream=? AND correlation=?",
                (now,*args,correlation))
        return True
    return False


def _loop_increment(c,args,correlation,now):
    c.execute("""INSERT INTO technical_fabric_loop VALUES(?,?,?,?,?,?,?,?)
        ON CONFLICT(project,principal,stream,correlation) DO UPDATE SET
        iterations=technical_fabric_loop.iterations+1,changed_at=excluded.changed_at""",
        (*args,correlation,0,1,0,now))


def _recovery_token(scope,kind,key,state):
    return digest([SCHEMA,scope.project,scope.principal,kind,key,state])


def loop_preview(store,scope,body):
    scope.require("recover")
    fields(body,{"stream","correlation"})
    stream,correlation=opaque(body["stream"]),opaque(body["correlation"])
    args=_stream(scope,stream)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        state=_state(c,scope,stream)
        row=_loop(c,args,correlation)
        if not row["held"]:
            raise ValueError("fabric_loop_not_held")
        token=_recovery_token(scope,"loop",[stream,correlation],[row,state["version"],state["signature"]])
        return {"schema":SCHEMA,"preview_token":token,"epoch":row["epoch"],"iterations":row["iterations"],
            "version":state["version"],"new_operation_required":True}


def loop_release(store,scope,body):
    scope.require("recover")
    fields(body,{"stream","correlation","preview_token","correction_ref","confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    stream,correlation=opaque(body["stream"]),opaque(body["correlation"])
    correction=opaque(body["correction_ref"])
    args=_stream(scope,stream)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        state=_state(c,scope,stream)
        row=_loop(c,args,correlation)
        token=_recovery_token(scope,"loop",[stream,correlation],[row,state["version"],state["signature"]])
        if not row["held"] or token!=opaque(body["preview_token"]):
            raise ValueError("fabric_loop_preview_changed")
        now=stamp()
        c.execute("UPDATE technical_fabric_loop SET epoch=epoch+1,iterations=0,held=0,changed_at=? WHERE project=? AND principal=? AND stream=? AND correlation=?",
            (now,*args,correlation))
        rid="recovery-"+digest([token,correction])
        c.execute("INSERT INTO technical_fabric_recovery VALUES(?,?,?,?,?,?,?)",
            (rid,*args,"loop_release",digest([token,correction]),now))
        return {"schema":SCHEMA,"recovery_id":rid,"epoch":row["epoch"]+1,"scheduled":False,
            "new_operation_required":True}


def _lease_guard(c,scope,consumer,stream,token,required=False):
    args=_stream(scope,stream)
    row=c.execute("SELECT generation,token_digest,expires_at FROM technical_fabric_lease WHERE project=? AND principal=? AND stream=? AND consumer=?",
        (*args,consumer)).fetchone()
    if row is None and token is None and not required:
        return
    if row is None or not isinstance(token,str) or row["expires_at"]<=stamp() or not hmac.compare_digest(row["token_digest"],digest(token)):
        raise PermissionError("fabric_lease_lost")


def acquire_lease(store,scope,body):
    scope.require("lease")
    fields(body,{"consumer","stream","seconds","confirm"},{"lease_token"})
    consumer,stream=opaque(body["consumer"]),opaque(body["stream"])
    args=_consumer(scope,consumer,stream)
    seconds=body["seconds"]
    if body["confirm"] is not True or type(seconds) is not int or not 1<=seconds<=300:
        raise ValueError("invalid_fabric_lease")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        _state(c,scope,stream)
        _register_subscriptions(c,scope,stream)
        row=c.execute("SELECT * FROM technical_fabric_lease WHERE project=? AND principal=? AND stream=? AND consumer=?",(*args,consumer)).fetchone()
        now=stamp()
        if row and row["expires_at"]>now:
            _lease_guard(c,scope,consumer,stream,body.get("lease_token"),required=True)
        generation=row["generation"]+1 if row else 1
        token=secrets.token_hex(32)
        expiry=(datetime.fromisoformat(now)+timedelta(seconds=seconds)).isoformat(timespec="microseconds")
        c.execute("""INSERT INTO technical_fabric_lease VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(project,principal,stream,consumer) DO UPDATE SET generation=excluded.generation,
            token_digest=excluded.token_digest,expires_at=excluded.expires_at""",
            (*args,consumer,generation,digest(token),expiry))
        return {"schema":SCHEMA,"generation":generation,"lease_token":token,"expires_at":expiry}


def _blocked(c,args,consumer):
    row=c.execute("""SELECT state FROM technical_fabric_failure WHERE project=? AND principal=? AND stream=? AND consumer=?
        AND state IN ('open','dead_letter') ORDER BY CASE state WHEN 'dead_letter' THEN 0 ELSE 1 END LIMIT 1""",(*args,consumer)).fetchone()
    return row[0] if row else None


def report_failure(store,scope,body):
    fields(body,{"consumer","stream","event_id","operation_key","reason","confirm"},{"lease_token"})
    if body["confirm"] is not True or body["reason"] not in ("transient","poison"):
        raise ValueError("invalid_fabric_failure")
    consumer,stream=opaque(body["consumer"]),opaque(body["stream"])
    args=_consumer(scope,consumer,stream)
    operation=opaque(body["operation_key"])
    request=digest([body["event_id"],body["reason"]])
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        _state(c,scope,stream)
        _lease_guard(c,scope,consumer,stream,body.get("lease_token"))
        event=_event(c,scope,body["event_id"])
        if event["stream"]!=stream:
            raise PermissionError("fabric_consumer_scope_denied")
        previous=c.execute("""SELECT request_digest,result_json FROM technical_fabric_failure_receipt
            WHERE project=? AND principal=? AND stream=? AND consumer=? AND operation_key=?""",(*args,consumer,operation)).fetchone()
        if previous:
            if previous["request_digest"]!=request:
                raise ValueError("fabric_failure_collision")
            return {**json.loads(previous["result_json"]),"idempotent_replay":True}
        if event["version"]!=_checkpoint(c,scope,consumer,stream)+1 or _blocked(c,args,consumer):
            raise ValueError("fabric_failure_not_current")
        old=c.execute("""SELECT attempts FROM technical_fabric_failure WHERE project=? AND principal=? AND stream=? AND consumer=? AND event_id=?""",
            (*args,consumer,event["event_id"])).fetchone()
        attempts=(old[0] if old else 0)+1
        state="dead_letter" if body["reason"]=="poison" else "open" if attempts>=FAILURE_LIMIT else "retryable"
        now=stamp()
        c.execute("""INSERT INTO technical_fabric_failure VALUES(?,?,?,?,?,?,?,?,?)
            ON CONFLICT(project,principal,stream,consumer,event_id) DO UPDATE SET
            attempts=excluded.attempts,state=excluded.state,reason=excluded.reason,changed_at=excluded.changed_at""",
            (*args,consumer,event["event_id"],attempts,state,body["reason"],now))
        result={"schema":SCHEMA,"state":state,"attempts":attempts,"checkpoint_advanced":False}
        c.execute("INSERT INTO technical_fabric_failure_receipt VALUES(?,?,?,?,?,?,?)",
            (*args,consumer,operation,request,json.dumps(result,sort_keys=True)))
        return {**result,"idempotent_replay":False}


def _failure_plan(c,scope,body):
    consumer,stream=opaque(body["consumer"]),opaque(body["stream"])
    args=_consumer(scope,consumer,stream)
    _state(c,scope,stream)
    event=_event(c,scope,body["event_id"])
    if event["stream"]!=stream or event["version"]!=_checkpoint(c,scope,consumer,stream)+1:
        raise ValueError("fabric_failure_not_current")
    row=c.execute("""SELECT attempts,state,reason,changed_at FROM technical_fabric_failure
        WHERE project=? AND principal=? AND stream=? AND consumer=? AND event_id=?""",(*args,consumer,event["event_id"])).fetchone()
    if not row or row["state"] not in ("open","dead_letter"):
        raise ValueError("fabric_failure_not_held")
    token=_recovery_token(scope,"failure",[stream,consumer,event["event_id"]],[dict(row),event["payload_digest"]])
    return args,consumer,event,dict(row),token


def failure_preview(store,scope,body):
    scope.require("recover")
    fields(body,{"consumer","stream","event_id"})
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        _,_,_,row,token=_failure_plan(c,scope,body)
        return {"schema":SCHEMA,"preview_token":token,"state":row["state"],"attempts":row["attempts"],
            "reason":row["reason"],"immutable_event":True}


def failure_release(store,scope,body):
    scope.require("recover")
    fields(body,{"consumer","stream","event_id","preview_token","correction_ref","confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    correction=opaque(body["correction_ref"])
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        args,consumer,event,row,token=_failure_plan(c,scope,body)
        if token!=opaque(body["preview_token"]):
            raise ValueError("fabric_failure_preview_changed")
        now=stamp()
        c.execute("""UPDATE technical_fabric_failure SET state='retryable',attempts=0,changed_at=?
            WHERE project=? AND principal=? AND stream=? AND consumer=? AND event_id=?""",(now,*args,consumer,event["event_id"]))
        rid="recovery-"+digest([token,correction])
        c.execute("INSERT INTO technical_fabric_recovery VALUES(?,?,?,?,?,?,?)",
            (rid,*args,"failure_release",digest([token,correction]),now))
        return {"schema":SCHEMA,"recovery_id":rid,"state":"retryable","checkpoint_advanced":False,"event_rewritten":False}


def consume_batch(store,scope,body):
    """One receipt transaction per event; round-robin within an explicit batch."""
    fields(body,{"consumer","streams","limit","confirm"},{"lease_tokens"})
    consumer=opaque(body["consumer"])
    streams=body["streams"]
    limit=body["limit"]
    if body["confirm"] is not True or not isinstance(streams,list) or not 1<=len(streams)<=20 or type(limit) is not int or not 1<=limit<=MAX_BATCH:
        raise ValueError("invalid_fabric_batch")
    streams=[opaque(s) for s in streams]
    if len(set(streams))!=len(streams):
        raise ValueError("duplicate_fabric_stream")
    tokens=body.get("lease_tokens",{})
    if not isinstance(tokens,dict) or set(tokens)-set(streams):
        raise ValueError("invalid_fabric_batch_tokens")
    for stream in streams:
        _consumer(scope,consumer,stream)
    results=[]
    active=list(streams)
    while active and len(results)<limit:
        next_round=[]
        for stream in active:
            if len(results)>=limit:
                break
            page=pending(store,scope,consumer,stream,1)
            if not page["items"]:
                continue
            event=page["items"][0]
            try:
                result=consume(store,scope,{"consumer":consumer,"stream":stream,"event_id":event["event_id"],
                    "confirm":True,**({"lease_token":tokens[stream]} if stream in tokens else {})})
            except PermissionError:
                results.append({"stream":stream,"state":"held","reason":"authorization_or_lease_changed"})
                continue
            results.append({"stream":stream,**result})
            if result.get("state")!="held":
                next_round.append(stream)
        active=next_round
    return {"schema":SCHEMA,"items":results,"round_robin":True,"atomic_per_event":True,"external_effect":False}


def _archive_plan(c,scope,stream,cutoff,limit):
    args=_stream(scope,stream)
    _state(c,scope,stream)
    rows=[tuple(r) for r in c.execute("""SELECT * FROM technical_fabric_occurrence
        WHERE project=? AND principal=? AND stream=? AND created_at<=? ORDER BY created_at,occurrence_key LIMIT ?""",
        (*args,cutoff,limit))]
    token=digest([SCHEMA,"occurrence-archive-v1",list(args),cutoff,limit,rows])
    return args,rows,token


def _archive_request(body,commit=False):
    fields(body,{"stream","cutoff","limit"}|({"preview_token","confirm"} if commit else set()))
    stream=opaque(body["stream"])
    cutoff=body["cutoff"]
    if not isinstance(cutoff,str):
        raise ValueError("invalid_archive_cutoff")
    dt=datetime.fromisoformat(cutoff)
    if dt.tzinfo is None or dt>datetime.now(timezone.utc)-timedelta(days=RETENTION_DAYS):
        raise ValueError("fabric_retention_window")
    cutoff=dt.astimezone(timezone.utc).isoformat(timespec="microseconds")
    limit=body["limit"]
    if type(limit) is not int or not 1<=limit<=1000:
        raise ValueError("invalid_archive_limit")
    return stream,cutoff,limit


def archive_preview(store,scope,body):
    scope.require("archive")
    stream,cutoff,limit=_archive_request(body)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        _,rows,token=_archive_plan(c,scope,stream,cutoff,limit)
        return {"schema":SCHEMA,"preview_token":token,"row_count":len(rows),"cutoff":cutoff,
            "retention_days":RETENTION_DAYS,"logical_events_preserved":True,"read_only":True}


def archive_commit(store,scope,body):
    scope.require("archive")
    stream,cutoff,limit=_archive_request(body,True)
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        args,rows,token=_archive_plan(c,scope,stream,cutoff,limit)
        if token!=opaque(body["preview_token"]):
            raise ValueError("fabric_archive_preview_changed")
        c.executemany("INSERT INTO technical_fabric_occurrence_archive VALUES(?,?,?,?,?,?,?,?,?,?)",rows)
        for row in rows:
            archived=c.execute("""SELECT * FROM technical_fabric_occurrence_archive
                WHERE project=? AND principal=? AND stream=? AND occurrence_key=?""",(*args,row[3])).fetchone()
            if archived is None or tuple(archived)!=row:
                raise ValueError("fabric_archive_integrity_hold")
            c.execute("DELETE FROM technical_fabric_occurrence WHERE project=? AND principal=? AND stream=? AND occurrence_key=?",
                (*args,row[3]))
        return {"schema":SCHEMA,"archived":len(rows),"verified_digest":token,"logical_events_preserved":True,
            "physical_space_reclaimed":False}


def _percentile(values,p):
    return sorted(values)[max(0,math.ceil(len(values)*p)-1)] if values else None


def _window(now):
    # Fixed UTC calendar-day window makes deduplication stable across retries.
    start=now.replace(hour=0,minute=0,second=0,microsecond=0)
    return start.isoformat(timespec="microseconds"),(start+timedelta(hours=ALERT_WINDOW_HOURS)).isoformat(timespec="microseconds")


def _metrics(c,scope,now):
    start,end=_window(now)
    logical=physical=duplicates=useful=0
    fanout={}
    backlog=0
    lag=[]
    lag_total=0
    oldest=None
    held=0
    failures={}
    alerts=[]
    for stream in sorted(scope.streams):
        args=_stream(scope,stream)
        state=_state(c,scope,stream)
        logical_count,transitions=c.execute("""SELECT COUNT(*),COALESCE(SUM(event_type='state_transition'),0)
            FROM technical_fabric_event WHERE project=? AND principal=? AND stream=? AND created_at>=? AND created_at<?""",(*args,start,end)).fetchone()
        logical+=logical_count
        useful+=transitions
        n,d=c.execute("""SELECT COUNT(*),COALESCE(SUM(disposition='duplicate'),0) FROM (
            SELECT disposition FROM technical_fabric_occurrence WHERE project=? AND principal=? AND stream=? AND created_at>=? AND created_at<?
            UNION ALL SELECT disposition FROM technical_fabric_occurrence_archive WHERE project=? AND principal=? AND stream=? AND created_at>=? AND created_at<?)""",
            (*args,start,end,*args,start,end)).fetchone()
        physical+=n
        duplicates+=d
        if logical_count and d/logical_count>=DUPLICATE_THRESHOLD:
            alerts.append((stream,"duplicate_ratio","duplicate-ratio-v1"))
        elif not logical_count and d:
            alerts.append((stream,"duplicate_without_progress","duplicate-ratio-v1"))
        # Count only edges whose parent is in an independently granted stream.
        origin=scope.streams[stream][0]
        parent_count=c.execute("""SELECT COUNT(*) FROM technical_fabric_event WHERE project=? AND principal=? AND stream=?
            AND created_at>=? AND created_at<?""",(*args,start,end)).fetchone()[0]
        children=0
        for row in c.execute("""SELECT child.stream,child.origin,child.permission_digest,COUNT(*) AS n
            FROM technical_fabric_event parent JOIN technical_fabric_event child ON child.parent_id=parent.event_id
            WHERE parent.project=? AND parent.principal=? AND parent.stream=? AND parent.created_at>=? AND parent.created_at<?
            AND child.project=? AND child.principal=? AND child.created_at>=? AND child.created_at<?
            GROUP BY child.stream,child.origin,child.permission_digest""",(*args,start,end,scope.project,scope.principal,start,end)):
            if scope.streams.get(row["stream"])==(row["origin"],row["permission_digest"]):
                children+=row["n"]
        entry=fanout.setdefault(origin,{"parents":0,"children":0})
        entry["parents"]+=parent_count
        entry["children"]+=children
        for row in c.execute("SELECT correlation,epoch FROM technical_fabric_loop WHERE project=? AND principal=? AND stream=? AND held=1",args):
            held+=1
            alerts.append((stream,"loop_held",digest([SIGNATURE,row["correlation"],row["epoch"]])))
        # Lag is per authorized consumer-stream pair; never expose another
        # consumer's identity or timestamps. Pending bounded by publication cap.
        for consumer,streams in scope.consumers.items():
            if stream not in streams:
                continue
            cursor=_checkpoint(c,scope,consumer,stream)
            backlog+=max(0,state["version"]-cursor)
            for row in c.execute("""SELECT created_at FROM technical_fabric_event WHERE project=? AND principal=? AND stream=? AND version>? ORDER BY version""",
                (*args,cursor)):
                age=max(0,(now-datetime.fromisoformat(row[0])).total_seconds())
                lag_total+=1
                oldest=age if oldest is None else max(oldest,age)
                if len(lag)<10000:
                    lag.append(age)
            for row in c.execute("""SELECT state,COUNT(*) FROM technical_fabric_failure WHERE project=? AND principal=? AND stream=? AND consumer=? GROUP BY state""",
                (*args,consumer)):
                label=row[0] if row[0] in ("retryable","open","dead_letter","resolved") else "unknown"
                failures[label]=failures.get(label,0)+row[1]
    for entry in fanout.values():
        entry["ratio"]=entry["children"]/entry["parents"] if entry["parents"] else None
    return {"schema":SCHEMA,"window_start":start,"window_end":end,"logical_events":logical,
        "physical_occurrence_receipts":physical,"duplicate_occurrences":duplicates,"useful_state_transitions":useful,
        "duplicate_per_logical_event":duplicates/logical if logical else None,"duplicate_threshold":DUPLICATE_THRESHOLD,
        "fanout_by_origin":fanout,"authorized_consumer_backlog":backlog,"lag_samples":len(lag),"lag_total":lag_total,"lag_truncated":lag_total>len(lag),
        "lag_p50_seconds":_percentile(lag,.5) if lag_total==len(lag) else None,
        "lag_p95_seconds":_percentile(lag,.95) if lag_total==len(lag) else None,
        "oldest_unresolved_seconds":oldest,"held_loops":held,"failure_states":failures,
        "external_effects_measured":False},alerts


def metrics(store,scope):
    scope.require("view")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        result,alerts=_metrics(c,scope,datetime.now(timezone.utc))
        return {**result,"alert_conditions":len(alerts),"read_only":True}


def record_alerts(store,scope,body):
    scope.require("recover")
    fields(body,{"confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        result,alerts=_metrics(c,scope,datetime.now(timezone.utc))
        created=0
        for stream,kind,signature in alerts:
            aid="alert-"+digest([scope.project,scope.principal,stream,kind,signature,result["window_start"]])
            created+=c.execute("INSERT OR IGNORE INTO technical_fabric_alert VALUES(?,?,?,?,?,?,?,?)",
                (aid,scope.project,scope.principal,stream,kind,signature,result["window_start"],stamp())).rowcount
        return {"schema":SCHEMA,"conditions":len(alerts),"new_alerts":created,"external_delivery":False}


def index_audit(store,scope):
    scope.require("view")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        plans={}
        for name,sql,args in [
            ("event_order","SELECT event_id FROM technical_fabric_event WHERE project=? AND principal=? AND stream=? AND version>? ORDER BY version LIMIT 100",("fixture","fixture","fixture",0)),
            ("occurrence_window","SELECT COUNT(*) FROM technical_fabric_occurrence WHERE project=? AND principal=? AND stream=? AND created_at>=?",("fixture","fixture","fixture","2000")),
            ("parent_lookup","SELECT COUNT(*) FROM technical_fabric_event WHERE parent_id=?",("fixture",))]:
            plans[name]=[r[3] for r in c.execute("EXPLAIN QUERY PLAN "+sql,args)]
        return {"schema":SCHEMA,"plans":plans,"read_only":True,"measured_latency":False}


def audit(store,scope):
    # Both views use fixed categorical labels; no individual payloads or IDs.
    return {"schema":SCHEMA,"census":census(store,scope),"window_metrics":metrics(store,scope),
        "snapshot_atomic":False,"read_only":True}
