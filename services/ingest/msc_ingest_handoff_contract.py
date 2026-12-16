"""Fail-closed handoff identity and owner capability contract."""
import json
import hashlib
import hmac
import os
from datetime import datetime, timezone
from urllib.parse import urlsplit

SCHEMA="MSC-INGEST-HANDOFF-CONTRACT-1.0"
RECEIPT_SCHEMA="MSC-INGEST-DELIVERY-RECEIPT-1.0"
STATES=frozenset({"in_flight","retry_wait","uncertain","held","exhausted","delivered"})
EDGES={
    "in_flight":{"retry_wait","uncertain","held","exhausted","delivered"},
    "retry_wait":{"in_flight","held"},
    "uncertain":{"retry_wait","delivered"},
    "held":{"retry_wait"},"exhausted":{"held"},"delivered":set(), # held -> retry only credential gate
}


def install_intent_outbox(conn):
    """Approval and durable handoff intent share the decision transaction."""
    conn.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS ingest_handoff_intent(
            decision_id TEXT PRIMARY KEY, artifact_id TEXT NOT NULL,
            job_id TEXT NOT NULL, state TEXT NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL, next_check_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_handoff_intent_job ON ingest_handoff_intent(job_id,state,next_check_at,decision_id);
        CREATE TRIGGER IF NOT EXISTS ingest_handoff_intent_decision
        AFTER INSERT ON artifact_decisions
        BEGIN
            UPDATE ingest_handoff_intent SET state='superseded',updated_at=NEW.created_at
              WHERE artifact_id=NEW.artifact_id AND state='pending' AND decision_id<>NEW.decision_id;
            INSERT INTO ingest_handoff_intent(decision_id,artifact_id,job_id,state,created_at,updated_at,next_check_at)
              SELECT NEW.decision_id,NEW.artifact_id,NEW.job_id,'pending',NEW.created_at,NEW.created_at,NEW.created_at
              WHERE NEW.action='APPROVE';
        END;
        COMMIT;
    """)


def install_state_guard(conn):
    # Existing historical rows remain unchanged; new transitions fail closed.
    conn.execute("""CREATE TRIGGER IF NOT EXISTS ingest_delivery_state_insert
        BEFORE INSERT ON ingest_delivery_operation
        WHEN NEW.state NOT IN ('in_flight','retry_wait','uncertain','held','exhausted','delivered')
        OR (NEW.state='delivered' AND COALESCE(NEW.receipt_id,'')='')
        BEGIN SELECT RAISE(ABORT,'invalid_delivery_state'); END""")
    # Replace the prior trigger definition without rewriting any persisted row.
    conn.execute("DROP TRIGGER IF EXISTS ingest_delivery_state_update")
    conn.execute("""CREATE TRIGGER IF NOT EXISTS ingest_delivery_state_update
        BEFORE UPDATE OF state,receipt_id ON ingest_delivery_operation
        WHEN (NEW.state<>OLD.state AND NOT (
             (OLD.state='in_flight' AND NEW.state IN ('retry_wait','uncertain','held','exhausted','delivered'))
             OR (OLD.state='retry_wait' AND NEW.state IN ('in_flight','held'))
             OR (OLD.state='uncertain' AND NEW.state IN ('retry_wait','delivered'))
             OR (OLD.state='exhausted' AND NEW.state='held')
             OR (OLD.state='held' AND OLD.reason_code IN ('unauthorized','destination_contract_unsupported')
                 AND NEW.state='retry_wait' AND NEW.reason_code='credential_reverified')))
             OR (NEW.state='delivered' AND COALESCE(NEW.receipt_id,'')='')
             OR (OLD.state='delivered' AND COALESCE(NEW.receipt_id,'')<>COALESCE(OLD.receipt_id,''))
        BEGIN SELECT RAISE(ABORT,'invalid_delivery_transition'); END""")


def identity(payload,payload_hash):
    promotion=payload["promotion"]
    return {"idempotency_key":payload["idempotency_key"],"payload_sha256":payload_hash,
            "adapter_id":payload["adapter_id"],"job_id":promotion["job_id"],
            "artifact_id":promotion["artifact_id"],"decision_id":promotion["approval"]["decision_id"],
            "content_sha256":payload["content"]["sha256"]}


def validate_receipt(result,expected):
    if not isinstance(result,dict) or result.get("ok") is not True:
        raise ValueError("receipt_contract_missing")
    if result.get("schema")!=RECEIPT_SCHEMA:
        raise ValueError("legacy_or_unsupported_receipt_schema")
    if any(result.get(k)!=v for k,v in expected.items()):
        raise ValueError("receipt_identity_mismatch")
    if result.get("authoritative_write_performed") is not False or result.get("mode")!="HANDOFF_ONLY":
        raise ValueError("receipt_scope_conflict")
    receipt=result.get("receipt_id")
    if not isinstance(receipt,str) or not 1<=len(receipt)<=256:
        raise ValueError("receipt_identity_missing")
    return receipt


def configured_contract(adapter_id,endpoint):
    """Server-owned explicit config, never supplied by artifact or request."""
    try:
        config=json.loads(os.getenv("MSC_INGEST_HANDOFF_CONTRACTS","{}"))
        item=config.get(adapter_id) if isinstance(config,dict) else None
        if not isinstance(item,dict) or item.get("endpoint")!=endpoint:
            raise ValueError("destination_contract_not_configured")
        capability=item.get("capability_url")
        if not isinstance(capability,str):
            raise ValueError("destination_contract_not_configured")
        base,probe=urlsplit(endpoint),urlsplit(capability)
        if (base.scheme,base.hostname,base.port)!=(probe.scheme,probe.hostname,probe.port) or probe.query or probe.fragment or probe.username or probe.password:
            raise ValueError("capability_origin_mismatch")
        token_env=item.get("token_env")
        if not isinstance(token_env,str) or not token_env.startswith("MSC_INGEST_DESTINATION_TOKEN_"):
            raise ValueError("destination_auth_not_configured")
        token=os.getenv(token_env,"")
        if len(token)<32 or len(token)>4096 or any(ord(ch)<33 or ord(ch)>126 for ch in token):
            raise ValueError("destination_auth_not_configured")
        if base.scheme!="https" and item.get("allow_internal_http") is not True:
            raise ValueError("destination_transport_not_authorized")
        if base.scheme!="https" or item.get("require_receipt_signature") is True:
            key_env=item.get("receipt_key_env")
            if not isinstance(key_env,str) or not key_env.startswith("MSC_INGEST_RECEIPT_KEY_") or len(os.getenv(key_env,""))<32:
                raise ValueError("receipt_signature_key_not_configured")
        return capability,{"Authorization":"Bearer "+token}
    except (TypeError,KeyError,json.JSONDecodeError) as exc:
        raise ValueError("destination_contract_invalid") from exc


def validate_capability(result,adapter_id):
    if (not isinstance(result,dict) or result.get("schema")!=SCHEMA
            or result.get("adapter_id")!=adapter_id or result.get("authenticated") is not True
            or result.get("mode")!="HANDOFF_ONLY"
            or result.get("receipt_schema")!=RECEIPT_SCHEMA
            or result.get("atomic_idempotency") is not True
            or result.get("authoritative_write_permitted") is not False):
        raise ValueError("destination_capability_unsupported")


def census(conn,job_id,*,as_of=None):
    ts=as_of or datetime.now(timezone.utc)
    groups=[]
    for state,dest,count,attempts,first in conn.execute("""SELECT o.state,o.destination_key,COUNT(*),SUM(o.attempts),
        MIN((SELECT MIN(e.created_at) FROM ingest_delivery_operation_event e WHERE e.operation_key=o.operation_key))
        FROM ingest_delivery_operation o JOIN artifacts a ON a.id=o.artifact_id WHERE a.job_id=?
        GROUP BY o.state,o.destination_key ORDER BY o.state,o.destination_key""",(job_id,)):
        age=None
        if first and state!="delivered":
            try:
                start=datetime.fromisoformat(first)
                if start.tzinfo and start<=ts:
                    age=int((ts-start).total_seconds())
            except (ValueError,TypeError):
                pass
        groups.append({"state":state if state in STATES else "legacy_unknown","destination_key":dest,
                       "operations":count,"attempts":attempts,"oldest_unresolved_age_seconds":age})
    legacy=conn.execute("""SELECT COUNT(*) FROM delivery_attempts d WHERE d.job_id=?
        AND NOT EXISTS(SELECT 1 FROM ingest_delivery_operation o WHERE o.artifact_id=d.artifact_id AND o.decision_id=d.decision_id)""",(job_id,)).fetchone()[0]
    intents=[]
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ingest_handoff_intent'").fetchone():
        intents=[{"state":state,"count":count} for state,count in conn.execute(
            "SELECT state,COUNT(*) FROM ingest_handoff_intent WHERE job_id=? GROUP BY state ORDER BY state",(job_id,))]
    return {"schema":"MSC-INGEST-HANDOFF-CENSUS-1.0","as_of":ts.isoformat(),"intent_counts":intents,
            "groups":groups,"operations":sum(x["operations"] for x in groups),
            "stopped_operations":sum(x["operations"] for x in groups if x["state"] in {"held","uncertain","exhausted"}),
            "legacy_attempt_rows_without_operation":legacy,"age_basis":"first recorded operation event; legacy age unknown"}


def canonical_digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def receipt_authenticity(result,adapter_id,endpoint):
    """HTTPS verification by stdlib; internal HTTP requires signed evidence."""
    config=json.loads(os.getenv("MSC_INGEST_HANDOFF_CONTRACTS","{}"))
    item=config.get(adapter_id,{})
    required=urlsplit(endpoint).scheme!="https" or item.get("require_receipt_signature") is True
    if not required:
        return "verified_https_transport"
    env=item.get("receipt_key_env")
    if not isinstance(env,str) or not env.startswith("MSC_INGEST_RECEIPT_KEY_"):
        raise ValueError("receipt_signature_key_not_configured")
    secret=os.getenv(env,"")
    signature=result.get("receipt_signature") if isinstance(result,dict) else None
    if len(secret)<32 or not isinstance(signature,str) or len(signature)!=64:
        raise ValueError("receipt_signature_missing")
    expected=hmac.new(secret.encode(),json.dumps({k:v for k,v in result.items() if k!="receipt_signature"},
        sort_keys=True,separators=(",",":"),allow_nan=False).encode(),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature,expected):
        raise ValueError("receipt_signature_invalid")
    return "verified_hmac_sha256"


def install_receipt_evidence(conn):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS ingest_handoff_cancel(
            decision_id TEXT PRIMARY KEY, artifact_id TEXT NOT NULL, job_id TEXT NOT NULL,
            outcome TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ingest_handoff_owner_request(
            job_id TEXT NOT NULL, request_key TEXT NOT NULL, fingerprint TEXT NOT NULL,
            receipt_json TEXT NOT NULL, PRIMARY KEY(job_id,request_key)
        );
        CREATE TABLE IF NOT EXISTS ingest_handoff_receipt_evidence(
            operation_key TEXT PRIMARY KEY, destination_key TEXT NOT NULL,
            receipt_id TEXT NOT NULL, payload_sha256 TEXT NOT NULL,
            envelope_sha256 TEXT NOT NULL, receipt_schema TEXT NOT NULL,
            authenticity TEXT NOT NULL, accepted_at TEXT NOT NULL,
            UNIQUE(destination_key,receipt_id)
        );
        CREATE TRIGGER IF NOT EXISTS ingest_handoff_delivered_requires_evidence
        BEFORE UPDATE OF state ON ingest_delivery_operation
        WHEN NEW.state='delivered' AND OLD.state<>'delivered' AND NOT EXISTS (
            SELECT 1 FROM ingest_handoff_receipt_evidence e WHERE e.operation_key=NEW.operation_key
            AND e.receipt_id=NEW.receipt_id AND e.payload_sha256=NEW.payload_sha256
            AND e.envelope_sha256=NEW.envelope_sha256 AND e.destination_key=NEW.destination_key)
        BEGIN SELECT RAISE(ABORT,'accepted_receipt_evidence_required'); END;
        CREATE TRIGGER IF NOT EXISTS ingest_handoff_delivered_insert_requires_evidence
        BEFORE INSERT ON ingest_delivery_operation
        WHEN NEW.state='delivered' AND NOT EXISTS (
            SELECT 1 FROM ingest_handoff_receipt_evidence e WHERE e.operation_key=NEW.operation_key
            AND e.receipt_id=NEW.receipt_id AND e.payload_sha256=NEW.payload_sha256
            AND e.envelope_sha256=NEW.envelope_sha256 AND e.destination_key=NEW.destination_key)
        BEGIN SELECT RAISE(ABORT,'accepted_receipt_evidence_required'); END;
        CREATE TABLE IF NOT EXISTS ingest_handoff_receipt_diagnostic(
            seq INTEGER PRIMARY KEY AUTOINCREMENT, operation_digest TEXT NOT NULL,
            receipt_digest TEXT NOT NULL, reason_code TEXT NOT NULL, observed_at TEXT NOT NULL,
            UNIQUE(operation_digest,receipt_digest,reason_code)
        );
    """)


