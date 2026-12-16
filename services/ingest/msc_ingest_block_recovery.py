"""Conservative blocked-state receipts and read-only diagnostics."""
from datetime import datetime, timezone
from collections import Counter
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
import json
import sqlite3

SCHEMA = "MSC-INGEST-BLOCK-RECEIPT-1.0"
# Only controlled workflow stages, never classify arbitrary error text.
TECHNICAL = {
    "recycle_failed": "reanalysis_failed",
    "recycle_handoff_failed": "handoff_queue_failed",
    "projection_blocked": "native_projection_failed",
    "projection_handoff_stopped": "handoff_retry_exhausted",
    "recycle_limit_reached": "recycle_limit_reached",
    "source_integrity_blocked": "source_integrity_failed",
    "storage_blocked": "storage_unavailable",
    "operator_recovery_hold": "operator_hold",
    "projection_cancelled": "projection_cancelled",
}
STAGES = frozenset(TECHNICAL) | {"blocked","owner_review","ready_for_projection","staged","native_projection","retired","recycle_pending","verified"}


def install_block_receipts(conn):
    """Additive and lazy: no historical scan or invented block timestamps."""
    conn.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS ingest_source_integrity_hold (
            artifact_id TEXT PRIMARY KEY REFERENCES artifacts(id) ON DELETE CASCADE,
            code TEXT NOT NULL, expected_sha256 TEXT, entered_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ingest_block_receipt (
            artifact_id TEXT PRIMARY KEY REFERENCES artifacts(id) ON DELETE CASCADE,
            code TEXT NOT NULL, category TEXT NOT NULL, stage TEXT NOT NULL,
            retry_eligible INTEGER NOT NULL CHECK(retry_eligible IN (0,1)),
            entered_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        COMMIT;
    """)
    # A single SQL expression is shared by all transition triggers. Unknown
    # technical causes are visible, but not granted automatic retry permission.
    select = """
        INSERT INTO ingest_block_receipt(artifact_id,code,category,stage,retry_eligible,entered_at,updated_at)
        SELECT a.id,
            CASE WHEN w.stage='source_integrity_blocked' THEN 'source_integrity_failed'
                 WHEN a.status='STAGED' AND a.disposition='QUARANTINE' THEN 'policy_quarantine'
                 WHEN a.status='STAGED' AND a.disposition='REVIEW_REQUIRED' THEN 'policy_review'
                 WHEN j.status='FAILED' THEN 'source_job_failed'
                 WHEN w.stage='recycle_failed' THEN 'reanalysis_failed'
                 WHEN w.stage='recycle_handoff_failed' THEN 'handoff_queue_failed'
                 WHEN w.stage='projection_blocked' THEN 'native_projection_failed'
                 WHEN w.stage='projection_handoff_stopped' THEN 'handoff_retry_exhausted'
                 WHEN w.stage='recycle_limit_reached' THEN 'recycle_limit_reached'
                 WHEN w.stage='source_integrity_blocked' THEN 'source_integrity_failed'
                 WHEN w.stage='storage_blocked' THEN 'storage_unavailable'
                 ELSE 'unknown_block' END,
            CASE WHEN w.stage='source_integrity_blocked' THEN 'technical_or_unresolved'
                 WHEN a.status='STAGED' AND a.disposition IN ('QUARANTINE','REVIEW_REQUIRED') THEN 'policy'
                 ELSE 'technical_or_unresolved' END,
            COALESCE(w.stage,'blocked'),0,
            strftime('%Y-%m-%dT%H:%M:%fZ','now'),strftime('%Y-%m-%dT%H:%M:%fZ','now')
        FROM artifacts a JOIN jobs j ON j.id=a.job_id LEFT JOIN artifact_workflow w ON w.artifact_id=a.id
        WHERE {match} AND a.status NOT IN ('REJECTED','SUPERSEDED')
          AND ((a.status='STAGED' AND a.disposition IN ('QUARANTINE','REVIEW_REQUIRED'))
               OR w.work_state IN ('blocked','dead_letter') OR j.status='FAILED')
        ON CONFLICT(artifact_id) DO UPDATE SET code=excluded.code,category=excluded.category,
            stage=excluded.stage,retry_eligible=0,
            entered_at=CASE WHEN ingest_block_receipt.code=excluded.code AND ingest_block_receipt.stage=excluded.stage
                            THEN ingest_block_receipt.entered_at ELSE excluded.entered_at END,
            updated_at=excluded.updated_at
    """
    for name, table, event, match, oldmatch in (
        ("workflow_insert","artifact_workflow","INSERT","a.id=NEW.artifact_id","artifact_id=NEW.artifact_id"),
        ("workflow_update","artifact_workflow","UPDATE OF stage,work_state","a.id=NEW.artifact_id","artifact_id=NEW.artifact_id"),
        ("artifact_insert","artifacts","INSERT","a.id=NEW.id","artifact_id=NEW.id"),
        ("artifact_update","artifacts","UPDATE OF status,disposition","a.id=NEW.id","artifact_id=NEW.id"),
        ("job_update","jobs","UPDATE OF status","a.job_id=NEW.id","artifact_id IN (SELECT id FROM artifacts WHERE job_id=NEW.id)"),
    ):
        conn.execute(f"""CREATE TRIGGER IF NOT EXISTS ingest_block_{name} AFTER {event} ON {table}
        BEGIN
            {select.format(match=match)};
            DELETE FROM ingest_block_receipt WHERE {oldmatch}
              AND NOT EXISTS (SELECT 1 FROM artifacts a JOIN jobs j ON j.id=a.job_id
                  LEFT JOIN artifact_workflow w ON w.artifact_id=a.id
                  WHERE a.id=ingest_block_receipt.artifact_id AND a.status NOT IN ('REJECTED','SUPERSEDED')
                  AND ((a.status='STAGED' AND a.disposition IN ('QUARANTINE','REVIEW_REQUIRED'))
                       OR w.work_state IN ('blocked','dead_letter') OR j.status='FAILED'));
        END""")


def block_inventory(conn, job_id, *, now=None, overdue_seconds=86400, limit=100, after_id=""):
    """Current blocked inventory, legacy rows explicitly lack entry time."""
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be 1–100")
    if type(overdue_seconds) is not int or not 1 <= overdue_seconds <= 31557600:
        raise ValueError("invalid overdue threshold")
    now = now or datetime.now(timezone.utc)
    base = """FROM artifacts a JOIN jobs j ON j.id=a.job_id
        LEFT JOIN artifact_workflow w ON w.artifact_id=a.id
        LEFT JOIN ingest_block_receipt b ON b.artifact_id=a.id
        WHERE a.job_id=? AND a.status NOT IN ('REJECTED','SUPERSEDED')
        AND ((a.status='STAGED' AND a.disposition IN ('QUARANTINE','REVIEW_REQUIRED'))
             OR w.work_state IN ('blocked','dead_letter') OR j.status='FAILED')"""
    counts=Counter()
    oldest=None
    overdue=unknown_age=0
    page=[]
    more=False
    for row in conn.execute("""SELECT a.id,a.status,a.disposition,j.status,
        w.stage,w.work_state,b.code,b.category,b.entered_at """+base+" ORDER BY a.id",(job_id,)):
        ident,status,disposition,job_status,stage,state,code,category,entered=row
        if stage=="source_integrity_blocked":
            code,category="source_integrity_failed","technical_or_unresolved"
        elif status=="STAGED" and disposition in {"QUARANTINE","REVIEW_REQUIRED"}:
            code,category=("policy_quarantine" if disposition=="QUARANTINE" else "policy_review"),"policy"
        elif job_status=="FAILED":
            code,category="source_job_failed","technical_or_unresolved"
        else:
            code,category=TECHNICAL.get(stage,"unknown_block"),"technical_or_unresolved"
        counts[(category,code)]+=1
        age=None
        if entered:
            try:
                timestamp=datetime.fromisoformat(entered.replace("Z","+00:00"))
                if timestamp.tzinfo is not None and timestamp<=now:
                    age=int((now-timestamp).total_seconds())
            except (ValueError,TypeError,OverflowError):
                pass
        if age is None:
            unknown_age+=1
        else:
            oldest=age if oldest is None else max(oldest,age)
            overdue+=age>=overdue_seconds
        if ident>after_id:
            if len(page)<limit:
                page.append({"artifact_id":ident,"schema":SCHEMA,"code":code,"category":category,
                    "stage":stage if stage in STAGES else "unknown",
                    "entered_at":entered,"age_seconds":age,"retry_eligible":False,
                    "owner_recovery_required":True,"legacy_age_unknown":age is None})
            else:
                more=True
    return {"schema":"MSC-INGEST-BLOCK-INVENTORY-1.0","total":sum(counts.values()),
            "counts":[{"category":cat,"code":code,"artifacts":n} for (cat,code),n in sorted(counts.items())],
            "oldest_known_age_seconds":oldest,"overdue_known_count":overdue,"unknown_age_count":unknown_age,
            "overdue_threshold_seconds":overdue_seconds,"items":page,
            "next_after_id":page[-1]["artifact_id"] if more else None,"automatic_recovery_performed":False}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def probe_dependency(url, *, token="", timeout=3):
    """Read-only HEAD to an operator-configured URL, no redirects or body reads."""
    if not url:
        return {"status":"not_configured","retry_eligible":False}
    try:
        parts=urlsplit(url)
        if parts.scheme not in {"http","https"} or not parts.hostname or parts.username or parts.password:
            return {"status":"invalid_configuration","retry_eligible":False}
        headers={"Accept":"application/json"}
        if token:
            headers["X-MSC-Internal-Token"]=token
        with build_opener(_NoRedirect()).open(Request(url,headers=headers,method="HEAD"),timeout=timeout) as response:
            status=int(response.status)
    except HTTPError as exc:
        status=exc.code
        exc.close()
    except (URLError,TimeoutError,OSError):
        return {"status":"unavailable","retry_eligible":False}
    except ValueError:
        return {"status":"invalid_configuration","retry_eligible":False}
    state=("reachable" if 200<=status<300 else "unauthorized" if status in {401,403}
           else "method_unsupported" if status in {405,501} else "unavailable" if status>=500
           else "unexpected_response")
    return {"status":state,"http_status":status,"retry_eligible":False,
            "dependency_health_certified":False}
