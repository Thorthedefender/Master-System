"""Explicit recovery permissions, durable holds and bounded fair recovery scanning."""
import json
import os
from datetime import datetime,timezone,timedelta
if __package__:
    from .msc_ingest_delivery_recovery import expire_operations
else:
    from msc_ingest_delivery_recovery import expire_operations

SCHEMA="MSC-INGEST-RECOVERY-CONTROL-1.0"
ACTIONS=frozenset({"retry","hold","dismiss","release"})
RETRYABLE=frozenset({"connect_timeout","connect_refused","dns_unavailable","http_429",
    "destination_health_unavailable","remote_same_key_retry_safe","reservation_expired_unsent","credential_reverified"})


def authorize_action(authorization,job_id,action,authorize_job):
    authorize_job(authorization,job_id)
    allowed={x.strip() for x in os.getenv("MSC_INGEST_RECOVERY_ACTIONS","").split(",")}
    if action not in ACTIONS or action not in allowed:
        raise PermissionError("recovery_action_not_authorized")


def install(conn):
    conn.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS ingest_operator_hold(
            artifact_id TEXT PRIMARY KEY REFERENCES artifacts(id) ON DELETE CASCADE,
            reason TEXT NOT NULL, entered_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ingest_block_receipt_history(
            seq INTEGER PRIMARY KEY AUTOINCREMENT,artifact_id TEXT NOT NULL,
            code TEXT NOT NULL,category TEXT NOT NULL,stage TEXT NOT NULL,
            entered_at TEXT NOT NULL,recorded_at TEXT NOT NULL
        );
        CREATE TRIGGER IF NOT EXISTS ingest_block_receipt_history_update
        BEFORE UPDATE ON ingest_block_receipt
        WHEN OLD.code<>NEW.code OR OLD.stage<>NEW.stage OR OLD.category<>NEW.category
        BEGIN
            INSERT INTO ingest_block_receipt_history(artifact_id,code,category,stage,entered_at,recorded_at)
            VALUES(OLD.artifact_id,OLD.code,OLD.category,OLD.stage,OLD.entered_at,CURRENT_TIMESTAMP);
        END;
        CREATE TRIGGER IF NOT EXISTS ingest_block_receipt_history_delete
        BEFORE DELETE ON ingest_block_receipt
        BEGIN
            INSERT INTO ingest_block_receipt_history(artifact_id,code,category,stage,entered_at,recorded_at)
            VALUES(OLD.artifact_id,OLD.code,OLD.category,OLD.stage,OLD.entered_at,CURRENT_TIMESTAMP);
        END;
        CREATE TABLE IF NOT EXISTS ingest_recovery_scan_cursor(
            singleton INTEGER PRIMARY KEY CHECK(singleton=1),
            last_job_id TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        COMMIT;
    """)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def table_exists(conn,name):
    return bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone())


def active_gate(conn,artifact_id):
    row=conn.execute("""SELECT a.status,a.disposition,j.status AS parent_status,
        EXISTS(SELECT 1 FROM ingest_source_integrity_hold h WHERE h.artifact_id=a.id) AS integrity_hold,
        EXISTS(SELECT 1 FROM ingest_operator_hold h WHERE h.artifact_id=a.id) AS operator_hold
        FROM artifacts a JOIN jobs j ON j.id=a.job_id WHERE a.id=?""",(artifact_id,)).fetchone()
    return bool(row and row[0]=="APPROVED" and row[1]=="APPROVED_FOR_DOWNSTREAM_IMPORT"
        and row[2] not in {"PROCESSING","FAILED","REJECTED","SUPERSEDED"} and not row[3] and not row[4])


def check_operation_release(conn,artifact_id):
    if not table_exists(conn,"ingest_delivery_operation"):
        raise ValueError("delivery_recovery_unavailable")
    row=conn.execute("""SELECT o.state,o.reason_code FROM ingest_delivery_operation o
        WHERE o.artifact_id=? AND o.decision_id=(SELECT decision_id FROM artifact_decisions
        WHERE artifact_id=? ORDER BY seq DESC LIMIT 1)""",(artifact_id,artifact_id)).fetchone()
    if not row or row[0]!="retry_wait" or row[1] not in RETRYABLE:
        raise ValueError("verified_retry_wait_required")
    if conn.execute("""SELECT 1 FROM ingest_delivery_operation WHERE artifact_id=?
        AND state IN ('in_flight','uncertain','delivered') LIMIT 1""",(artifact_id,)).fetchone():
        raise ValueError("prior_delivery_requires_reconciliation")


def next_recovery_page(conn,*,limit=20,as_of=None):
    """One due operation per job per page; persist job cursor before processing.
    Failed/skipped items remain eligible for a later wrap, not immediate replay.
    """
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid_recovery_page_limit")
    ts=as_of or now()
    if not table_exists(conn,"ingest_delivery_operation"):
        return []
    if table_exists(conn,"ingest_delivery_lease_phase"):
        expire_operations(conn,limit=limit,now=datetime.fromisoformat(ts))
    cursor=conn.execute("SELECT last_job_id FROM ingest_recovery_scan_cursor WHERE singleton=1").fetchone()
    cursor=cursor[0] if cursor else ""
    codes=sorted(RETRYABLE)
    marks=",".join("?" for _ in codes)
    # Select bounded job keys first; per-job lookup emits at most one operation.
    # SQL may inspect more rows inside a large job; benchmark separately.
    eligible=f"""FROM ingest_delivery_operation o JOIN artifacts a ON a.id=o.artifact_id
        JOIN artifact_workflow w ON w.artifact_id=a.id
        LEFT JOIN ingest_delivery_circuit c ON c.destination_key=o.destination_key
        WHERE a.job_id=j.id AND o.state='retry_wait' AND o.due_at<=?
        AND o.attempts<5 AND o.reason_code IN ({marks}) AND a.status='APPROVED'
        AND a.disposition='APPROVED_FOR_DOWNSTREAM_IMPORT' AND w.work_state='active'
        AND o.decision_id=(SELECT decision_id FROM artifact_decisions WHERE artifact_id=a.id ORDER BY seq DESC LIMIT 1)
        AND NOT EXISTS(SELECT 1 FROM ingest_source_integrity_hold h WHERE h.artifact_id=a.id)
        AND NOT EXISTS(SELECT 1 FROM ingest_operator_hold h WHERE h.artifact_id=a.id)
        AND (SELECT COUNT(*) FROM ingest_delivery_operation inflight WHERE inflight.destination_key=o.destination_key
             AND inflight.state='in_flight' AND inflight.expires_at>?)<4
        AND (c.destination_key IS NULL OR c.state='closed' OR
             (c.open_until<=? AND (c.probe_token IS NULL OR c.probe_until<=?)))"""
    args=(ts,*codes,ts,ts,ts)
    # Cursor progresses through jobs even when no work is eligible.
    jobs=conn.execute("""SELECT id FROM jobs WHERE id>? AND status NOT IN
        ('FAILED','PROCESSING','REJECTED','SUPERSEDED') ORDER BY id LIMIT ?""",(cursor,limit)).fetchall()
    if not jobs:
        cursor=""
        jobs=conn.execute("""SELECT id FROM jobs WHERE status NOT IN
            ('FAILED','PROCESSING','REJECTED','SUPERSEDED') ORDER BY id LIMIT ?""",(limit,)).fetchall()
    result=[]
    for job in jobs:
        ident=job[0]
        row=conn.execute(
            "SELECT o.artifact_id,o.operation_key,o.due_at "+eligible.replace("a.job_id=j.id","a.job_id=?")+" ORDER BY o.due_at,o.operation_key LIMIT 1",
            (ident,*args)).fetchone()
        if row:
            result.append({"job_id":ident,"artifact_id":row[0],"operation_key":row[1],"due_at":row[2]})
        elif table_exists(conn,"ingest_handoff_intent"):
            pending=conn.execute("""SELECT i.artifact_id,i.decision_id,i.next_check_at
                FROM ingest_handoff_intent i JOIN artifacts a ON a.id=i.artifact_id
                JOIN artifact_workflow w ON w.artifact_id=a.id
                WHERE i.job_id=? AND i.state='pending' AND i.next_check_at<=? AND a.status='APPROVED'
                AND a.disposition='APPROVED_FOR_DOWNSTREAM_IMPORT' AND w.work_state='active'
                AND i.decision_id=(SELECT decision_id FROM artifact_decisions WHERE artifact_id=a.id ORDER BY seq DESC LIMIT 1)
                AND NOT EXISTS(SELECT 1 FROM ingest_operator_hold h WHERE h.artifact_id=a.id)
                AND NOT EXISTS(SELECT 1 FROM ingest_source_integrity_hold h WHERE h.artifact_id=a.id)
                AND NOT EXISTS(SELECT 1 FROM ingest_delivery_operation o WHERE o.artifact_id=a.id AND o.decision_id=i.decision_id)
                ORDER BY i.next_check_at,i.decision_id LIMIT 1""",(ident,ts)).fetchone()
            if pending:
                # A crash after selection delays, but does not lose, pending work.
                due=(datetime.fromisoformat(ts)+timedelta(seconds=60)).isoformat(timespec="seconds")
                conn.execute("UPDATE ingest_handoff_intent SET next_check_at=? WHERE decision_id=? AND state='pending'",(due,pending[1]))
                result.append({"job_id":ident,"artifact_id":pending[0],"operation_key":None,"due_at":pending[2]})
    last=jobs[-1][0] if jobs else ""
    conn.execute("""INSERT INTO ingest_recovery_scan_cursor VALUES(1,?,?)
        ON CONFLICT(singleton) DO UPDATE SET last_job_id=excluded.last_job_id,updated_at=excluded.updated_at""",(last,ts))
    return result


def telemetry(conn,job_id,*,as_of=None):
    ts=as_of or now()
    groups=[]
    if table_exists(conn,"ingest_delivery_operation"):
        for state,code,n,attempts,oldest in conn.execute("""SELECT o.state,o.reason_code,COUNT(*),SUM(o.attempts),
            MIN((SELECT MIN(e.created_at) FROM ingest_delivery_operation_event e WHERE e.operation_key=o.operation_key))
            FROM ingest_delivery_operation o JOIN artifacts a ON a.id=o.artifact_id WHERE a.job_id=?
            GROUP BY o.state,o.reason_code ORDER BY o.state,o.reason_code""",(job_id,)):
            age=None
            if oldest:
                try:
                    age=max(0,int((datetime.fromisoformat(ts)-datetime.fromisoformat(oldest)).total_seconds()))
                except (ValueError,TypeError):
                    pass
            groups.append({"state":state,"reason_code":code,"operations":n,"attempts":attempts,"oldest_operation_age_seconds":age})
    projection=conn.execute("SELECT status,attempts,max_attempts,last_error FROM projection_outbox WHERE job_id=?",(job_id,)).fetchone()
    # Do not export raw historical error strings.
    return {"schema":"MSC-INGEST-RECOVERY-TELEMETRY-1.0","as_of":ts,
            "adapter_operations":sum(x["operations"] for x in groups),
            "adapter_attempt_reservations":sum(x["attempts"] for x in groups),
            "adapter_groups":groups,"projection":None if not projection else
                {"state":projection[0],"attempts":projection[1],"max_attempts":projection[2]},
            "legacy_delivery_history_inferred":False,"age_basis":"first recorded operation event"}


def legacy_block_summary(conn):
    """Report missing historical receipts without synthesizing timestamps or retry eligibility."""
    blocked=conn.execute("""SELECT COUNT(*) FROM artifacts a JOIN jobs j ON j.id=a.job_id
        LEFT JOIN artifact_workflow w ON w.artifact_id=a.id
        LEFT JOIN ingest_block_receipt b ON b.artifact_id=a.id
        WHERE a.status NOT IN ('REJECTED','SUPERSEDED')
        AND ((a.status='STAGED' AND a.disposition IN ('QUARANTINE','REVIEW_REQUIRED'))
            OR w.work_state IN ('blocked','dead_letter') OR j.status='FAILED')
        AND b.artifact_id IS NULL""").fetchone()[0]
    return {"schema":SCHEMA,"unknown_receipt_count":blocked,"legacy_automatic_retry_permitted":False}
