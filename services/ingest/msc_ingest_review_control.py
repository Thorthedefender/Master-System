"""Bounded review controls. Caller authentication is separate from per-item eligibility."""
import base64
import binascii
import hashlib
import hmac
import json
import os
import re
from datetime import datetime, timezone

if __package__:
    from .msc_ingest_classifier import classification_reason_fields
else:
    from msc_ingest_classifier import classification_reason_fields

if __package__:
    from .msc_ingest_review_evidence import install_notification_receipts
else:
    from msc_ingest_review_evidence import install_notification_receipts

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
        CREATE TABLE IF NOT EXISTS ingest_review_priority (
            artifact_id TEXT PRIMARY KEY REFERENCES artifacts(id) ON DELETE CASCADE,
            priority INTEGER NOT NULL CHECK(priority BETWEEN 0 AND 3),
            updated_at TEXT NOT NULL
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
    install_notification_receipts(conn)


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


def _reason(metadata_json, reason, disposition):
    try:
        metadata = json.loads(metadata_json or "{}")
    except (TypeError, ValueError):
        metadata = {}
    return classification_reason_fields(metadata, reason, disposition)["reason_code"]


def _age(created_at, as_of):
    try:
        date = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        now = datetime.fromisoformat(as_of)
        if date.tzinfo is None:
            return None
        return max(0, int((now - date).total_seconds()))
    except (TypeError, ValueError, AttributeError, OverflowError):
        return None


def queue_filters(filters):
    filters = dict(filters or {})
    allowed = {"status", "domain", "reason", "min_age_seconds", "max_age_seconds", "q", "sort"}
    if set(filters) - allowed:
        raise ValueError("unknown review queue filter")
    for key in ("status", "domain", "reason", "q", "sort"):
        if key in filters and (not isinstance(filters[key], str) or not filters[key] or len(filters[key]) > 128):
            raise ValueError("invalid review queue filter")
    if filters.get("status", "active") not in {"active", "REVIEW_REQUIRED", "QUARANTINE"}:
        raise ValueError("invalid review queue status")
    if filters.get("sort", "oldest") not in {"oldest", "priority"}:
        raise ValueError("invalid review queue sort")
    for key in ("domain", "reason"):
        if key in filters and not re.fullmatch(r"[a-z0-9_-]+", filters[key]):
            raise ValueError("invalid review queue filter")
    for key in ("min_age_seconds", "max_age_seconds"):
        if key in filters and (type(filters[key]) is not int or not 0 <= filters[key] <= 3155760000):
            raise ValueError("invalid age filter")
    if filters.get("min_age_seconds", 0) > filters.get("max_age_seconds", 3155760000):
        raise ValueError("inverted age range")
    return filters


def _cursor(job_id, fingerprint, as_of, priority, created_at, ident):
    return base64.urlsafe_b64encode(json.dumps([job_id, fingerprint, as_of, priority, created_at, ident], separators=(",", ":")).encode()).decode().rstrip("=")


def _decode_cursor(value, job_id, fingerprint):
    if not isinstance(value, str) or not value or len(value) > 2048 or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("invalid review cursor")
    try:
        decoded = json.loads(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)))
        if (not isinstance(decoded, list) or len(decoded) != 6
                or decoded[:2] != [job_id, fingerprint]
                or type(decoded[3]) is not int or not 0 <= decoded[3] <= 3
                or any(not isinstance(decoded[i], str) or not decoded[i] or len(decoded[i]) > 128 for i in (2,4,5))
                or datetime.fromisoformat(decoded[2]).tzinfo is None):
            raise ValueError("invalid review cursor scope")
    except (ValueError, UnicodeError, binascii.Error) as exc:
        raise ValueError("invalid review cursor scope") from exc
    return decoded[2:]


