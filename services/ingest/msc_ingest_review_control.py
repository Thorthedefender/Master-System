"""Bounded review controls. Caller authentication is separate from per-item eligibility."""
import base64
import binascii
import hashlib
import hmac
import json
import os
import re

MAX_BATCH = 100
MAX_PAGE = 100
PROTECTED = frozenset({"calibration", "financial", "medical", "calendar", "relational", "multimodal"})
ACTIVE = "status='STAGED' AND disposition IN ('REVIEW_REQUIRED','QUARANTINE')"


def install_review_controls(conn):
    # Lazy revision rows avoid scanning or rewriting historical artifacts.
    conn.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS ingest_review_revision (
            artifact_id TEXT PRIMARY KEY REFERENCES artifacts(id) ON DELETE CASCADE,
            revision INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ingest_review_request (
            artifact_id TEXT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
            request_key TEXT NOT NULL,
            payload_sha256 TEXT NOT NULL,
            result_json TEXT NOT NULL,
            PRIMARY KEY(artifact_id, request_key)
        );
        CREATE INDEX IF NOT EXISTS idx_ingest_review_cursor
            ON artifacts(job_id,status,created_at,id);
        CREATE TRIGGER IF NOT EXISTS ingest_review_artifact_revision
        AFTER UPDATE ON artifacts BEGIN
            INSERT INTO ingest_review_revision(artifact_id,revision) VALUES(NEW.id,1)
            ON CONFLICT(artifact_id) DO UPDATE SET revision=revision+1;
        END;
        CREATE TRIGGER IF NOT EXISTS ingest_review_decision_revision
        AFTER INSERT ON artifact_decisions BEGIN
            INSERT INTO ingest_review_revision(artifact_id,revision) VALUES(NEW.artifact_id,1)
            ON CONFLICT(artifact_id) DO UPDATE SET revision=revision+1;
        END;
        CREATE TRIGGER IF NOT EXISTS ingest_review_people_revision
        AFTER INSERT ON artifact_people_revisions BEGIN
            INSERT INTO ingest_review_revision(artifact_id,revision) VALUES(NEW.artifact_id,1)
            ON CONFLICT(artifact_id) DO UPDATE SET revision=revision+1;
        END;
        COMMIT;
    """)


def revision_for(conn, artifact_id):
    row = conn.execute("SELECT revision FROM ingest_review_revision WHERE artifact_id=?", (artifact_id,)).fetchone()
    return int(row[0]) if row else 0


def check_revision(expected, current):
    if type(expected) is not int or expected < 0:
        raise ValueError("expected_revision must be a nonnegative integer")
    if expected != current:
        raise ValueError("stale_review_revision")


def request_fingerprint(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def validate_request_key(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", value):
        raise ValueError("invalid idempotency_key")
    return value


def authorize_job(authorization, job_id):
    """Explicit server-side opt-in; actor labels/request JSON are not credentials."""
    token = os.getenv("MSC_INGEST_BATCH_REVIEW_TOKEN", "")
    jobs = {value.strip() for value in os.getenv("MSC_INGEST_BATCH_REVIEW_JOB_IDS", "").split(",") if value.strip()}
    if not token or len(token) < 32 or not jobs:
        raise PermissionError("batch_review_disabled")
    if not isinstance(authorization, str) or not authorization.startswith("Bearer "):
        raise PermissionError("batch_review_not_authorized")
    if not hmac.compare_digest(authorization[7:].encode(), token.encode()):
        raise PermissionError("batch_review_not_authorized")
    if not isinstance(job_id, str) or job_id not in jobs:
        raise PermissionError("batch_review_job_out_of_scope")


def batch_exclusion(conn, row, action, job_id):
    """Conservative scope: no protected, quarantine, identity or unresolved approvals."""
    if row is None or row["job_id"] != job_id:
        return "not_found_or_out_of_scope"
    if row["status"] != "STAGED" or row["disposition"] != "REVIEW_REQUIRED":
        return "not_active_review"
    try:
        metadata = json.loads(row["metadata_json"] or "{}")
    except (ValueError, TypeError):
        return "invalid_metadata"
    if not isinstance(metadata, dict):
        return "invalid_metadata"
    trace = metadata.get("route_trace")
    receipt = metadata.get("classification_receipt")
    if (not isinstance(trace, dict) or trace.get("schema") != "MSC-INGEST-ROUTE-TRACE-1.0"
            or not isinstance(receipt, dict) or receipt.get("schema") != "MSC-INGEST-CLASSIFICATION-1.1"):
        return "legacy_or_missing_evidence"
    observed = trace.get("observed_domain_codes")
    if (not isinstance(observed, list) or any(not isinstance(x, str) for x in observed)
            or row["domain"] in PROTECTED or PROTECTED.intersection(observed)
            or str(receipt.get("reason_code", "")).startswith("protected_")):
        return "protected_or_unknown_gate"
    if conn.execute("SELECT 1 FROM artifact_decisions WHERE artifact_id=? LIMIT 1", (row["id"],)).fetchone():
        return "prior_decision_requires_individual_review"
    if action == "REJECT":
        return None
    if action != "APPROVE":
        return "unsupported_batch_action"
    # Initial batch approval is intentionally narrow: explicit non-person
    # archive destination, intact format and successful structural analysis.
    route = str(row["proposed_route"] or "")
    analysis = metadata.get("content_analysis") or {}
    if (row["domain"] != "archive" or not route.startswith(("archive/", "project/"))
            or row["person_ref"] or trace.get("routing_status") != "resolved"
            or trace.get("format_condition") not in {"not_verified", "signature_consistent"}
            or not isinstance(analysis, dict) or analysis.get("status") not in {"parsed", "profiled", "structure_profiled"}
            or analysis.get("person_candidates") or metadata.get("related_person_refs")
            or metadata.get("package") or metadata.get("owner_review")
            or conn.execute("SELECT 1 FROM artifact_people WHERE artifact_id=? LIMIT 1", (row["id"],)).fetchone()):
        return "individual_approval_required"
    return None


def batch_items(items, *, commit=False):
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_BATCH:
        raise ValueError("batch must contain 1–100 explicit items")
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("invalid batch item")
        allowed = {"artifact_id", "action"} | ({"expected_revision", "idempotency_key", "confirm"} if commit else set())
        if set(item) - allowed:
            raise ValueError("unsupported batch item field")
        ident = item.get("artifact_id")
        if not isinstance(ident, str) or not ident or len(ident) > 128 or ident in seen:
            raise ValueError("invalid or repeated artifact_id")
        seen.add(ident)
        if not isinstance(item.get("action"), str) or item["action"] not in {"APPROVE", "REJECT"}:
            raise ValueError("each item requires explicit APPROVE or REJECT")
        if commit:
            if item.get("confirm") is not True:
                raise ValueError("each item requires explicit confirmation")
            check_revision(item.get("expected_revision"), item.get("expected_revision"))
            validate_request_key(item.get("idempotency_key"))
    return items


def preview(conn, job_id, items):
    rows = []
    for item in batch_items(items):
        row = conn.execute("SELECT * FROM artifacts WHERE id=? AND job_id=?", (item["artifact_id"], job_id)).fetchone()
        excluded = batch_exclusion(conn, row, item["action"], job_id)
        rows.append({"artifact_id": item["artifact_id"], "action": item["action"],
                     "eligible": excluded is None, "exclusion": excluded,
                     "expected_revision": revision_for(conn, item["artifact_id"]) if row is not None else None})
    eligible = sum(row["eligible"] for row in rows)
    return {"schema": "MSC-INGEST-BATCH-PREVIEW-1.0", "job_id": job_id,
            "requested": len(rows), "eligible": eligible, "excluded": len(rows)-eligible,
            "items": rows, "writes_performed": False, "authorization_granted": False}


def _cursor(job_id, created_at, ident):
    return base64.urlsafe_b64encode(json.dumps([job_id, created_at, ident], separators=(",", ":")).encode()).decode().rstrip("=")


def _decode_cursor(value, job_id):
    if not isinstance(value, str) or not value or len(value) > 1024 or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("invalid review cursor")
    try:
        decoded = json.loads(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)))
    except (ValueError, UnicodeError, binascii.Error) as exc:
        raise ValueError("invalid review cursor") from exc
    if (not isinstance(decoded, list) or len(decoded) != 3
            or any(not isinstance(x, str) or not x or len(x) > 128 for x in decoded)
            or decoded[0] != job_id):
        raise ValueError("invalid review cursor scope")
    return decoded[1:]


def queue_page(conn, job_id, *, limit=50, cursor=None):
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise ValueError("review page limit must be 1–100")
    where = "a.job_id=? AND a.status='STAGED' AND a.disposition IN ('REVIEW_REQUIRED','QUARANTINE')"
    args = [job_id]
    if cursor is not None:
        created_at, ident = _decode_cursor(cursor, job_id)
        where += " AND (a.created_at,a.id) > (?,?)"
        args += [created_at, ident]
    rows = conn.execute(f"""
        SELECT a.id AS artifact_id,a.created_at,a.domain,a.disposition,
               COALESCE(r.revision,0) AS expected_revision
        FROM artifacts a LEFT JOIN ingest_review_revision r ON r.artifact_id=a.id
        WHERE {where} ORDER BY a.created_at,a.id LIMIT ?
        """, (*args, limit+1)).fetchall()
    page = [dict(row) for row in rows[:limit]]
    next_cursor = _cursor(job_id, page[-1]["created_at"], page[-1]["artifact_id"]) if len(rows) > limit else None
    return {"schema": "MSC-INGEST-REVIEW-QUEUE-1.0", "job_id": job_id, "items": page,
            "next_cursor": next_cursor, "sort": "created_at,id", "snapshot_across_pages": False}
