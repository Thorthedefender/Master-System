"""Destination-local circuit and exact-operation recovery ledger."""
import hashlib
import http.client
import json
import socket
import ssl
import uuid
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
if __package__:
    from .msc_ingest_handoff_contract import install_state_guard, cancellation_exists
else:
    from msc_ingest_handoff_contract import install_state_guard, cancellation_exists

SCHEMA="MSC-INGEST-DELIVERY-RECOVERY-1.0"
MAX_ATTEMPTS=5
MAX_DESTINATION_IN_FLIGHT=4
MAX_LEASE_SECONDS=180
MAX_RESPONSE=1048576
CIRCUIT_THRESHOLD=3
COOLDOWN=60
SAFE_RETRY={"connect_timeout","connect_refused","dns_unavailable","http_429","destination_health_unavailable","reservation_expired_unsent"}
AMBIGUOUS={"upload_timeout","receipt_timeout","upload_failed","receipt_failed","invalid_receipt","unknown_delivery_outcome",
           "http_500","http_502","http_503","http_504","legacy_or_unsupported_receipt_schema",
           "receipt_identity_mismatch","receipt_signature_invalid","receipt_signature_missing","receipt_scope_conflict"}


def stamp(now=None):
    return (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")


def sha(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def destination_key(adapter_id,endpoint):
    return sha([adapter_id,endpoint])


def retry_after(value,now=None):
    """Bound server-specified delay to one hour; invalid headers use local backoff."""
    if not isinstance(value,str) or len(value)>128:
        return None
    value=value.strip()
    try:
        if value.isascii() and value.isdigit():
            seconds=int(value)
        else:
            date=parsedate_to_datetime(value)
            if date.tzinfo is None:
                return None
            seconds=int((date-(now or datetime.now(timezone.utc))).total_seconds())
        return max(0,min(3600,seconds))
    except (TypeError,ValueError,OverflowError):
        return None


def http_failure(status,header=None):
    if status in (401,403):
        return "unauthorized",None
    if status==429:
        return "http_429",retry_after(header)
    if status in (500,502,503,504):
        return "http_"+str(status),retry_after(header)
    if 400<=status<500:
        return "invalid_request",None
    return "unknown_delivery_outcome",None


class DeliveryFailure(Exception):
    def __init__(self,code,delay=None):
        self.code,self.delay=code,delay
        super().__init__(code)


def request_json(url,payload,timeout,*,method="POST",headers=None):
    """Separate connect, body write and receipt read. Never follow redirects."""
    parts=urlsplit(url)
    if parts.scheme not in {"http","https"} or not parts.hostname or parts.username or parts.password or parts.fragment:
        raise DeliveryFailure("invalid_request")
    cls=http.client.HTTPSConnection if parts.scheme=="https" else http.client.HTTPConnection
    connection=cls(parts.hostname,parts.port,timeout=timeout)
    target=(parts.path or "/")+("?" + parts.query if parts.query else "")
    raw=json.dumps(payload,sort_keys=True,separators=(",",":")).encode() if payload is not None else None
    phase="connect"
    try:
        connection.connect()
        phase="upload"
        connection.request(method,target,body=raw,headers={"Content-Type":"application/json","Accept":"application/json",**(headers or {})})
        phase="receipt"
        response=connection.getresponse()
        if not 200<=response.status<300:
            code,delay=http_failure(response.status,response.getheader("Retry-After"))
            raise DeliveryFailure(code,delay)
        body=response.read(MAX_RESPONSE+1)
        if len(body)>MAX_RESPONSE:
            raise DeliveryFailure("invalid_receipt")
        result=json.loads(body.decode("utf-8"))
        if not isinstance(result,dict):
            raise DeliveryFailure("invalid_receipt")
        return result
    except DeliveryFailure:
        raise
    except socket.gaierror as exc:
        raise DeliveryFailure("dns_unavailable" if phase=="connect" else "unknown_delivery_outcome") from exc
    except ConnectionRefusedError as exc:
        raise DeliveryFailure("connect_refused" if phase=="connect" else "upload_failed") from exc
    except (TimeoutError,socket.timeout) as exc:
        raise DeliveryFailure(phase+"_timeout") from exc
    except (ValueError,UnicodeError) as exc:
        raise DeliveryFailure("invalid_receipt" if phase=="receipt" else "invalid_request") from exc
    except (OSError,http.client.HTTPException) as exc:
        raise DeliveryFailure("unknown_delivery_outcome" if phase=="connect" else phase+"_failed") from exc
    finally:
        connection.close()


def install(conn):
    conn.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS ingest_delivery_circuit(
            destination_key TEXT PRIMARY KEY, failures INTEGER NOT NULL,
            state TEXT NOT NULL, open_until TEXT NOT NULL,
            probe_token TEXT, probe_until TEXT
        );
        CREATE TABLE IF NOT EXISTS ingest_delivery_operation(
            operation_key TEXT PRIMARY KEY, artifact_id TEXT NOT NULL,
            decision_id TEXT NOT NULL, envelope_sha256 TEXT NOT NULL,
            payload_sha256 TEXT NOT NULL, destination_key TEXT NOT NULL,
            state TEXT NOT NULL, attempts INTEGER NOT NULL,
            due_at TEXT NOT NULL, token TEXT, expires_at TEXT,
            reason_code TEXT NOT NULL, receipt_id TEXT,
            UNIQUE(artifact_id,decision_id)
        );
        CREATE TABLE IF NOT EXISTS ingest_delivery_operation_event(
            seq INTEGER PRIMARY KEY AUTOINCREMENT, operation_key TEXT NOT NULL,
            attempt_no INTEGER NOT NULL, state TEXT NOT NULL,
            reason_code TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ingest_delivery_lease_phase(
            operation_key TEXT PRIMARY KEY, token TEXT NOT NULL,
            phase TEXT NOT NULL CHECK(phase IN ('reserved','dispatched')),
            hard_deadline TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_delivery_destination_capacity ON ingest_delivery_operation(destination_key,state,expires_at);
        CREATE INDEX IF NOT EXISTS idx_delivery_expiry ON ingest_delivery_operation(state,expires_at,operation_key);
        CREATE INDEX IF NOT EXISTS idx_delivery_operation_artifact ON ingest_delivery_operation(artifact_id,state);
        CREATE INDEX IF NOT EXISTS idx_delivery_operation_event_key ON ingest_delivery_operation_event(operation_key,created_at);
        COMMIT;
    """)
    install_state_guard(conn)
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ingest_handoff_intent'").fetchone():
        for event_name in ("INSERT","UPDATE OF state"):
            name="insert" if event_name=="INSERT" else "update"
            conn.execute(f"""CREATE TRIGGER IF NOT EXISTS ingest_handoff_intent_operation_{name}
                AFTER {event_name} ON ingest_delivery_operation
                BEGIN UPDATE ingest_handoff_intent SET state=NEW.state,updated_at=CURRENT_TIMESTAMP
                WHERE decision_id=NEW.decision_id AND artifact_id=NEW.artifact_id; END""")


def event(conn,key,attempt,state,code,now):
    conn.execute("INSERT INTO ingest_delivery_operation_event(operation_key,attempt_no,state,reason_code,created_at) VALUES(?,?,?,?,?)",
                 (key,attempt,state,code,now))


def reserve(conn,*,key,artifact_id,decision_id,envelope_hash,payload_hash,dest,now=None,lease_seconds=120):
    now_dt=now or datetime.now(timezone.utc)
    ts=stamp(now_dt)
    if cancellation_exists(conn,decision_id):
        return {"state":"held","reason":"owner_cancelled"}
    row=conn.execute("SELECT * FROM ingest_delivery_operation WHERE artifact_id=? AND decision_id=?",(artifact_id,decision_id)).fetchone()
    if row:
        if row["operation_key"]!=key or row["envelope_sha256"]!=envelope_hash or row["payload_sha256"]!=payload_hash or row["destination_key"]!=dest:
            return {"state":"held","reason":"operation_checksum_conflict"}
        if row["state"]=="delivered":
            return {"state":"delivered","receipt_id":row["receipt_id"]}
        if row["state"]=="in_flight":
            if row["expires_at"] and row["expires_at"]>ts:
                return {"state":"deferred","reason":"operation_in_flight"}
            phase=conn.execute("SELECT phase FROM ingest_delivery_lease_phase WHERE operation_key=? AND token=?",(key,row["token"])).fetchone()
            if not phase or phase[0]!="reserved":
                conn.execute("UPDATE ingest_delivery_operation SET state='uncertain',reason_code='unknown_delivery_outcome',token=NULL WHERE operation_key=?",(key,))
                conn.execute("DELETE FROM ingest_delivery_lease_phase WHERE operation_key=?",(key,))
                event(conn,key,row["attempts"],"uncertain","unknown_delivery_outcome",ts)
                return {"state":"held","reason":"receipt_reconciliation_required"}
            state="exhausted" if row["attempts"]>=MAX_ATTEMPTS else "retry_wait"
            conn.execute("UPDATE ingest_delivery_operation SET state=?,reason_code='reservation_expired_unsent',token=NULL,expires_at=NULL,due_at=? WHERE operation_key=?",(state,ts,key))
            conn.execute("DELETE FROM ingest_delivery_lease_phase WHERE operation_key=?",(key,))
            event(conn,key,row["attempts"],state,"reservation_expired_unsent",ts)
            row=conn.execute("SELECT * FROM ingest_delivery_operation WHERE operation_key=?",(key,)).fetchone()
        if row["state"] in {"held","uncertain","exhausted"}:
            return {"state":"held","reason":row["reason_code"]}
        if row["due_at"]>ts:
            return {"state":"deferred","reason":"retry_not_due","due_at":row["due_at"]}
        if row["attempts"]>=MAX_ATTEMPTS:
            return {"state":"held","reason":"retry_budget_exhausted"}
    circuit=conn.execute("SELECT * FROM ingest_delivery_circuit WHERE destination_key=?",(dest,)).fetchone()
    if circuit and circuit["state"] in {"open","half_open"}:
        if circuit["open_until"]>ts or (circuit["probe_token"] and circuit["probe_until"]>ts):
            return {"state":"deferred","reason":"destination_circuit_open","due_at":circuit["open_until"]}
    count=conn.execute("""SELECT COUNT(*) FROM ingest_delivery_operation
        WHERE destination_key=? AND state='in_flight' AND expires_at>?""",(dest,ts)).fetchone()[0]
    if count>=MAX_DESTINATION_IN_FLIGHT:
        return {"state":"deferred","reason":"destination_capacity_reached"}
    token="send_"+uuid.uuid4().hex
    expires=stamp(now_dt+timedelta(seconds=max(30,min(90,int(lease_seconds)))))
    hard=stamp(now_dt+timedelta(seconds=MAX_LEASE_SECONDS))
    attempts=(row["attempts"] if row else 0)+1
    if circuit and circuit["state"] in {"open","half_open"}:
        conn.execute("UPDATE ingest_delivery_circuit SET state='half_open',probe_token=?,probe_until=? WHERE destination_key=?",(token,expires,dest))
    conn.execute("""INSERT INTO ingest_delivery_operation VALUES(?,?,?,?,?,?,'in_flight',?,?,?,?,'',NULL)
        ON CONFLICT(operation_key) DO UPDATE SET state='in_flight',attempts=excluded.attempts,
          token=excluded.token,expires_at=excluded.expires_at,reason_code=''""",
        (key,artifact_id,decision_id,envelope_hash,payload_hash,dest,attempts,ts,token,expires))
    conn.execute("""INSERT INTO ingest_delivery_lease_phase VALUES(?,?,'reserved',?)
        ON CONFLICT(operation_key) DO UPDATE SET token=excluded.token,phase='reserved',hard_deadline=excluded.hard_deadline""",(key,token,hard))
    event(conn,key,attempts,"in_flight","reserved",ts)
    return {"state":"claimed","token":token,"attempts":attempts,"half_open":bool(circuit and circuit["state"] in {"open","half_open"})}


def expire_operations(conn,*,limit=100,now=None):
    ts=stamp(now)
    rows=conn.execute("""SELECT o.operation_key,o.token,o.attempts,p.phase
        FROM ingest_delivery_operation o LEFT JOIN ingest_delivery_lease_phase p
          ON p.operation_key=o.operation_key AND p.token=o.token
        WHERE o.state='in_flight' AND (o.expires_at IS NULL OR o.expires_at<=?)
        ORDER BY o.expires_at,o.operation_key LIMIT ?""",(ts,max(1,min(100,int(limit))))).fetchall()
    for key,token,attempts,phase in rows:
        code="reservation_expired_unsent" if phase=="reserved" else "unknown_delivery_outcome"
        state=("exhausted" if attempts>=MAX_ATTEMPTS else "retry_wait") if phase=="reserved" else "uncertain"
        conn.execute("""UPDATE ingest_delivery_operation SET state=?,reason_code=?,token=NULL,expires_at=NULL,due_at=?
            WHERE operation_key=? AND state='in_flight'""",(state,code,ts,key))
        conn.execute("DELETE FROM ingest_delivery_lease_phase WHERE operation_key=?",(key,))
        event(conn,key,attempts,state,code,ts)
    return len(rows)


def heartbeat(conn,key,token,*,now=None):
    """Only reserved work can renew; never past the original hard deadline."""
    now_dt=now or datetime.now(timezone.utc)
    ts=stamp(now_dt)
    lease=conn.execute("""SELECT p.hard_deadline,o.expires_at,o.destination_key FROM ingest_delivery_lease_phase p
        JOIN ingest_delivery_operation o ON o.operation_key=p.operation_key
        WHERE p.operation_key=? AND p.token=? AND p.phase='reserved'
          AND o.token=? AND o.state='in_flight' AND o.expires_at>? AND p.hard_deadline>?""",(key,token,token,ts,ts)).fetchone()
    if not lease:
        return False
    expires=min(lease[0],max(lease[1],stamp(now_dt+timedelta(seconds=60))))
    conn.execute("UPDATE ingest_delivery_operation SET expires_at=? WHERE operation_key=? AND token=?",(expires,key,token))
    conn.execute("UPDATE ingest_delivery_circuit SET probe_until=? WHERE destination_key=? AND probe_token=?",(expires,lease[2],token))
    return True


def begin_send(conn,key,token,*,now=None):
    now_dt=now or datetime.now(timezone.utc)
    ts=stamp(now_dt)
    row=conn.execute("""SELECT o.artifact_id,o.attempts,p.hard_deadline,o.destination_key
        FROM ingest_delivery_operation o JOIN ingest_delivery_lease_phase p ON p.operation_key=o.operation_key
        WHERE o.operation_key=? AND o.token=? AND p.token=? AND p.phase='reserved'
          AND o.state='in_flight' AND o.expires_at>? AND p.hard_deadline>?""",(key,token,token,ts,ts)).fetchone()
    if not row:
        return False
    decision=conn.execute("SELECT decision_id FROM ingest_delivery_operation WHERE operation_key=?",(key,)).fetchone()
    if cancellation_exists(conn,decision[0]):
        return False
    # Require an unexpired lease for the full bounded send window. No heartbeat
    # is permitted after dispatch; expired sends require remote reconciliation.
    expires=min(row[2],stamp(now_dt+timedelta(seconds=90)))
    conn.execute("UPDATE ingest_delivery_lease_phase SET phase='dispatched' WHERE operation_key=? AND token=?",(key,token))
    conn.execute("UPDATE ingest_delivery_operation SET expires_at=? WHERE operation_key=? AND token=?",(expires,key,token))
    conn.execute("UPDATE ingest_delivery_circuit SET probe_until=? WHERE destination_key=? AND probe_token=?",(expires,row[3],token))
    event(conn,key,row[1],"in_flight","dispatched",ts)
    return True


def finish(conn,key,token,*,code,receipt_id=None,delay=None,now=None):
    now_dt=now or datetime.now(timezone.utc)
    ts=stamp(now_dt)
    row=conn.execute("SELECT * FROM ingest_delivery_operation WHERE operation_key=?",(key,)).fetchone()
    phase=conn.execute("SELECT phase FROM ingest_delivery_lease_phase WHERE operation_key=? AND token=?",(key,token)).fetchone()
    if not row or row["state"]!="in_flight" or row["token"]!=token or row["expires_at"]<=ts or not phase:
        return {"state":"ignored"}
    if receipt_id and phase[0]!="dispatched":
        return {"state":"ignored"}
    attempts=row["attempts"]
    if receipt_id:
        state,code="delivered","delivered"
    elif code in SAFE_RETRY and attempts<MAX_ATTEMPTS:
        state="retry_wait"
    elif code in AMBIGUOUS:
        state="uncertain"
    elif code in SAFE_RETRY:
        state="exhausted"
    else:
        state="held"
    wait=min(300,2**attempts)
    if delay is not None:
        wait=max(wait,min(3600,max(0,int(delay))))
    due=stamp(now_dt+timedelta(seconds=wait))
    conn.execute("""UPDATE ingest_delivery_operation SET state=?,reason_code=?,due_at=?,token=NULL,expires_at=NULL,receipt_id=?
        WHERE operation_key=? AND token=?""",(state,code,due,receipt_id,key,token))
    conn.execute("DELETE FROM ingest_delivery_lease_phase WHERE operation_key=? AND token=?",(key,token))
    dest=row["destination_key"]
    circuit=conn.execute("SELECT * FROM ingest_delivery_circuit WHERE destination_key=?",(dest,)).fetchone()
    if receipt_id:
        # A concurrent success must not close a newer open circuit or probe.
        if not circuit or circuit["state"]=="closed" or circuit["probe_token"]==token:
            conn.execute("""INSERT INTO ingest_delivery_circuit VALUES(?,0,'closed',?,NULL,NULL)
                ON CONFLICT(destination_key) DO UPDATE SET failures=0,state='closed',open_until=excluded.open_until,probe_token=NULL,probe_until=NULL""",(dest,ts))
    elif circuit and circuit["state"]=="half_open" and circuit["probe_token"]!=token:
        # A stale completion cannot steal the half-open lease.
        pass
    elif code in SAFE_RETRY or code in AMBIGUOUS or code=="unauthorized":
        failures=(circuit["failures"] if circuit else 0)+1
        opened=failures>=CIRCUIT_THRESHOLD or code in {"unauthorized","http_429"} or bool(circuit and circuit["state"]=="half_open")
        until=stamp(now_dt+timedelta(seconds=max(COOLDOWN,wait))) if opened else ts
        conn.execute("""INSERT INTO ingest_delivery_circuit VALUES(?,?,?,?,NULL,NULL)
            ON CONFLICT(destination_key) DO UPDATE SET failures=excluded.failures,state=excluded.state,
                open_until=excluded.open_until,probe_token=NULL,probe_until=NULL""",(dest,failures,"open" if opened else "closed",until))
    elif circuit and circuit["probe_token"]==token:
        conn.execute("UPDATE ingest_delivery_circuit SET state='open',open_until=?,probe_token=NULL,probe_until=NULL WHERE destination_key=?",
                     (stamp(now_dt+timedelta(seconds=COOLDOWN)),dest))
    event(conn,key,attempts,state,code,ts)
    return {"state":state,"reason":code,"due_at":due}


def reconcile_receipt(conn,key,payload_hash,result,*,now=None):
    """Remote positive receipt or explicit atomic same-key retry contract only."""
    row=conn.execute("SELECT * FROM ingest_delivery_operation WHERE operation_key=?",(key,)).fetchone()
    if not row or row["state"]!="uncertain" or row["payload_sha256"]!=payload_hash:
        raise ValueError("operation_state_changed")
    if not isinstance(result,dict) or result.get("idempotency_key")!=key or result.get("payload_sha256")!=payload_hash:
        raise ValueError("receipt_identity_mismatch")
    ts=stamp(now)
    if result.get("status")=="delivered" and isinstance(result.get("receipt_id"),str) and 1<=len(result["receipt_id"])<=256:
        state,code,receipt="delivered","reconciled_receipt",result["receipt_id"]
    elif result.get("status")=="absent" and result.get("atomic_same_key_retry_safe") is True and row["attempts"]<MAX_ATTEMPTS and not cancellation_exists(conn,row["decision_id"]):
        state,code,receipt="retry_wait","remote_same_key_retry_safe",None
    else:
        raise ValueError("remote_outcome_unresolved")
    conn.execute("UPDATE ingest_delivery_operation SET state=?,reason_code=?,receipt_id=?,token=NULL,expires_at=NULL WHERE operation_key=?",
                 (state,code,receipt,key))
    event(conn,key,row["attempts"],state,code,ts)
    return {"state":state,"receipt_id":receipt,"reason":code}