def record_diagnostic(conn,key,result,code,stamp):
    # No unsolicited payload, identity or secret stored.
    conn.execute("""INSERT OR IGNORE INTO ingest_handoff_receipt_diagnostic
        (operation_digest,receipt_digest,reason_code,observed_at) VALUES(?,?,?,?)""",
        (canonical_digest(str(key)),canonical_digest(result),code,stamp))


def accept_evidence(conn,key,receipt,authenticity,stamp):
    row=conn.execute("SELECT * FROM ingest_delivery_operation WHERE operation_key=?",(key,)).fetchone()
    if not row:
        raise ValueError("unknown_receipt_correlation")
    if receipt.get("payload_sha256")!=row["payload_sha256"] or receipt.get("idempotency_key")!=key or receipt.get("schema")!=RECEIPT_SCHEMA:
        raise ValueError("receipt_identity_mismatch")
    if authenticity not in {"verified_https_transport","verified_hmac_sha256"}:
        raise ValueError("receipt_authenticity_unverified")
    prior=conn.execute("SELECT * FROM ingest_handoff_receipt_evidence WHERE operation_key=?",(key,)).fetchone()
    if prior:
        if prior["receipt_id"]!=receipt["receipt_id"] or prior["payload_sha256"]!=row["payload_sha256"]:
            raise ValueError("receipt_conflict")
        return False
    if conn.execute("SELECT 1 FROM ingest_handoff_receipt_evidence WHERE destination_key=? AND receipt_id=?",
                    (row["destination_key"],receipt["receipt_id"])).fetchone():
        raise ValueError("receipt_correlation_conflict")
    conn.execute("INSERT INTO ingest_handoff_receipt_evidence VALUES(?,?,?,?,?,?,?,?)",
        (key,row["destination_key"],receipt["receipt_id"],row["payload_sha256"],row["envelope_sha256"],RECEIPT_SCHEMA,authenticity,stamp))
    return True


