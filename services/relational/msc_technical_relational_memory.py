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
    ONTOLOGY, RULES, day, _authorized_row, _graph_snapshot, _visible_rows, assertion_digest,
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
        CREATE TABLE IF NOT EXISTS technical_memory_hold(
            hold_id TEXT PRIMARY KEY, project TEXT NOT NULL, principal TEXT NOT NULL,
            destination TEXT NOT NULL, source_id TEXT NOT NULL, occurrence_id TEXT NOT NULL,
            source_revision TEXT NOT NULL, assertion_digest TEXT NOT NULL,
            destination_permission_digest TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS technical_memory_decision_receipt(
            candidate_id TEXT NOT NULL, operation_key TEXT NOT NULL, request_digest TEXT NOT NULL,
            receipt_json TEXT NOT NULL, PRIMARY KEY(candidate_id,operation_key),
            FOREIGN KEY(candidate_id) REFERENCES technical_memory_source(candidate_id)
        );
        CREATE TABLE IF NOT EXISTS technical_memory_outbox(
            event_id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL, revision INTEGER NOT NULL,
            created_at TEXT NOT NULL, acknowledged_at TEXT,
            UNIQUE(candidate_id,revision),
            FOREIGN KEY(candidate_id,revision) REFERENCES technical_memory_event(candidate_id,revision)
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
    if row["memory_id"]!=mid:
        raise PermissionError("memory_item_identity_changed")
    if (row["assertion_id"]!=source["assertion_id"] or row["source_revision"]!=key[2]
            or row["assertion_digest"]!=source["assertion_digest"] or row["destination_permission_digest"]!=grant[1]
            or any(row[k]!=source[k] for k in ("valid_from","valid_to","retain_until"))):
        raise PermissionError("memory_provenance_changed")
    event=c.execute("SELECT status,reason,recorded_at FROM technical_memory_event WHERE candidate_id=? AND revision=?",
        (cid,row["revision"])).fetchone()
    if event is None or (event["status"],event["reason"],event["recorded_at"])!=(row["status"],row["reason"],row["changed_at"]):
        raise PermissionError("memory_event_integrity_hold")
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
        supplied=(opaque(body["predicate"]),opaque(body["from_id"]),opaque(body["to_id"]))
        if len(pair)==6 and pair[0]=="unclassified":
            if digest(supplied[0])!=pair[5] or supplied[1:]!=(pair[1],pair[3]):
                raise PermissionError("memory_declared_endpoints_mismatch")
        elif len(pair)!=5 or supplied!=(pair[0],pair[1],pair[3]):
            raise PermissionError("memory_declared_endpoints_mismatch")
        now=stamp()
        eligible,reason=_eligible(c,scope,source,now[:10])
        if not eligible:
            # No positive edge is required for an authorized unsupported predicate
            # to receive a durable, separately indexed review hold.
            if len(pair)==6 and pair[0]=="unclassified":
                return _hold(c,scope,key,destination,source,grant,"unsupported_predicate",now)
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


def _preview_token(scope,source,row,destination,action):
    return digest([SCHEMA,scope.project,scope.principal,destination,action,
        source["assertion_digest"],source["status"],source["changed_at"],row["candidate_id"],
        row["destination_permission_digest"],row["revision"],row["status"],row["changed_at"]])


def preview(store,scope,body):
    fields(body,KEY_FIELDS|{"action"})
    action=body["action"]
    if action not in ("accept","decline","retire","minimize"):
        raise ValueError("invalid_memory_decision")
    scope.require("memory_review" if action in ("accept","decline") else "memory_remove")
    key=_key(body)
    destination=body["destination"]
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        source,row=_candidate(c,scope,key,destination)
        eligible,reason=_eligible(c,scope,source,stamp()[:10])
        pair=json.loads(source["pair_json"])
        return {**_receipt(row),"destination":destination,"source_id":key[0],"occurrence_id":key[1],
            "predicate":pair[0],"from_id":pair[1],"to_id":pair[3],
            "eligible_now":eligible,"eligibility_reason":reason,"action":action,
            "preview_token":_preview_token(scope,source,row,destination,action)}


def decide(store,scope,body):
    fields(body,KEY_FIELDS|{"action","revision","confirm","preview_token","operation_key"})
    action=body["action"]
    if action not in ("accept","decline","retire","minimize") or body["confirm"] is not True:
        raise ValueError("invalid_memory_decision")
    if type(body["revision"]) is not int or body["revision"]<1:
        raise ValueError("invalid_memory_revision")
    scope.require("memory_review" if action in ("accept","decline") else "memory_remove")
    key=_key(body)
    destination=body["destination"]
    operation=opaque(body["operation_key"])
    token=opaque(body["preview_token"])
    fingerprint=digest([SCHEMA,scope.project,scope.principal,key,destination,action,body["revision"],token])
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        source,row=_candidate(c,scope,key,destination)
        prior=c.execute("""SELECT request_digest,receipt_json FROM technical_memory_decision_receipt
            WHERE candidate_id=? AND operation_key=?""",(row["candidate_id"],operation)).fetchone()
        if prior:
            if prior["request_digest"]!=fingerprint:
                raise ValueError("memory_operation_key_conflict")
            return {**json.loads(prior["receipt_json"]),"idempotent_replay":True}
        if token!=_preview_token(scope,source,row,destination,action):
            raise ValueError("memory_preview_changed")
        if row["revision"]!=body["revision"]:
            raise ValueError("stale_memory_revision")
        if action in ("accept","decline") and row["status"]!="pending":
            raise ValueError("memory_candidate_not_pending")
        if action in ("retire","minimize") and row["status"]=="retired":
            raise ValueError("memory_already_retired")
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
        if state=="accepted":
            event_id="evt-"+digest([SCHEMA,row["candidate_id"],rev])
            c.execute("INSERT INTO technical_memory_outbox VALUES(?,?,?,?,NULL)",
                (event_id,row["candidate_id"],rev,now))
        _,updated=_candidate(c,scope,key,destination)
        # No copied endpoint labels, text or auxiliary search index exists to purge.
        result=_receipt(updated)
        if action in ("retire","minimize"):
            result["active_membership_removed"]=updated["status"]=="retired"
            result["physical_erasure"]=False
        c.execute("INSERT INTO technical_memory_decision_receipt VALUES(?,?,?,?)",
            (row["candidate_id"],operation,fingerprint,json.dumps(result,separators=(",",":"),sort_keys=True)))
        return {**result,"idempotent_replay":False}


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


def lookup(store,scope,destination,*,effective_on=None,known_at=None,after="",limit=100):
    """Conservative historical view: current access and retirement always win.

    Does not reconstruct historical grants or disclose withdrawn evidence.
    Current source graph is revalidated on every query; future-learned rows
    never appear in a historical knowledge snapshot.
    """
    scope.require("memory_view")
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid_memory_page_limit")
    if after:
        opaque(after)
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
            latest=c.execute("SELECT status,reason,recorded_at FROM technical_memory_event WHERE candidate_id=? AND revision=?",
                (row["candidate_id"],row["revision"])).fetchone()
            if latest is None or (latest["status"],latest["reason"],latest["recorded_at"])!=(row["status"],row["reason"],row["changed_at"]):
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
            item["provenance"].append({"assertion_id":source["assertion_id"],"candidate_id":row["candidate_id"],
                "memory_revision":row["revision"],"source_id":key[0],
                "occurrence_id":key[1],"source_revision":key[2],"accepted_at":event["recorded_at"],
                "valid_from":row["valid_from"],"valid_to":row["valid_to"],"retain_until":row["retain_until"]})
        ids=[k for k in sorted(results) if k>after]
        return {"schema":SCHEMA,"items":[results[k] for k in ids[:limit]],
            "next":ids[limit-1] if len(ids)>limit else None,"known_at":known,
            "effective_on":effective,"current_access_enforced":True,"historical_grants_reconstructed":False,
            "cache_used":False}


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


def _hold(c,scope,key,destination,source,grant,reason,now):
    hid="hold-"+digest([SCHEMA,scope.project,scope.principal,destination,key,source["assertion_digest"],grant[1]])
    created=c.execute("INSERT OR IGNORE INTO technical_memory_hold VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (hid,scope.project,scope.principal,destination,*key,source["assertion_digest"],grant[1],reason,now)).rowcount==1
    return {"schema":SCHEMA,"hold_id":hid,"status":"held","reason":reason,"created":created}


def _require_destination(scope,destination,action):
    scope.require(action)
    destination=opaque(destination)
    if not any(g[0]==destination for g in scope.memory_grants.values()):
        raise PermissionError("memory_destination_not_authorized")
    return destination


def _keys(scope,destination):
    return sorted(k for k,g in scope.memory_grants.items() if g[0]==destination)


def _authorized_candidates(c,scope,destination):
    for key in _keys(scope,destination):
        try:
            source,row=_candidate(c,scope,key,destination)
        except (PermissionError,KeyError):
            continue
        yield key,source,row


def history(store,scope,body):
    scope.require("memory_view")
    fields(body,KEY_FIELDS)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        source,row=_candidate(c,scope,_key(body),body["destination"])
        events=[dict(e) for e in c.execute("""SELECT revision,status,reason,recorded_at FROM technical_memory_event
            WHERE candidate_id=? ORDER BY revision""",(row["candidate_id"],))]
        eligible,reason=_eligible(c,scope,source,stamp()[:10])
        return {**_receipt(row),"events":events,"active_now":eligible and row["status"]=="accepted",
            "eligibility_reason":reason,"destination":body["destination"]}


def candidates(store,scope,destination,after="",limit=50):
    destination=_require_destination(scope,destination,"memory_view")
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid_memory_page_limit")
    if after:
        opaque(after)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        today=stamp()[:10]
        graph=_graph_snapshot(c,scope,_visible_rows(c,scope),today)
        items=[]
        for key,source,row in _authorized_candidates(c,scope,destination):
            eligible,reason=_eligible(c,scope,source,today,graph)
            items.append({**_receipt(row),"cursor":row["candidate_id"],"source_id":key[0],
                "occurrence_id":key[1],"eligible_now":eligible,"eligibility_reason":reason,
                "active_now":eligible and row["status"]=="accepted"})
        for key in _keys(scope,destination):
            source=_authorized_row(c,scope,key)
            if source is None:
                continue
            grant=scope.memory_grants[key]
            hid="hold-"+digest([SCHEMA,scope.project,scope.principal,destination,key,source["assertion_digest"],grant[1]])
            h=c.execute("""SELECT hold_id,reason,created_at FROM technical_memory_hold
                WHERE hold_id=? AND project=? AND principal=? AND destination=?""",
                (hid,scope.project,scope.principal,destination)).fetchone()
            if h:
                items.append({"cursor":hid,"hold_id":hid,"status":"held","reason":h["reason"],
                    "created_at":h["created_at"],"source_id":key[0],"occurrence_id":key[1],
                    "source_revision":key[2],"active_now":False,"eligible_now":False})
        items=sorted((r for r in items if r["cursor"]>after),key=lambda r:r["cursor"])
        return {"schema":SCHEMA,"items":items[:limit],"next":items[limit-1]["cursor"] if len(items)>limit else None}


def notifications(store,scope,destination,limit=50):
    destination=_require_destination(scope,destination,"memory_dispatch")
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid_notification_limit")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        today=stamp()[:10]
        graph=_graph_snapshot(c,scope,_visible_rows(c,scope),today)
        items=[]
        for key,source,row in _authorized_candidates(c,scope,destination):
            if row["status"]!="accepted" or not _eligible(c,scope,source,today,graph)[0]:
                continue
            event=c.execute("""SELECT event_id,created_at FROM technical_memory_outbox
                WHERE candidate_id=? AND revision=? AND acknowledged_at IS NULL""",
                (row["candidate_id"],row["revision"])).fetchone()
            if event:
                items.append({**dict(event),"candidate_id":row["candidate_id"],"memory_id":row["memory_id"],
                    "source_id":key[0],"occurrence_id":key[1],"source_revision":key[2],"revision":row["revision"]})
        items.sort(key=lambda x:(x["created_at"],x["event_id"]))
        return {"schema":SCHEMA,"items":items[:limit],"more":len(items)>limit,
            "delivery":"authorized_pull_at_least_once","external_delivery_performed":False}


def acknowledge(store,scope,body):
    fields(body,KEY_FIELDS|{"event_id","confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    scope.require("memory_dispatch")
    key=_key(body)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        source,row=_candidate(c,scope,key,body["destination"])
        if row["status"]!="accepted" or not _eligible(c,scope,source,stamp()[:10])[0]:
            raise PermissionError("memory_notification_not_current")
        event=c.execute("""SELECT * FROM technical_memory_outbox WHERE event_id=? AND candidate_id=? AND revision=?""",
            (opaque(body["event_id"]),row["candidate_id"],row["revision"])).fetchone()
        if event is None:
            raise KeyError("memory_notification_not_found")
        now=event["acknowledged_at"] or stamp()
        if event["acknowledged_at"] is None:
            c.execute("UPDATE technical_memory_outbox SET acknowledged_at=? WHERE event_id=?",(now,event["event_id"]))
        return {"schema":SCHEMA,"event_id":event["event_id"],"acknowledged_at":now,
            "idempotent_replay":event["acknowledged_at"] is not None,"external_delivery_verified":False}


def reconciliation(store,scope,destination):
    destination=_require_destination(scope,destination,"memory_view")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        today=stamp()[:10]
        graph=_graph_snapshot(c,scope,_visible_rows(c,scope),today)
        counts={}
        reasons={}
        eligible_ids=set()
        completed_ids=set()
        findings={}
        for key in _keys(scope,destination):
            grant=scope.memory_grants[key]
            source=_authorized_row(c,scope,key)
            # Derive expected IDs only from the exact provisioned grant. A missing
            # source is an aggregate finding, never guessed or exposed as an edge.
            pair,permission,options=scope.declarations[key]
            aid="assert-"+digest([scope.project,scope.principal,*key])
            eid="tech-"+digest([scope.project,scope.principal,ONTOLOGY,*pair]) if len(pair)==5 else None
            mid="mem-"+digest([SCHEMA,scope.project,scope.principal,destination,eid])
            cid="cand-"+digest([mid,aid])
            raw=c.execute("SELECT s.candidate_id FROM technical_memory_source s JOIN technical_memory_item m ON m.memory_id=s.memory_id WHERE s.candidate_id=? AND m.project=? AND m.principal=? AND m.destination=?",
                (cid,scope.project,scope.principal,destination)).fetchone()
            state="held"
            if source is None:
                reason="source_missing_or_unverified"
                if raw:
                    findings["orphan_or_unverified_source"]=findings.get("orphan_or_unverified_source",0)+1
            else:
                eligible,reason=_eligible(c,scope,source,today,graph)
                if eligible:
                    eligible_ids.add(source["assertion_id"])
                try:
                    _,row=_candidate(c,scope,key,destination)
                except KeyError:
                    if raw:
                        state,reason="failed","candidate_index_mismatch"
                    elif eligible:
                        state,reason="eligible","not_submitted"
                except PermissionError as exc:
                    state,reason="failed",("candidate_event_mismatch" if str(exc)=="memory_event_integrity_hold" else "candidate_provenance_mismatch")
                else:
                    last=c.execute("""SELECT status,reason,recorded_at FROM technical_memory_event WHERE candidate_id=? AND revision=?""",
                        (row["candidate_id"],row["revision"])).fetchone()
                    if not last or (last["status"],last["reason"],last["recorded_at"])!=(row["status"],row["reason"],row["changed_at"]):
                        state,reason="failed","candidate_event_mismatch"
                    elif not eligible:
                        state="held"
                    elif row["status"]=="accepted":
                        state,reason="completed","accepted_current"
                        completed_ids.add(source["assertion_id"])
                        if not c.execute("SELECT 1 FROM technical_memory_outbox WHERE candidate_id=? AND revision=?",
                            (row["candidate_id"],row["revision"])).fetchone():
                            findings["missing_acceptance_notification"]=findings.get("missing_acceptance_notification",0)+1
                    else:
                        state,reason=row["status"],row["reason"]
            counts[state]=counts.get(state,0)+1
            reasons[reason]=reasons.get(reason,0)+1
            if state=="failed":
                findings[reason]=findings.get(reason,0)+1
        denominator=len(eligible_ids)
        return {"schema":SCHEMA,"scope":"current_exact_grants","read_only":True,
            "grant_count":len(_keys(scope,destination)),"states":counts,"reasons":reasons,"findings":findings,
            "eligible_unique_assertions":denominator,"accepted_eligible_unique_assertions":len(completed_ids),
            "eligible_conversion_rate":len(completed_ids)/denominator if denominator else None,
            "legacy_or_external_memory_count":None,"cache_used":False}
