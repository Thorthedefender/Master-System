"""Read-only, versioned metrics for the staged ingest backlog."""
from collections import Counter

ACTIVE_DISPOSITIONS = ("REVIEW_REQUIRED", "QUARANTINE")
REASON_MARKERS = (
    ("calibration candidates are never auto-promoted", "protected_calibration"),
    ("calibration always requires review", "protected_calibration"),
    ("native domain intake is candidate-only and owner-reviewed", "protected_native_domain"),
    ("multimodal semantic extraction and identity attribution remain review-gated", "protected_multimodal"),
    ("MIME signature mismatch requires owner review".casefold(), "mime_signature_mismatch"),
    ("unknown source format requires owner review", "unknown_format"),
    ("conflicting routing evidence requires owner review", "routing_conflict"),
    ("unsupported destination requires owner review", "unsupported_destination"),
    ("classifier score below automatic staging threshold", "below_auto_stage_threshold"),
    ("person attribution unresolved", "unresolved_attribution"),
    ("manifest requested review", "explicit_review_request"),
    ("content analysis failure requires owner review", "content_analysis_failed"),
    ("neutral staging requires owner review", "neutral_staging_review"),
    ("untrusted manifest routing requires owner review", "untrusted_manifest_route"),
    ("no confident route marker", "unclassified"),
)


def classify_reason(reason, disposition=None):
    """Classify recorded reason clauses, not arbitrary substrings; never approve work."""
    clauses = {clause.strip().casefold() for clause in str(reason or "").split(";")}
    for marker, label in REASON_MARKERS:
        if marker in clauses:
            return label
    if disposition == "QUARANTINE" and "explicit ingest manifest domain" in clauses:
        return "unclassified"
    return "other_or_legacy"


def active_backlog(conn):
    """Return counts from one snapshot; caller owns the connection/transaction."""
    totals = {key: {"artifacts": 0, "distinct_jobs": 0} for key in ACTIVE_DISPOSITIONS}
    for disposition, count, jobs in conn.execute(
        """SELECT disposition, COUNT(*), COUNT(DISTINCT job_id) FROM artifacts
           WHERE status='STAGED' AND disposition IN ('REVIEW_REQUIRED','QUARANTINE')
           GROUP BY disposition"""
    ):
        totals[disposition] = {"artifacts": count, "distinct_jobs": jobs}
    count, jobs = conn.execute(
        """SELECT COUNT(*), COUNT(DISTINCT job_id) FROM artifacts
           WHERE status='STAGED' AND disposition IN ('REVIEW_REQUIRED','QUARANTINE')"""
    ).fetchone()
    return totals, {"artifacts": count, "distinct_jobs": jobs}


def active_reason_counts(conn):
    """Aggregate reason codes without exporting raw reason text or identifiers."""
    buckets = Counter()
    for disposition, reason, count in conn.execute(
        """SELECT disposition, reason, COUNT(*) FROM artifacts
           WHERE status='STAGED' AND disposition IN ('REVIEW_REQUIRED','QUARANTINE')
           GROUP BY disposition, reason"""
    ):
        buckets[(disposition, classify_reason(reason, disposition))] += count
    return [
        {"disposition": disposition, "category": category, "artifacts": count}
        for (disposition, category), count in sorted(buckets.items())
    ]


def active_queue_fields(conn):
    totals, combined = active_backlog(conn)
    return {
        "artifacts_active_review_required": totals["REVIEW_REQUIRED"]["artifacts"],
        "artifacts_active_quarantine": totals["QUARANTINE"]["artifacts"],
        "jobs_active_review_required": totals["REVIEW_REQUIRED"]["distinct_jobs"],
        "jobs_active_quarantine": totals["QUARANTINE"]["distinct_jobs"],
        "artifacts_active_review_or_quarantine": combined["artifacts"],
        "jobs_active_review_or_quarantine": combined["distinct_jobs"],
    }
