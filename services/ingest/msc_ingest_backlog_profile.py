"""Read-only aggregate backlog profiles; these metrics never authorize promotion."""
from collections import Counter
import json
from .msc_ingest_extraction_coverage import COVERAGE_STATES, SCHEMA as EXTRACTION_SCHEMA
from math import isfinite
import re

from .msc_ingest_queue_metrics import classify_reason

ACTIVE = "status='STAGED' AND disposition IN ('REVIEW_REQUIRED','QUARANTINE')"
ARCHIVES = frozenset("application/zip application/x-zip-compressed application/x-tar application/gzip application/x-gzip application/x-bzip2 application/x-xz application/x-7z-compressed application/vnd.rar application/x-rar-compressed".split())
STRUCTURED = frozenset("application/json application/ld+json application/xml text/xml text/csv text/tab-separated-values application/x-ndjson application/yaml text/yaml".split())
DOCUMENTS = frozenset("application/pdf application/msword application/vnd.ms-excel application/vnd.ms-powerpoint application/rtf".split())
PROTECTED_DOMAINS = frozenset("calibration financial medical calendar relational multimodal".split())
BINS = ("0_to_lt_0.25", "0.25_to_lt_0.50", "0.50_to_lt_0.75", "0.75_to_lt_0.90", "0.90_to_1", "missing", "invalid")


def format_category(media_type):
    if not isinstance(media_type, str):
        return "unknown"
    mime = media_type.split(";", 1)[0].strip().lower()
    if not re.fullmatch(r"[a-z0-9!#$&^_.+-]+/[a-z0-9!#$&^_.+-]+", mime):
        return "unknown"
    if mime in ARCHIVES:
        return "archive"
    if mime in STRUCTURED:
        return "structured_text"
    if mime in DOCUMENTS or mime.startswith("application/vnd.openxmlformats-officedocument.") or mime.startswith("application/vnd.oasis.opendocument."):
        return "document"
    family = mime.split("/", 1)[0]
    if family in {"text", "image", "audio", "video"}:
        return family
    if mime == "application/octet-stream":
        return "binary"
    return "unknown"


def confidence_category(value):
    if value is None:
        return "missing"
    if not isinstance(value, (float, int)) or isinstance(value, bool) or not isfinite(value) or not 0 <= value <= 1:
        return "invalid"
    for index, upper in enumerate((.25, .50, .75, .90)):
        if value < upper:
            return BINS[index]
    return BINS[4]


def gate_category(reason, disposition, domain=None):
    code = classify_reason(reason, disposition)
    if code.startswith("protected_") or str(domain or "").strip().lower() in PROTECTED_DOMAINS:
        return "protected_policy_review"
    if code == "explicit_review_request":
        return "explicit_owner_review"
    if code in {"unknown_format", "mime_signature_mismatch", "content_analysis_failed"}:
        return "source_format_review"
    if code == "unresolved_attribution":
        return "attribution_review"
    if code in {"untrusted_manifest_route", "routing_conflict", "below_auto_stage_threshold", "unsupported_destination", "neutral_staging_review"}:
        return "routing_uncertainty"
    if code == "unclassified":
        return "routing_uncertainty"
    return "unresolved_gate"


def _columns(conn, table):
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def _breakdown(conn, column, classify, label):
    if column not in _columns(conn, "artifacts"):
        return {"available": False, "reason": "legacy_column_missing"}
    counts = Counter()
    for lane, value, n in conn.execute(f"SELECT disposition,{column},COUNT(*) FROM artifacts WHERE {ACTIVE} GROUP BY disposition,{column}"):
        counts[(lane, classify(value))] += n
    return {"available": True, "counts": [
        {"disposition": lane, label: category, "artifacts": n}
        for (lane, category), n in sorted(counts.items())
    ]}


def source_format_breakdown(conn):
    return {**_breakdown(conn, "media_type", format_category, "format"),
            "basis": "recorded_artifact_media_type_not_verified_file_signature_or_parent_archive"}


def confidence_distribution(conn):
    return {**_breakdown(conn, "confidence", confidence_category, "bin"),
            "bins": list(BINS), "basis": "stored_classifier_score_not_calibrated_probability"}


def review_gate_breakdown(conn):
    cols = _columns(conn, "artifacts")
    if "reason" not in cols:
        return {"available": False, "reason": "legacy_reason_column_missing"}
    domain = "domain" if "domain" in cols else "NULL"
    gates = Counter()
    for lane, reason, value, n in conn.execute(f"SELECT disposition,reason,{domain},COUNT(*) FROM artifacts WHERE {ACTIVE} GROUP BY disposition,reason,{domain}"):
        gates[(lane, gate_category(reason, lane, value))] += n
    result = {"available": True, "domain_fallback_available": "domain" in cols,
              "counts": [{"disposition": lane, "gate": gate, "artifacts": n} for (lane, gate), n in sorted(gates.items())],
              "workflow_errors": {"available": False, "reason": "workflow_schema_missing"},
              "automatic_approval_permitted": False}
    if "id" in cols and {"artifact_id", "work_state", "last_error"} <= _columns(conn, "artifact_workflow"):
        rows = conn.execute("""SELECT a.disposition,
            CASE WHEN w.artifact_id IS NULL THEN 'workflow_missing'
                 WHEN w.work_state IN ('blocked','dead_letter') AND length(trim(coalesce(w.last_error,'')))>0 THEN 'blocked_with_recorded_error'
                 WHEN w.work_state IN ('blocked','dead_letter') THEN 'blocked_without_recorded_error'
                 ELSE 'other_workflow_state' END AS condition, COUNT(*)
            FROM artifacts a LEFT JOIN artifact_workflow w ON w.artifact_id=a.id
            WHERE a.status='STAGED' AND a.disposition IN ('REVIEW_REQUIRED','QUARANTINE')
            GROUP BY a.disposition,condition ORDER BY a.disposition,condition""")
        result["workflow_errors"] = {"available": True, "counts": [
            {"disposition": lane, "condition": condition, "artifacts": n} for lane, condition, n in rows
        ], "basis": "independent recorded workflow condition; does not override protected gate"}
    return result


def extraction_coverage_breakdown(conn):
    if "metadata_json" not in _columns(conn, "artifacts"):
        return {"available": False, "reason": "legacy_column_missing"}
    counts = Counter()
    for lane, raw in conn.execute(f"SELECT disposition,metadata_json FROM artifacts WHERE {ACTIVE}"):
        try:
            metadata = json.loads(raw or "{}")
        except (ValueError, TypeError):
            metadata = {}
        receipt = metadata.get("extraction_coverage") if isinstance(metadata, dict) else None
        state = receipt.get("coverage") if isinstance(receipt, dict) and receipt.get("schema") == EXTRACTION_SCHEMA else None
        if not isinstance(state, str) or state not in COVERAGE_STATES:
            state = "unknown_legacy"
        counts[(lane, state)] += 1
    return {"available": True, "counts": [
        {"disposition": lane, "coverage": state, "artifacts": count}
        for (lane, state), count in sorted(counts.items())],
        "basis": "recorded extraction receipt; independent of review authorization"}
