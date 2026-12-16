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
from services.identity.msc_identity_enrollment import opaque, fields, digest, stamp

SCHEMA="MSC-FABRIC-EVENT-1.0"
SIGNATURE="technical-state-v1"
ORIGINS={"ingest","memory","learning","orchestration","maintenance"}
TYPES={"state_transition","observation","retry","health"}
STATES={"pending","running","completed","held","failed","retired"}
ACTIONS={"append","consume","view"}
MAX_CHAIN=64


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
        {"parent_id","state","schema_version"})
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
        old=c.execute("""SELECT request_digest,receipt_json FROM technical_fabric_occurrence
            WHERE project=? AND principal=? AND stream=? AND occurrence_key=?""",(*args,occurrence)).fetchone()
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
            else:
                disposition="appended"
                version=current["version"]+1
                effective=state if typ=="state_transition" else current["state"]
                effective_signature=signature if typ=="state_transition" else current["signature"]
                c.execute("""INSERT INTO technical_fabric_stream VALUES(?,?,?,?,?,?,?,?)
                    ON CONFLICT(project,principal,stream) DO UPDATE SET version=excluded.version,
                    state=excluded.state,signature=excluded.signature""",
                    (*args,permission,origin,version,effective,effective_signature))
                c.execute("INSERT INTO technical_fabric_event VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (eid,*args,permission,SCHEMA,typ,origin,operation,correlation,parent,version,fingerprint,state,signature,now))
                c.execute("INSERT INTO technical_fabric_outbox VALUES(?,?)",(eid,now))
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
    fields(body,{"consumer","stream","event_id","confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    consumer,stream=body["consumer"],body["stream"]
    args=_consumer(scope,consumer,stream)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        _state(c,scope,stream)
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
        if event["version"]!=cursor+1:
            return {"schema":SCHEMA,"state":"held","reason":"missing_predecessor" if event["version"]>cursor+1 else "stale_event",
                "checkpoint":cursor,"external_effect":False}
        if not c.execute("SELECT 1 FROM technical_fabric_outbox WHERE event_id=?",(event["event_id"],)).fetchone():
            raise ValueError("fabric_outbox_missing")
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
            for r in c.execute("""SELECT disposition,count(*) AS n FROM technical_fabric_occurrence
                WHERE project=? AND principal=? AND stream=? GROUP BY disposition""",args):
                label=r["disposition"] if r["disposition"] in ("appended","duplicate","noop","telemetry") else "unknown"
                dispositions[label]=dispositions.get(label,0)+r["n"]
                physical+=r["n"]
        return {"schema":SCHEMA,"logical_events":logical,"physical_occurrence_receipts":physical,
            "event_types":types,"origins":origins,"dispositions":dispositions,
            "legacy_event_count":None,"read_only":True,"scope":"current_stream_grants"}