def cancellation_exists(conn,decision_id):
    exists=conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ingest_handoff_cancel'").fetchone()
    return bool(exists and conn.execute("SELECT 1 FROM ingest_handoff_cancel WHERE decision_id=?",(decision_id,)).fetchone())


def owner_request(conn,job_id,key,body):
    import re
    if not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}",key):
        raise ValueError("invalid_operation_key")
    fp=canonical_digest(body)
    row=conn.execute("SELECT fingerprint,receipt_json FROM ingest_handoff_owner_request WHERE job_id=? AND request_key=?",(job_id,key)).fetchone()
    if row:
        if row[0]!=fp:
            raise ValueError("operation_key_conflict")
        return fp,{**json.loads(row[1]),"idempotent_replay":True}
    return fp,None


def save_request(conn,job_id,key,fp,result):
    conn.execute("INSERT INTO ingest_handoff_owner_request VALUES(?,?,?,?)",(job_id,key,fp,json.dumps(result,sort_keys=True)))
    return result


def cancel_handoff(conn,job_id,artifact_id,decision_id,revision,key,stamp):
    fp,prior=owner_request(conn,job_id,key,["cancel",artifact_id,decision_id,revision])
    if prior:
        return prior
    row=conn.execute("""SELECT a.status,COALESCE(r.revision,0),d.decision_id
        FROM artifacts a LEFT JOIN ingest_review_revision r ON r.artifact_id=a.id
        JOIN artifact_decisions d ON d.seq=(SELECT MAX(seq) FROM artifact_decisions WHERE artifact_id=a.id)
        WHERE a.id=? AND a.job_id=?""",(artifact_id,job_id)).fetchone()
    if not row:
        raise KeyError("artifact_not_found")
    if type(revision) is not int or row[1]!=revision or row[2]!=decision_id or row[0]!="APPROVED":
        raise ValueError("approval_or_revision_changed")
    if cancellation_exists(conn,decision_id):
        raise ValueError("already_cancelled")
    op=conn.execute("SELECT * FROM ingest_delivery_operation WHERE artifact_id=? AND decision_id=?",(artifact_id,decision_id)).fetchone()
    if op and op["state"]=="delivered":
        raise ValueError("already_delivered")
    outcome="cancelled_before_send"
    if op:
        if conn.execute("SELECT 1 FROM ingest_delivery_operation_event WHERE operation_key=? AND reason_code='dispatched'",(op["operation_key"],)).fetchone():
            outcome="cancelled_future_sends_prior_attempts"
        phase=conn.execute("SELECT phase FROM ingest_delivery_lease_phase WHERE operation_key=?",(op["operation_key"],)).fetchone()
        if op["state"]=="uncertain" or (op["state"]=="in_flight" and (not phase or phase[0]!="reserved")):
            outcome="cancelled_future_sends_outcome_uncertain"
            if op["state"]=="in_flight":
                conn.execute("UPDATE ingest_delivery_operation SET state='uncertain',token=NULL,expires_at=NULL,reason_code='unknown_delivery_outcome' WHERE operation_key=?",(op["operation_key"],))
        elif op["state"] in {"in_flight","retry_wait","exhausted"}:
            conn.execute("UPDATE ingest_delivery_operation SET state='held',token=NULL,expires_at=NULL,reason_code='owner_cancelled' WHERE operation_key=?",(op["operation_key"],))
        conn.execute("DELETE FROM ingest_delivery_lease_phase WHERE operation_key=?",(op["operation_key"],))
    conn.execute("INSERT INTO ingest_handoff_cancel VALUES(?,?,?,?,?)",(decision_id,artifact_id,job_id,outcome,stamp))
    conn.execute("UPDATE ingest_handoff_intent SET state='cancelled',updated_at=? WHERE decision_id=? AND state<>'delivered'",(stamp,decision_id))
    conn.execute("UPDATE artifacts SET updated_at=? WHERE id=?",(stamp,artifact_id))
    return save_request(conn,job_id,key,fp,{"schema":SCHEMA,"job_id":job_id,"artifact_id":artifact_id,"decision_id":decision_id,
        "outcome":outcome,"future_sends_blocked":True,"remote_reversal_claimed":False,"idempotent_replay":False})


