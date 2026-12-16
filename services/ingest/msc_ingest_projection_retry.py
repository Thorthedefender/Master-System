"""Durable projection retry coordination. No network I/O inside SQLite transactions."""
import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone

SCHEMA = "MSC-INGEST-PROJECTION-RETRY-1.0"
TRANSIENT = frozenset({"http_429","connect_refused","dns_unavailable"})
# Gateway responses can follow a successful upstream mutation. Until remote
# receipt reconciliation exists, keep their distinct codes but stop them.
REASONS = TRANSIENT | frozenset({"http_502","http_503","http_504","delivered","unauthorized","invalid_request","unknown_delivery_outcome",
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


def acknowledge(conn, job_id, generation, token, *, ok, reason_code, failed_ids=(), retry_after_seconds=None, now=None):
    now_dt=now or datetime.now(timezone.utc)
    stamp=utc(now_dt)
    row=conn.execute("SELECT * FROM projection_outbox WHERE job_id=?",(job_id,)).fetchone()
    if row is None:
        raise KeyError(job_id)
    lease=conn.execute("SELECT * FROM ingest_projection_lease WHERE job_id=? AND token=? AND generation=?",
                       (job_id,token,generation)).fetchone()
    if lease is None or lease["expires_at"]<=stamp or lease["phase"]!="dispatched":
        return {**dict(row),"acknowledgement_ignored":True}
    code="delivered" if ok else reason_code if reason_code in REASONS else "legacy_unknown"
    conn.execute("UPDATE ingest_projection_attempt SET finished_at=?,outcome=?,reason_code=? WHERE token=? AND finished_at IS NULL",
                 (stamp,"delivered" if ok else "failed",code,token))
    conn.execute("DELETE FROM ingest_projection_lease WHERE job_id=? AND token=?",(job_id,token))
    if row["status"]!="pending" or row["generation"]!=generation:
        # A newer queued generation does not make an older ambiguous send safe.
        if row["status"]=="pending" and not ok and code not in TRANSIENT:
            stop(conn,row,code,stamp,failed_ids=failed_ids)
        return {**dict(row),"acknowledgement_ignored":True}
    if ok:
        conn.execute("""UPDATE projection_outbox SET status='delivered',last_error='',updated_at=?,next_attempt_at=?,delivered_at=?
            WHERE job_id=? AND generation=?""",(stamp,stamp,stamp,job_id,generation))
    elif code not in TRANSIENT or row["attempts"]>=row["max_attempts"]:
        stop(conn,row,code,stamp,failed_ids=failed_ids)
    else:
        delay=backoff_seconds(row["attempts"],token)
        if retry_after_seconds is not None:
            delay=max(delay,min(3600,max(0,int(retry_after_seconds))))
        due=utc(now_dt+timedelta(seconds=delay))
        conn.execute("""UPDATE projection_outbox SET last_error=?,updated_at=?,next_attempt_at=?,delivered_at=NULL
            WHERE job_id=? AND generation=?""",(code,stamp,due,job_id,generation))
    return dict(conn.execute("SELECT * FROM projection_outbox WHERE job_id=?",(job_id,)).fetchone())


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def _operation_key(value):
    import re
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}",value):
        raise ValueError("invalid_operation_key")
    return value


def owner_request(conn, job_id, key, payload):
    key=_operation_key(key)
    digest=fingerprint(payload)
    row=conn.execute("SELECT fingerprint,receipt_json FROM ingest_projection_owner_request WHERE job_id=? AND operation_key=?",
                     (job_id,key)).fetchone()
    if row:
        if row[0]!=digest:
            raise ValueError("operation_key_conflict")
        return digest,{**json.loads(row[1]),"idempotent_replay":True}
    return digest,None


def save_owner_request(conn,job_id,key,digest,result,action,stamp):
    conn.execute("INSERT INTO ingest_projection_owner_request VALUES(?,?,?,?)",
                 (job_id,key,digest,json.dumps(result,sort_keys=True)))
    conn.execute("INSERT INTO audit_events(job_id,artifact_id,event_type,detail_json,created_at) VALUES(?,?,?,?,?)",
                 (job_id,None,action,json.dumps(result,sort_keys=True),stamp))


def cancel(conn,job_id,generation,key,*,now=None):
    if type(generation) is not int or generation<1:
        raise ValueError("invalid_generation")
    digest,replay=owner_request(conn,job_id,key,{"action":"cancel","generation":generation})
    if replay is not None:
        return replay
    row=conn.execute("SELECT * FROM projection_outbox WHERE job_id=?",(job_id,)).fetchone()
    if row is None:
        raise KeyError("projection_not_found")
    if row["generation"]!=generation or row["status"]!="pending":
        raise ValueError("projection_state_changed")
    stamp=utc(now)
    lease=conn.execute("SELECT * FROM ingest_projection_lease WHERE job_id=?",(job_id,)).fetchone()
    in_flight=bool(lease and lease["phase"]=="dispatched")
    conn.execute("""UPDATE projection_outbox SET status='cancelled',last_error='cancelled',updated_at=?
        WHERE job_id=? AND generation=?""",(stamp,job_id,generation))
    # A cancellation receipt does not rewrite completed or policy-held work.
    conn.execute("""UPDATE artifact_workflow SET stage='projection_cancelled',work_state='blocked',
        blocked_reason='owner cancelled future projection attempts',last_error='cancelled',updated_at=?
        WHERE job_id=? AND work_state='active'""",(stamp,job_id))
    if lease and not in_flight:
        conn.execute("UPDATE ingest_projection_attempt SET finished_at=?,outcome='cancelled',reason_code='cancelled' WHERE token=? AND finished_at IS NULL",
                     (stamp,lease["token"]))
        conn.execute("DELETE FROM ingest_projection_lease WHERE job_id=?",(job_id,))
    result={"schema":SCHEMA,"job_id":job_id,"generation":generation,"status":"cancelled",
            "attempts":row["attempts"],"in_flight_delivery_may_complete":in_flight,
            "future_dispatch_blocked":True,"idempotent_replay":False}
    save_owner_request(conn,job_id,key,digest,result,"MASTER_PROJECTION_CANCELLED",stamp)
    return result


def dead_letter_inventory(conn,job_id,*,limit=50,before_generation=None):
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid_limit")
    if before_generation is not None and (type(before_generation) is not int or before_generation<1):
        raise ValueError("invalid_generation")
    # Include pre-upgrade stopped rows without pretending a historical typed receipt existed.
    rows=conn.execute("""SELECT * FROM (
        SELECT job_id,generation,attempts,reason_code,stopped_at
        FROM ingest_projection_dead_letter WHERE job_id=?
        UNION ALL
        SELECT p.job_id,p.generation,p.attempts,'legacy_unknown',p.updated_at
        FROM projection_outbox p WHERE p.job_id=? AND p.status='dead_letter'
          AND NOT EXISTS(SELECT 1 FROM ingest_projection_dead_letter d
              WHERE d.job_id=p.job_id AND d.generation=p.generation)
        ) WHERE (? IS NULL OR generation<?)
        ORDER BY generation DESC LIMIT ?""",(job_id,job_id,before_generation,before_generation,limit+1)).fetchall()
    selected=[dict(row) for row in rows]
    return {"schema":SCHEMA,"job_id":job_id,"items":selected[:limit],
            "next_before_generation":selected[limit-1]["generation"] if len(selected)>limit else None,
            "historical_failures_preserved":True}


def replay_snapshot(conn,job_id,generation):
    """A bounded, exact job-scoped snapshot. Raw path/sha are internal only."""
    if type(generation) is not int or generation<1:
        raise ValueError("invalid_generation")
    row=conn.execute("""SELECT p.*,j.status AS job_status,j.source_sha256
        FROM projection_outbox p JOIN jobs j ON j.id=p.job_id WHERE p.job_id=?""",(job_id,)).fetchone()
    if row is None:
        raise KeyError("projection_not_found")
    if row["generation"]!=generation or row["status"]!="dead_letter":
        raise ValueError("stopped_generation_changed")
    if row["job_status"] in {"FAILED","PROCESSING","REJECTED","SUPERSEDED"}:
        raise ValueError("source_not_ready")
    if conn.execute("SELECT 1 FROM ingest_projection_lease WHERE job_id=?",(job_id,)).fetchone():
        raise ValueError("lease_reconciliation_required")
    failure=conn.execute("SELECT reason_code FROM ingest_projection_dead_letter WHERE job_id=? AND generation=?",(job_id,generation)).fetchone()
    code=failure[0] if failure else "legacy_unknown"
    # A replay of uncertain delivery requires remote receipt reconciliation.
    # Legacy and nontransient failures also need separate remediation evidence.
    if code not in TRANSIENT and code!="budget_exhausted":
        raise ValueError("failure_requires_separate_reconciliation")
    artifacts=[dict(x) for x in conn.execute("""SELECT a.id,a.status,a.disposition,a.sha256,a.size_bytes,a.staged_path,
        COALESCE(r.revision,0) AS review_revision,w.stage,w.work_state,
        EXISTS(SELECT 1 FROM ingest_source_integrity_hold h WHERE h.artifact_id=a.id) AS integrity_held,
        EXISTS(SELECT 1 FROM ingest_operator_hold h WHERE h.artifact_id=a.id) AS operator_held
        FROM artifacts a LEFT JOIN artifact_workflow w ON w.artifact_id=a.id
        LEFT JOIN ingest_review_revision r ON r.artifact_id=a.id
        WHERE a.job_id=? AND (a.status='APPROVED' OR (a.status='STAGED' AND a.disposition='AUTO_STAGE'))
        AND COALESCE(w.work_state,'') NOT IN ('completed','retired')
        ORDER BY a.id LIMIT 101""",(job_id,))]
    if not artifacts or len(artifacts)>100:
        raise ValueError("replay_scope_empty_or_over_limit")
    for art in artifacts:
        if art["integrity_held"] or art["operator_held"] or not art["staged_path"] or art["work_state"] not in {"active","dead_letter"} or (
                art["work_state"]=="dead_letter" and art["stage"]!="projection_handoff_stopped"):
            raise ValueError("artifact_requires_individual_recovery")
    snapshot={"job_id":job_id,"generation":generation,"attempts":row["attempts"],
              "max_attempts":row["max_attempts"],"failure_code":code,"job_status":row["job_status"],
              "source_sha256":row["source_sha256"],"artifacts":artifacts}
    return snapshot


def replay_commit(conn,job_id,generation,key,preview_token,*,now=None):
    if not isinstance(preview_token,str) or len(preview_token)!=64:
        raise ValueError("invalid_preview_token")
    digest,replay=owner_request(conn,job_id,key,{"action":"replay","generation":generation,"preview_token":preview_token})
    if replay is not None:
        return replay
    snapshot=replay_snapshot(conn,job_id,generation)
    if fingerprint(snapshot)!=preview_token:
        raise ValueError("stale_replay_preview")
    stamp=utc(now)
    # New budget is explicit owner authorization, never routine requeue.
    conn.execute("""UPDATE projection_outbox SET generation=generation+1,reason='owner authorized stopped projection replay',
        status='pending',attempts=0,next_attempt_at=?,last_error='',updated_at=?,delivered_at=NULL
        WHERE job_id=? AND generation=? AND status='dead_letter'""",(stamp,stamp,job_id,generation))
    for art in snapshot["artifacts"]:
        if art["work_state"]=="dead_letter":
            conn.execute("""UPDATE artifact_workflow SET stage='ready_for_projection',work_state='active',
                blocked_reason='',last_error='',updated_at=?,completed_at=NULL,retired_at=NULL
                WHERE artifact_id=? AND stage='projection_handoff_stopped' AND work_state='dead_letter'""",(stamp,art["id"]))
    result={"schema":SCHEMA,"job_id":job_id,"previous_generation":generation,"generation":generation+1,
            "status":"pending","artifacts_checked":len(snapshot["artifacts"]),"attempts":0,
            "previous_failure_code":snapshot["failure_code"],"prior_failure_preserved":True,
            "idempotent_replay":False,"direct_dispatch_performed":False}
    save_owner_request(conn,job_id,key,digest,result,"MASTER_PROJECTION_REPLAY_AUTHORIZED",stamp)
    return result
