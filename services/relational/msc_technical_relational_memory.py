"""Scoped technical relational memory. Source assertions remain authoritative.

Only exact, independently destination-granted technical occurrences are eligible.
No legacy personal memories, inferred attributes, automatic approval or delivery.
Tables share the existing identity database so source checks and writes are atomic.
"""
from contextlib import closing
from datetime import datetime, timezone
import json

from services.identity.msc_identity_enrollment import opaque, fields, digest, stamp
from services.identity.msc_technical_relationships import (
    ONTOLOGY, RULES, day, _authorized_row, _graph_snapshot, _visible_rows,
)

SCHEMA="MSC-TECHNICAL-RELATIONAL-MEMORY-1.0"
# Explicit rather than automatically inheriting future ontology predicates.
ELIGIBILITY={
    "contains":"declared_membership",
    "references":"declared_reference",
    "derived_from":"declared_derivation",
    "depends_on":"declared_dependency",
    "attached_to":"declared_attachment",
    "equivalent_version":"declared_equivalence",
}
KEY_FIELDS={"source_id","occurrence_id","source_revision","destination"}


def install(conn):
    conn.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS technical_memory_item(
            memory_id TEXT PRIMARY KEY, project TEXT NOT NULL, principal TEXT NOT NULL,
            destination TEXT NOT NULL, edge_id TEXT NOT NULL, created_at TEXT NOT NULL,
            UNIQUE(project,principal,destination,edge_id),
            FOREIGN KEY(edge_id) REFERENCES technical_relationship_edge(edge_id)
        );
        CREATE TABLE IF NOT EXISTS technical_memory_source(
            candidate_id TEXT PRIMARY KEY, memory_id TEXT NOT NULL,
            assertion_id TEXT NOT NULL, source_revision TEXT NOT NULL,
            assertion_digest TEXT NOT NULL, destination_permission_digest TEXT NOT NULL,
            status TEXT NOT NULL, reason TEXT NOT NULL, revision INTEGER NOT NULL,
            valid_from TEXT, valid_to TEXT, retain_until TEXT,
            created_at TEXT NOT NULL, changed_at TEXT NOT NULL,
            UNIQUE(memory_id,assertion_id),
            FOREIGN KEY(memory_id) REFERENCES technical_memory_item(memory_id),
            FOREIGN KEY(assertion_id) REFERENCES technical_relationship_assertion(assertion_id)
        );
        CREATE INDEX IF NOT EXISTS idx_technical_memory_source_item
            ON technical_memory_source(memory_id,status);
        CREATE TABLE IF NOT EXISTS technical_memory_event(
            candidate_id TEXT NOT NULL, revision INTEGER NOT NULL,
            status TEXT NOT NULL, reason TEXT NOT NULL, recorded_at TEXT NOT NULL,
            PRIMARY KEY(candidate_id,revision),
            FOREIGN KEY(candidate_id) REFERENCES technical_memory_source(candidate_id)
        );
        COMMIT;
    """)


def _key(body):
    return tuple(opaque(body[k]) for k in ("source_id","occurrence_id","source_revision"))


def _grant(scope,key,destination):
    destination=opaque(destination)
    grant=scope.memory_grants.get(key)
    if grant is None or grant[0]!=destination:
        raise PermissionError("memory_destination_not_authorized")
    return grant


def _source(c,scope,key,destination):
    grant=_grant(scope,key,destination)
    source=_authorized_row(c,scope,key)
    if source is None:
        raise PermissionError("memory_source_not_authorized")
    return source,grant


def _eligible(c,scope,source,today,graph=None):
    if source["status"]!="active" or source["polarity"]!="positive":
        return False,"source_"+source["status"]
    pair=json.loads(source["pair_json"])
    if len(pair)!=5 or pair[0] not in ELIGIBILITY or pair[0] not in RULES:
        return False,"unsupported_predicate"
    if source["retain_until"] and today>=source["retain_until"]:
        return False,"source_retention_expired"
    if ((source["valid_from"] and today<source["valid_from"]) or
            (source["valid_to"] and today>=source["valid_to"])):
        return False,"source_outside_validity"
    if graph is None:
        graph=_graph_snapshot(c,scope,_visible_rows(c,scope),today)
    if not any(e["edge_id"]==source["edge_id"] and any(
            p["assertion_id"]==source["assertion_id"] for p in e["provenance"]) for e in graph):
        return False,"source_conflict_or_integrity_hold"
    return True,ELIGIBILITY[pair[0]]


def _ids(scope,destination,source):
    mid="mem-"+digest([SCHEMA,scope.project,scope.principal,destination,source["edge_id"]])
    cid="cand-"+digest([mid,source["assertion_id"]])
    return mid,cid


def _event(c,cid,rev,state,reason,now):
    c.execute("INSERT INTO technical_memory_event VALUES(?,?,?,?,?)",(cid,rev,state,reason,now))


def _candidate(c,scope,key,destination):
    source,grant=_source(c,scope,key,destination)
    mid,cid=_ids(scope,destination,source)
    row=c.execute("""SELECT s.* FROM technical_memory_source s JOIN technical_memory_item m
        ON m.memory_id=s.memory_id WHERE s.candidate_id=? AND m.project=? AND m.principal=?
        AND m.destination=? AND m.edge_id=?""",(cid,scope.project,scope.principal,destination,source["edge_id"])).fetchone()
    if row is None:
        raise KeyError("memory_candidate_not_found")
    row=dict(row)
    if (row["assertion_id"]!=source["assertion_id"] or row["source_revision"]!=key[2]
            or row["assertion_digest"]!=source["assertion_digest"] or row["destination_permission_digest"]!=grant[1]
            or any(row[k]!=source[k] for k in ("valid_from","valid_to","retain_until"))):
        raise PermissionError("memory_provenance_changed")
    return source,row


def _receipt(row):
    return {"schema":SCHEMA,**{k:row[k] for k in
        ("candidate_id","memory_id","assertion_id","source_revision","status","reason","revision",
         "valid_from","valid_to","retain_until","created_at","changed_at")},
        "source_evidence_replaced":False,"delivery_performed":False}


def intake(store,scope,body):
    scope.require("memory_intake")
    fields(body,KEY_FIELDS|{"predicate","from_id","to_id","confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    key=_key(body)
    destination=body["destination"]
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        source,grant=_source(c,scope,key,destination)
        pair=json.loads(source["pair_json"])
        if len(pair)!=5 or (body["predicate"],body["from_id"],body["to_id"])!=(pair[0],pair[1],pair[3]):
            raise PermissionError("memory_declared_endpoints_mismatch")
        now=stamp()
        eligible,reason=_eligible(c,scope,source,now[:10])
        if not eligible:
            return {"schema":SCHEMA,"status":"held","reason":reason,"created":False}
        mid,cid=_ids(scope,destination,source)
        existing=c.execute("SELECT 1 FROM technical_memory_source WHERE candidate_id=?",(cid,)).fetchone()
        if existing:
            _,row=_candidate(c,scope,key,destination)
            return {**_receipt(row),"created":False}
        c.execute("INSERT OR IGNORE INTO technical_memory_item VALUES(?,?,?,?,?,?)",
            (mid,scope.project,scope.principal,destination,source["edge_id"],now))
        c.execute("INSERT INTO technical_memory_source VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (cid,mid,source["assertion_id"],key[2],source["assertion_digest"],grant[1],"pending",
             reason,1,source["valid_from"],source["valid_to"],source["retain_until"],now,now))
        _event(c,cid,1,"pending",reason,now)
        _,row=_candidate(c,scope,key,destination)
        return {**_receipt(row),"created":True}


def decide(store,scope,body):
    fields(body,KEY_FIELDS|{"action","revision","confirm"})
    action=body["action"]
    if action not in ("accept","decline","retire","minimize") or body["confirm"] is not True:
        raise ValueError("invalid_memory_decision")
    if type(body["revision"]) is not int or body["revision"]<1:
        raise ValueError("invalid_memory_revision")
    scope.require("memory_review" if action in ("accept","decline") else "memory_remove")
    key=_key(body)
    destination=body["destination"]
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        source,row=_candidate(c,scope,key,destination)
        if row["revision"]!=body["revision"]:
            raise ValueError("stale_memory_revision")
        if action in ("accept","decline") and row["status"]!="pending":
            raise ValueError("memory_candidate_not_pending")
        if action in ("retire","minimize") and row["status"]=="retired":
            return _receipt(row)
        now=stamp()
        if action=="accept":
            eligible,reason=_eligible(c,scope,source,now[:10])
            if not eligible:
                raise ValueError("memory_source_requires_review")
            # A correction is a new explicit source revision. The old source
            # remains immutable and its derived membership becomes stale.
            state="accepted"
            reason="explicit_acceptance"
        else:
            state="declined" if action=="decline" else "retired"
            reason="explicit_"+action
        rev=row["revision"]+1
        c.execute("""UPDATE technical_memory_source SET status=?,reason=?,revision=?,changed_at=?
            WHERE candidate_id=?""",(state,reason,rev,now,row["candidate_id"]))
        _event(c,row["candidate_id"],rev,state,reason,now)
        _,updated=_candidate(c,scope,key,destination)
        # No copied endpoint labels, text or auxiliary search index exists to purge.
        result=_receipt(updated)
        if action in ("retire","minimize"):
            result["active_membership_removed"]=updated["status"]=="retired"
            result["physical_erasure"]=False
        return result


def _known(value,now):
    if value is None:
        return now
    if not isinstance(value,str) or len(value)>40:
        raise ValueError("invalid_known_at")
    parsed=datetime.fromisoformat(value.replace("Z","+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timezone_required")
    normalized=parsed.astimezone(timezone.utc).isoformat(timespec="microseconds")
    if normalized>now:
        raise ValueError("future_known_at")
    return normalized


def lookup(store,scope,destination,*,effective_on=None,known_at=None):
    """Conservative historical view: current access and retirement always win.

    Does not reconstruct historical grants or disclose withdrawn evidence.
    Current source graph is revalidated on every query; future-learned rows
    never appear in a historical knowledge snapshot.
    """
    scope.require("memory_view")
    destination=opaque(destination)
    if not any(g[0]==destination for g in scope.memory_grants.values()):
        raise PermissionError("memory_destination_not_authorized")
    now=stamp()
    known=_known(known_at,now)
    effective=day(effective_on) if effective_on is not None else now[:10]
    if effective is None:
        raise ValueError("invalid_effective_on")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        current=_graph_snapshot(c,scope,_visible_rows(c,scope),now[:10])
        historical=_graph_snapshot(c,scope,_visible_rows(c,scope),effective)
        results={}
        for key,grant in sorted(scope.memory_grants.items()):
            if grant[0]!=destination:
                continue
            try:
                source,row=_candidate(c,scope,key,destination)
            except (PermissionError,KeyError):
                continue
            if row["status"]!="accepted" or row["created_at"]>known or source["created_at"]>known:
                continue
            # Changed source records are not reconstructed from their latest state.
            if source["changed_at"]>known:
                continue
            event=c.execute("""SELECT status,recorded_at FROM technical_memory_event
                WHERE candidate_id=? AND recorded_at<=? ORDER BY revision DESC LIMIT 1""",
                (row["candidate_id"],known)).fetchone()
            if event is None or event["status"]!="accepted":
                continue
            if not _eligible(c,scope,source,now[:10],current)[0] or not _eligible(c,scope,source,effective,historical)[0]:
                continue
            # Retention is a current policy gate, even for historical queries.
            pair=json.loads(source["pair_json"])
            item=results.setdefault(row["memory_id"],{"memory_id":row["memory_id"],"destination":destination,
                "predicate":pair[0],"from_id":pair[1],"from_kind":pair[2],"to_id":pair[3],"to_kind":pair[4],
                "ontology":ONTOLOGY,"provenance":[]})
            item["provenance"].append({"assertion_id":source["assertion_id"],"source_id":key[0],
                "occurrence_id":key[1],"source_revision":key[2],"accepted_at":event["recorded_at"],
                "valid_from":row["valid_from"],"valid_to":row["valid_to"],"retain_until":row["retain_until"]})
        return {"schema":SCHEMA,"items":[results[k] for k in sorted(results)],"known_at":known,
            "effective_on":effective,"current_access_enforced":True,"historical_grants_reconstructed":False}


def candidate_status(store,scope,body):
    scope.require("memory_view")
    fields(body,KEY_FIELDS)
    key=_key(body)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        source,row=_candidate(c,scope,key,body["destination"])
        eligible,reason=_eligible(c,scope,source,stamp()[:10])
        return {**_receipt(row),"eligible_now":eligible,"eligibility_reason":reason,
            "active_now":eligible and row["status"]=="accepted"}