def replay_snapshot(conn,job_id,artifact_id):
    row=conn.execute("""SELECT o.operation_key,o.decision_id,o.envelope_sha256,o.payload_sha256,o.destination_key,
         o.state,o.reason_code,o.attempts,o.due_at,a.status,a.disposition,COALESCE(r.revision,0) AS review_revision,
         j.status AS job_status,w.work_state
        FROM ingest_delivery_operation o JOIN artifacts a ON a.id=o.artifact_id JOIN jobs j ON j.id=a.job_id
        LEFT JOIN ingest_review_revision r ON r.artifact_id=a.id LEFT JOIN artifact_workflow w ON w.artifact_id=a.id
        WHERE a.id=? AND a.job_id=? AND o.decision_id=(SELECT decision_id FROM artifact_decisions WHERE artifact_id=a.id ORDER BY seq DESC LIMIT 1)""",
        (artifact_id,job_id)).fetchone()
    if not row:
        raise KeyError("operation_not_found")
    out=dict(row)
    if (out["state"]!="retry_wait" or out["attempts"]>=5 or out["status"]!="APPROVED"
        or out["disposition"]!="APPROVED_FOR_DOWNSTREAM_IMPORT" or out["work_state"]!="active"
        or out["job_status"] in {"FAILED","PROCESSING","REJECTED","SUPERSEDED"} or cancellation_exists(conn,out["decision_id"])):
        raise ValueError("operation_not_replayable")
    if conn.execute("SELECT 1 FROM ingest_delivery_operation WHERE artifact_id=? AND state IN ('delivered','uncertain','in_flight')",(artifact_id,)).fetchone():
        raise ValueError("prior_delivery_requires_reconciliation")
    if conn.execute("SELECT 1 FROM ingest_source_integrity_hold WHERE artifact_id=? UNION ALL SELECT 1 FROM ingest_operator_hold WHERE artifact_id=?",(artifact_id,artifact_id)).fetchone():
        raise ValueError("recovery_hold")
    return out


