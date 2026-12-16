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
    "held":set(),"exhausted":{"held"},"delivered":set(),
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
    conn.execute("""CREATE TRIGGER IF NOT EXISTS ingest_delivery_state_update
        BEFORE UPDATE OF state,receipt_id ON ingest_delivery_operation
        WHEN (NEW.state<>OLD.state AND NOT (
             (OLD.state='in_flight' AND NEW.state IN ('retry_wait','uncertain','held','exhausted','delivered'))
             OR (OLD.state='retry_wait' AND NEW.state IN ('in_flight','held'))
             OR (OLD.state='uncertain' AND NEW.state IN ('retry_wait','delivered'))
             OR (OLD.state='exhausted' AND NEW.state='held')))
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
        CREATE TABLE IF NOT EXISTS ingest_handoff_receipt_evidence(
            operation_key TEXT PRIMARY KEY, destination_key TEXT NOT NULL,
            receipt_id TEXT NOT NULL, payload_sha256 TEXT NOT NULL,
            envelope_sha256 TEXT NOT NULL, receipt_schema TEXT NOT NULL,
            authenticity TEXT NOT NULL, accepted_at TEXT NOT NULL,
            UNIQUE(destination_key,receipt_id)
        );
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
