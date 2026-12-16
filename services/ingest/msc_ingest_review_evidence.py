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
    conn.execute("""CREATE TABLE IF NOT EXISTS ingest_review_reconcile_checkpoint (
        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
        last_job_id TEXT NOT NULL, complete INTEGER NOT NULL CHECK(complete IN (0,1)),
        updated_at TEXT NOT NULL
    )""")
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


def review_clearance_metrics(conn, *, since=None, until=None):
    """Observed decision cohort only; never estimate historical approval rate.
    Count first qualifying resolution per artifact in the window, not replays.
    Previously quarantined, auto-staged and retired rows are excluded.
    """
    from collections import Counter
    counts=Counter()
    seen=set()
    first=None
    args=[]
    where="event_type='ARTIFACT_REVIEW_DECISION'"
    if since is not None:
        where+=" AND created_at>=?"
        args.append(since)
    if until is not None:
        where+=" AND created_at<?"
        args.append(until)
    for ident, raw, stamp in conn.execute(
            "SELECT artifact_id,detail_json,created_at FROM audit_events WHERE "+where+" ORDER BY seq",args):
        try:
            detail=json.loads(raw or "{}")
        except (ValueError,TypeError):
            counts["unknown_legacy"]+=1
            continue
        if (not isinstance(detail,dict) or detail.get("schema")!=AUDIT_SCHEMA
                or "prior_status" not in detail or "prior_disposition" not in detail):
            counts["unknown_legacy"]+=1
            continue
        if detail.get("outcome")!="committed" or detail.get("action") not in {"APPROVE","REJECT"}:
            continue
        if detail.get("prior_status")!="STAGED" or detail.get("prior_disposition")!="REVIEW_REQUIRED":
            counts["excluded_not_active_review"]+=1
            continue
        if not ident or ident in seen:
            counts["excluded_repeat_resolution"]+=1
            continue
        seen.add(ident)
        first=first or stamp
        counts["approved" if detail["action"]=="APPROVE" else "rejected"]+=1
    denominator=counts["approved"]+counts["rejected"]
    return {"schema":"MSC-INGEST-REVIEW-CLEARANCE-1.0",
            "basis":"first recorded resolution from STAGED/REVIEW_REQUIRED per artifact within window",
            "since":since,"until_exclusive":until,"first_eligible_event_at":first,
            "approved":counts["approved"],"rejected":counts["rejected"],"eligible_resolutions":denominator,
            "approval_rate":counts["approved"]/denominator if denominator else None,
            "excluded_not_active_review":counts["excluded_not_active_review"],
            "excluded_repeat_resolution":counts["excluded_repeat_resolution"],
            "unknown_legacy":counts["unknown_legacy"],"historical_coverage_claimed":False}