def authorize_replay(conn,job_id,artifact_id,key,preview_token):
    fp,prior=owner_request(conn,job_id,key,["replay",artifact_id,preview_token])
    if prior:
        return prior
    snapshot=replay_snapshot(conn,job_id,artifact_id)
    if canonical_digest(snapshot)!=preview_token:
        raise ValueError("stale_replay_preview")
    return save_request(conn,job_id,key,fp,{"schema":SCHEMA,"job_id":job_id,"artifact_id":artifact_id,
        "operation_key":snapshot["operation_key"],"state":"retry_wait","due_at":snapshot["due_at"],
        "attempts":snapshot["attempts"],"budget_reset":False,"direct_dispatch_performed":False,"idempotent_replay":False})


def stopped_page(conn,job_id,*,state=None,reason=None,limit=50,after="",eligibility=None):
    import re
    if type(limit) is not int or not 1<=limit<=100 or not isinstance(after,str) or len(after)>512:
        raise ValueError("invalid_page")
    if state is not None and state not in {"held","uncertain","exhausted","retry_wait","in_flight","delivered"}:
        raise ValueError("invalid_state")
    if reason is not None and (not isinstance(reason,str) or not re.fullmatch(r"[a-z0-9_]{1,80}",reason)):
        raise ValueError("invalid_reason")
    if eligibility not in {None,"retry","reconcile","held"}:
        raise ValueError("invalid_eligibility")
    expr="""CASE WHEN o.state='uncertain' THEN 'reconcile'
        WHEN x.decision_id IS NOT NULL THEN 'held'
        WHEN o.state='retry_wait' AND o.attempts<5 AND a.status='APPROVED'
          AND a.disposition='APPROVED_FOR_DOWNSTREAM_IMPORT' AND j.status NOT IN ('FAILED','PROCESSING','REJECTED','SUPERSEDED')
          AND w.work_state='active' AND h.artifact_id IS NULL AND i.artifact_id IS NULL
          AND o.decision_id=(SELECT decision_id FROM artifact_decisions WHERE artifact_id=a.id ORDER BY seq DESC LIMIT 1)
        THEN 'retry' ELSE 'held' END"""
    query="""SELECT o.operation_key,o.artifact_id,o.decision_id,o.destination_key,o.state,o.reason_code,o.attempts,o.due_at,
        """+expr+""" AS eligibility FROM ingest_delivery_operation o JOIN artifacts a ON a.id=o.artifact_id
        JOIN jobs j ON j.id=a.job_id LEFT JOIN artifact_workflow w ON w.artifact_id=a.id
        LEFT JOIN ingest_handoff_cancel x ON x.decision_id=o.decision_id
        LEFT JOIN ingest_operator_hold h ON h.artifact_id=a.id
        LEFT JOIN ingest_source_integrity_hold i ON i.artifact_id=a.id
        WHERE a.job_id=? AND o.operation_key>?"""
    args=[job_id,after]
    if state:
        query+=" AND o.state=?";args.append(state)
    else:
        query+=" AND o.state IN ('held','uncertain','exhausted','retry_wait')"
    if reason:
        query+=" AND o.reason_code=?";args.append(reason)
    if eligibility:
        query="SELECT * FROM ("+query+") WHERE eligibility=?";args.append(eligibility)
    rows=[dict(x) for x in conn.execute(query+" ORDER BY operation_key LIMIT ?",(*args,limit+1))]
    return {"schema":"MSC-INGEST-HANDOFF-QUEUE-1.0","items":rows[:limit],
            "next_after":rows[limit-1]["operation_key"] if len(rows)>limit else None,
            "eligibility_is_preview_not_authority":True}


