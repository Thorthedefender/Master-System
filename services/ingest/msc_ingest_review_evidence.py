"""Aggregate export and durable in-app review notification receipts."""
from datetime import datetime, timezone
import json

if __package__:
    from .msc_ingest_classifier import classification_reason_fields
    from .msc_ingest_backlog_detail import DOMAINS
else:
    from msc_ingest_classifier import classification_reason_fields
    from msc_ingest_backlog_detail import DOMAINS

AUDIT_SCHEMA = "MSC-INGEST-REVIEW-ACTION-1.0"
EXPORT_SCHEMA = "MSC-INGEST-QUEUE-EXPORT-1.0"
NOTIFICATION_SCHEMA = "MSC-INGEST-REVIEW-NOTIFICATION-1.0"


def install_notification_receipts(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS ingest_review_notification (
        artifact_id TEXT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
        state_key TEXT NOT NULL, window_utc TEXT NOT NULL,
        notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT NOT NULL,
        UNIQUE(artifact_id,state_key,window_utc)
    )""")


def aggregate_export(conn, job_id):
    """Only allowlisted categories/counts; never export identifiers or paths."""
    from collections import Counter
    active = Counter()
    historical = Counter()
    known = {"REVIEW_REQUIRED","QUARANTINE","AUTO_STAGE","APPROVED_FOR_DOWNSTREAM_IMPORT",
             "REJECTED","SUPERSEDED_BY_TRUSTED_PACKAGE"}
    for status, disposition, domain, reason, raw in conn.execute(
            "SELECT status,disposition,domain,reason,metadata_json FROM artifacts WHERE job_id=?", (job_id,)):
        lane = disposition if disposition in known else "unknown"
        historical[lane] += 1
        if status != "STAGED" or lane not in {"REVIEW_REQUIRED","QUARANTINE"}:
            continue
        try:
            metadata = json.loads(raw or "{}")
        except (TypeError, ValueError):
            metadata = {}
        code = classification_reason_fields(metadata,reason,disposition)["reason_code"]
        active[(lane,domain if domain in DOMAINS else "unknown",code)] += 1
    return {"schema":EXPORT_SCHEMA,"captured_at_utc":datetime.now(timezone.utc).isoformat(),
            "active_total":sum(active.values()),
            "active_counts":[{"disposition":lane,"domain":domain,"reason_code":reason,"artifacts":n}
                             for (lane,domain,reason),n in sorted(active.items())],
            "historical_disposition_counts":dict(sorted(historical.items())),
            "identifiers_or_raw_content_included":False,"writes_performed":False}


def record_notification(conn, job_id, artifact_id, *, now=None):
    """Caller holds BEGIN IMMEDIATE. One durable in-app notice per state/day.
    No external transport, automatic approval, or delivery guarantee.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("notification time must be timezone-aware")
    now = now.astimezone(timezone.utc)
    row = conn.execute("SELECT status,disposition FROM artifacts WHERE id=? AND job_id=?",
                       (artifact_id,job_id)).fetchone()
    if row is None:
        raise KeyError("artifact_not_found")
    if row[0] != "STAGED" or row[1] not in {"REVIEW_REQUIRED","QUARANTINE"}:
        raise ValueError("not_active_review")
    transition = conn.execute("SELECT COALESCE(MAX(seq),0) FROM ingest_queue_transitions WHERE artifact_id=?",
                              (artifact_id,)).fetchone()[0]
    decision = conn.execute("SELECT COALESCE(MAX(seq),0) FROM artifact_decisions WHERE artifact_id=?",
                            (artifact_id,)).fetchone()[0]
    key = f"{row[1]}:{transition}:{decision}"
    window = now.date().isoformat()
    cur = conn.execute("""INSERT OR IGNORE INTO ingest_review_notification
        (artifact_id,state_key,window_utc,created_at) VALUES(?,?,?,?)""",
        (artifact_id,key,window,now.isoformat()))
    receipt = conn.execute("""SELECT notification_id,created_at FROM ingest_review_notification
        WHERE artifact_id=? AND state_key=? AND window_utc=?""",(artifact_id,key,window)).fetchone()
    return {"schema":NOTIFICATION_SCHEMA,"notification_id":receipt[0],"created_at":receipt[1],
            "window_utc":window,"created":cur.rowcount==1,"external_notification_sent":False}
