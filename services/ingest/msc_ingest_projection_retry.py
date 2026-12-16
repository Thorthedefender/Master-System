"""Durable projection retry coordination. No network I/O inside SQLite transactions."""
import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone

SCHEMA = "MSC-INGEST-PROJECTION-RETRY-1.0"
TRANSIENT = frozenset({"http_429","http_502","http_503","http_504","connect_refused","dns_unavailable"})
REASONS = TRANSIENT | frozenset({"delivered","unauthorized","invalid_request","unknown_delivery_outcome",
    "application_rejected","not_configured","lease_expired_unsent","budget_exhausted","cancelled","legacy_unknown"})


def utc(now=None):
    return (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")


def backoff_seconds(attempt, operation):
    # Deterministic jitter in [0,25%], stable across restart.
    base = min(240,2 ** min(max(1,int(attempt)),8))
    fraction = int(hashlib.sha256(str(operation).encode()).hexdigest()[:8],16)/0xffffffff
    return min(300,base+int(base*0.25*fraction))


def http_reason(status):
    if status in (401,403):
        return "unauthorized"
    if status in (429,502,503,504):
        return "http_"+str(status)
    if 400<=status<500:
        return "invalid_request"
    return "unknown_delivery_outcome"


def install_retry_controls(conn):
    conn.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS ingest_projection_lease(
            job_id TEXT PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,
            generation INTEGER NOT NULL, token TEXT NOT NULL UNIQUE,
            phase TEXT NOT NULL CHECK(phase IN ('reserved','dispatched')),
            expires_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ingest_projection_attempt(
            token TEXT PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            generation INTEGER NOT NULL, attempt_no INTEGER NOT NULL,
            started_at TEXT NOT NULL, finished_at TEXT, outcome TEXT, reason_code TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_projection_attempt_job ON ingest_projection_attempt(job_id,generation,attempt_no);
        CREATE TABLE IF NOT EXISTS ingest_projection_dead_letter(
            job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            generation INTEGER NOT NULL, attempts INTEGER NOT NULL,
            reason_code TEXT NOT NULL, stopped_at TEXT NOT NULL,
            PRIMARY KEY(job_id,generation)
        );
        CREATE TABLE IF NOT EXISTS ingest_projection_owner_request(
            job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            operation_key TEXT NOT NULL, fingerprint TEXT NOT NULL,
            receipt_json TEXT NOT NULL, PRIMARY KEY(job_id,operation_key)
        );
        COMMIT;
    """)


def stop(conn, row, code, now, *, failed_ids=()):
    conn.execute("""INSERT OR IGNORE INTO ingest_projection_dead_letter VALUES(?,?,?,?,?)""",
        (row["job_id"],row["generation"],row["attempts"],code,now))
    conn.execute("""UPDATE projection_outbox SET status='dead_letter',last_error=?,updated_at=?,next_attempt_at=?,delivered_at=NULL
        WHERE job_id=? AND generation=?""",(code,now,now,row["job_id"],row["generation"]))
    args=[code,code,now,row["job_id"]]
    condition=""
    if failed_ids:
        condition=" AND artifact_id IN ("+",".join("?" for _ in failed_ids)+")"
        args.extend(failed_ids)
    conn.execute("""UPDATE artifact_workflow SET stage='projection_handoff_stopped',work_state='dead_letter',
        blocked_reason=?,last_error=?,updated_at=? WHERE job_id=? AND work_state='active'
        AND EXISTS (SELECT 1 FROM artifacts a WHERE a.id=artifact_workflow.artifact_id
            AND (a.status='APPROVED' OR (a.status='STAGED' AND a.disposition='AUTO_STAGE')))"""+condition,args)


def claim(conn, job_id, *, now=None, lease_seconds=120):
    now_dt=now or datetime.now(timezone.utc)
    stamp=utc(now_dt)
    row=conn.execute("""SELECT p.* FROM projection_outbox p JOIN jobs j ON j.id=p.job_id
        WHERE p.job_id=? AND p.status='pending' AND p.next_attempt_at<=?
        AND j.status NOT IN ('FAILED','PROCESSING','REJECTED','SUPERSEDED')""",(job_id,stamp)).fetchone()
    if row is None:
        return None
    lease=conn.execute("SELECT * FROM ingest_projection_lease WHERE job_id=?",(job_id,)).fetchone()
    if lease:
        if lease["expires_at"]>stamp:
            return None
        code="unknown_delivery_outcome" if lease["phase"]=="dispatched" else "lease_expired_unsent"
        conn.execute("UPDATE ingest_projection_attempt SET finished_at=?,outcome='expired',reason_code=? WHERE token=? AND finished_at IS NULL",(stamp,code,lease["token"]))
        conn.execute("DELETE FROM ingest_projection_lease WHERE job_id=? AND token=?",(job_id,lease["token"]))
        if code=="unknown_delivery_outcome":
            stop(conn,row,code,stamp)
            return None
    if row["attempts"]>=row["max_attempts"]:
        stop(conn,row,"budget_exhausted",stamp)
        return None
    token="lease_"+uuid.uuid4().hex
    expires=utc(now_dt+timedelta(seconds=max(60,min(int(lease_seconds),600))))
    attempt=row["attempts"]+1
    conn.execute("UPDATE projection_outbox SET attempts=?,updated_at=? WHERE job_id=? AND generation=?",(attempt,stamp,job_id,row["generation"]))
    conn.execute("INSERT INTO ingest_projection_lease VALUES(?,?,?,'reserved',?)",(job_id,row["generation"],token,expires))
    conn.execute("INSERT INTO ingest_projection_attempt(token,job_id,generation,attempt_no,started_at) VALUES(?,?,?,?,?)",
        (token,job_id,row["generation"],attempt,stamp))
    return {**dict(row),"attempts":attempt,"lease_token":token,"lease_expires_at":expires}


def begin_dispatch(conn, job_id, generation, token, *, now=None):
    stamp=utc(now)
    return conn.execute("""UPDATE ingest_projection_lease SET phase='dispatched'
        WHERE job_id=? AND generation=? AND token=? AND phase='reserved' AND expires_at>?
        AND EXISTS(SELECT 1 FROM projection_outbox p JOIN jobs j ON j.id=p.job_id
          WHERE p.job_id=? AND p.generation=? AND p.status='pending'
          AND j.status NOT IN ('FAILED','PROCESSING','REJECTED','SUPERSEDED'))""",
        (job_id,generation,token,stamp,job_id,generation)).rowcount==1


def acknowledge(conn, job_id, generation, token, *, ok, reason_code, failed_ids=(), now=None):
    now_dt=now or datetime.now(timezone.utc)
    stamp=utc(now_dt)
    row=conn.execute("SELECT * FROM projection_outbox WHERE job_id=?",(job_id,)).fetchone()
    if row is None:
        raise KeyError(job_id)
    lease=conn.execute("SELECT * FROM ingest_projection_lease WHERE job_id=? AND token=? AND generation=?",
                       (job_id,token,generation)).fetchone()
    if lease is None or lease["expires_at"]<=stamp:
        return {**dict(row),"acknowledgement_ignored":True}
    code="delivered" if ok else reason_code if reason_code in REASONS else "legacy_unknown"
    conn.execute("UPDATE ingest_projection_attempt SET finished_at=?,outcome=?,reason_code=? WHERE token=? AND finished_at IS NULL",
                 (stamp,"delivered" if ok else "failed",code,token))
    conn.execute("DELETE FROM ingest_projection_lease WHERE job_id=? AND token=?",(job_id,token))
    if row["status"]!="pending" or row["generation"]!=generation:
        return {**dict(row),"acknowledgement_ignored":True}
    if ok:
        conn.execute("""UPDATE projection_outbox SET status='delivered',last_error='',updated_at=?,next_attempt_at=?,delivered_at=?
            WHERE job_id=? AND generation=?""",(stamp,stamp,stamp,job_id,generation))
    elif code not in TRANSIENT or row["attempts"]>=row["max_attempts"]:
        stop(conn,row,code,stamp,failed_ids=failed_ids)
    else:
        due=utc(now_dt+timedelta(seconds=backoff_seconds(row["attempts"],token)))
        conn.execute("""UPDATE projection_outbox SET last_error=?,updated_at=?,next_attempt_at=?,delivered_at=NULL
            WHERE job_id=? AND generation=?""",(code,stamp,due,job_id,generation))
    return dict(conn.execute("SELECT * FROM projection_outbox WHERE job_id=?",(job_id,)).fetchone())


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()