def table_exists(conn,name):
    return bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone())


def receipt_scan(conn,*,job_id=None,after="",limit=100):
    """Read-only diagnostic scan; no automatic attachment or legacy replay."""
    if type(limit) is not int or not 1<=limit<=500 or not isinstance(after,str) or len(after)>512:
        raise ValueError("invalid_receipt_scan_page")
    if not table_exists(conn,"ingest_delivery_operation"):
        return {"available":False,"items":[],"next_after":None}
    evidence=table_exists(conn,"ingest_handoff_receipt_evidence")
    fields=("e.receipt_id AS accepted_receipt_id,e.payload_sha256 AS accepted_payload,"
            "e.envelope_sha256 AS accepted_envelope,e.destination_key AS accepted_destination") if evidence else (
            "NULL AS accepted_receipt_id,NULL AS accepted_payload,NULL AS accepted_envelope,NULL AS accepted_destination")
    join=" LEFT JOIN ingest_handoff_receipt_evidence e ON e.operation_key=o.operation_key " if evidence else ""
    sql="""SELECT o.*,a.job_id,"""+fields+""" FROM ingest_delivery_operation o
        LEFT JOIN artifacts a ON a.id=o.artifact_id """+join+" WHERE o.operation_key>?"
    args=[after]
    if job_id is not None:
        sql+=" AND a.job_id=?"
        args.append(job_id)
    rows=conn.execute(sql+" ORDER BY o.operation_key LIMIT ?",(*args,limit+1)).fetchall()
    result=[]
    for row in rows[:limit]:
        r=dict(row)
        matched=(r["accepted_receipt_id"] is not None and r["receipt_id"]==r["accepted_receipt_id"]
                 and r["payload_sha256"]==r["accepted_payload"] and r["envelope_sha256"]==r["accepted_envelope"]
                 and r["destination_key"]==r["accepted_destination"])
        if not r["job_id"]:
            finding="orphan_operation"
        elif r["state"]=="delivered":
            finding="accepted_receipt_match" if matched else "delivered_without_matching_accepted_evidence"
        elif r["accepted_receipt_id"] is not None:
            finding="receipt_on_non_delivered_operation"
        else:
            finding="unresolved_or_non_delivered"
        result.append({"operation_digest":canonical_digest(r["operation_key"]),
            "destination_digest":canonical_digest(r["destination_key"]),"state":r["state"] if r["state"] in STATES else "legacy_unknown",
            "finding":finding,"attempts":r["attempts"]})
    return {"available":True,"items":result,"next_after":rows[limit-1]["operation_key"] if len(rows)>limit else None,
            "writes_performed":False}