def queue_page(conn, job_id, *, limit=50, cursor=None, filters=None, detail=False):
    """Two SQL statements per page, independent of page size. No raw content."""
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise ValueError("review page limit must be 1–100")
    if type(detail) is not bool:
        raise ValueError("invalid detail option")
    filters = queue_filters(filters)
    fingerprint = request_fingerprint({"filters": filters, "detail": detail})
    as_of = datetime.now(timezone.utc).isoformat(timespec="seconds")
    boundary = None
    if cursor is not None:
        as_of, priority, created_at, ident = _decode_cursor(cursor, job_id, fingerprint)
        boundary = (priority, created_at, ident)
    conn.create_function("msc_review_reason", 3, _reason, deterministic=True)
    conn.create_function("msc_review_age", 2, _age, deterministic=True)
    priority_sort = filters.get("sort") == "priority"
    where = ["a.job_id=?", "a.status='STAGED'", "a.disposition IN ('REVIEW_REQUIRED','QUARANTINE')"]
    args = [job_id]
    if filters.get("status", "active") != "active":
        where.append("a.disposition=?")
        args.append(filters["status"])
    if "domain" in filters:
        where.append("a.domain=?")
        args.append(filters["domain"])
    if "reason" in filters:
        where.append("msc_review_reason(a.metadata_json,a.reason,a.disposition)=?")
        args.append(filters["reason"])
    for key, op in (("min_age_seconds", ">="), ("max_age_seconds", "<=")):
        if key in filters:
            where.append("msc_review_age(a.created_at,?)" + op + "?")
            args.extend([as_of, filters[key]])
    if "q" in filters:
        # Literal case-insensitive ID/path substring; no wildcard or content search.
        where.append("(instr(lower(a.id),lower(?))>0 OR instr(lower(a.relative_path),lower(?))>0)")
        args.extend([filters["q"], filters["q"]])
    condition = " AND ".join(where)
    total = conn.execute("SELECT COUNT(*) FROM artifacts a WHERE " + condition, args).fetchone()[0]
    rank = "COALESCE(p.priority,0)" if priority_sort else "0"
    if boundary is not None:
        priority, created_at, ident = boundary
        condition += f" AND (-{rank},a.created_at,a.id) > (?,?,?)"
        args.extend([-priority, created_at, ident])
    # Limit the core page before joining the detail projection.
    fields = (",w.stage AS workflow_stage,w.work_state,"
              "(SELECT d.action FROM artifact_decisions d WHERE d.artifact_id=page.artifact_id ORDER BY d.seq DESC LIMIT 1) AS latest_action,"
              "(SELECT COUNT(*) FROM artifact_people ap WHERE ap.artifact_id=page.artifact_id) AS person_link_count") if detail else ""
    join = "LEFT JOIN artifact_workflow w ON w.artifact_id=page.artifact_id" if detail else ""
    rows = conn.execute(f"""
        WITH page AS (
            SELECT a.id AS artifact_id,a.created_at,a.domain,a.disposition,
                   msc_review_reason(a.metadata_json,a.reason,a.disposition) AS reason_code,
                   msc_review_age(a.created_at,?) AS age_seconds,
                   COALESCE(p.priority,0) AS owner_priority,{rank} AS sort_priority,
                   COALESCE(r.revision,0) AS expected_revision
            FROM artifacts a LEFT JOIN ingest_review_revision r ON r.artifact_id=a.id
            LEFT JOIN ingest_review_priority p ON p.artifact_id=a.id
            WHERE {condition} ORDER BY sort_priority DESC,a.created_at,a.id LIMIT ?
        )
        SELECT page.*{fields} FROM page {join}
        ORDER BY page.sort_priority DESC,page.created_at,page.artifact_id
        """, (as_of,*args,limit+1)).fetchall()
    page = [dict(row) for row in rows[:limit]]
    next_cursor = (_cursor(job_id,fingerprint,as_of,page[-1]["sort_priority"],page[-1]["created_at"],page[-1]["artifact_id"])
                   if len(rows) > limit else None)
    for row in page:
        row.pop("sort_priority", None)
    return {"schema": "MSC-INGEST-REVIEW-QUEUE-1.1", "job_id": job_id, "items": page,
            "matched_total": total, "as_of": as_of, "age_basis": "artifact_created_at",
            "next_cursor": next_cursor, "sort": "priority_desc,created_at,id" if priority_sort else "created_at,id",
            "snapshot_across_pages": False, "priority_changes_eligibility": False}