def invariant_audit(conn,job_id=None):
    from collections import Counter
    counts=Counter()
    after=""
    while True:
        page=receipt_scan(conn,job_id=job_id,after=after,limit=500)
        if not page["available"]:
            return {"available":False,"reason":"operation_ledger_unavailable"}
        counts.update(item["finding"] for item in page["items"])
        after=page["next_after"]
        if after is None:
            break
    anomalies=sum(counts[k] for k in ("orphan_operation","delivered_without_matching_accepted_evidence","receipt_on_non_delivered_operation"))
    return {"available":True,"schema":"MSC-INGEST-HANDOFF-INVARIANTS-1.0",
            "operations":sum(counts.values()),"findings":dict(sorted(counts.items())),
            "anomalies":anomalies,"passed":anomalies==0,"legacy_history_certified":False,
            "writes_performed":False}


def credential_snapshot(conn,job_id,artifact_id):
    row=conn.execute("""SELECT o.operation_key,o.decision_id,o.destination_key,o.state,o.reason_code,o.attempts,
        o.envelope_sha256,o.payload_sha256,COALESCE(r.revision,0) AS revision
        FROM ingest_delivery_operation o JOIN artifacts a ON a.id=o.artifact_id JOIN jobs j ON j.id=a.job_id
        JOIN artifact_workflow w ON w.artifact_id=a.id LEFT JOIN ingest_review_revision r ON r.artifact_id=a.id
        WHERE a.id=? AND a.job_id=? AND a.status='APPROVED' AND a.disposition='APPROVED_FOR_DOWNSTREAM_IMPORT'
          AND j.status NOT IN ('FAILED','PROCESSING','REJECTED','SUPERSEDED') AND w.work_state='active'
          AND o.decision_id=(SELECT decision_id FROM artifact_decisions WHERE artifact_id=a.id ORDER BY seq DESC LIMIT 1)
          AND NOT EXISTS(SELECT 1 FROM ingest_operator_hold h WHERE h.artifact_id=a.id)
          AND NOT EXISTS(SELECT 1 FROM ingest_source_integrity_hold h WHERE h.artifact_id=a.id)""",(artifact_id,job_id)).fetchone()
    if not row or row["state"]!="held" or row["reason_code"] not in {"unauthorized","destination_contract_unsupported"} or row["attempts"]>=5 or cancellation_exists(conn,row["decision_id"]):
        raise ValueError("credential_recovery_not_eligible")
    if conn.execute("""SELECT 1 FROM ingest_delivery_operation_event WHERE operation_key=? AND reason_code='dispatched'""",(row["operation_key"],)).fetchone():
        raise ValueError("prior_send_requires_reconciliation")
    if conn.execute("""SELECT 1 FROM ingest_delivery_operation WHERE artifact_id=? AND state IN ('delivered','uncertain','in_flight')""",(artifact_id,)).fetchone():
        raise ValueError("prior_delivery_requires_reconciliation")
    # Require explicit reservation evidence for every counted attempt, not just
    # absence of a dispatch event in an unknown legacy history.
    n=conn.execute("SELECT COUNT(DISTINCT attempt_no) FROM ingest_delivery_operation_event WHERE operation_key=? AND reason_code='reserved'",(row["operation_key"],)).fetchone()[0]
    if n!=row["attempts"]:
        raise ValueError("legacy_attempt_history_unknown")
    return dict(row)


def credential_rearm(conn,job_id,artifact_id,snapshot,key,stamp):
    fp,prior=owner_request(conn,job_id,key,["credential_retry",artifact_id,snapshot["revision"]])
    if prior:
        return prior
    live=credential_snapshot(conn,job_id,artifact_id)
    if live!=snapshot:
        raise ValueError("credential_recovery_state_changed")
    conn.execute("""UPDATE ingest_delivery_operation SET state='retry_wait',reason_code='credential_reverified',due_at=?
        WHERE operation_key=? AND state='held'""",(stamp,live["operation_key"]))
    conn.execute("""INSERT INTO ingest_delivery_operation_event(operation_key,attempt_no,state,reason_code,created_at)
        VALUES(?,?,'retry_wait','credential_reverified',?)""",(live["operation_key"],live["attempts"],stamp))
    return save_request(conn,job_id,key,fp,{"schema":SCHEMA,"state":"retry_wait",
        "operation_key":live["operation_key"],"attempts":live["attempts"],"budget_reset":False,
        "direct_dispatch_performed":False,"idempotent_replay":False})
