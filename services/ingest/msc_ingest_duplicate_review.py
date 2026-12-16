"""Read-only duplicate review context, never a shared approval or evidence credit."""
import hashlib
import json

SCHEMA = "MSC-INGEST-DUPLICATE-REVIEW-1.0"
MAX_GROUP_MEMBERS = 100


def duplicate_review_context(conn, artifact_id):
    # Deliberately limited to neutral, same-job, byte-identical, undecided
    # occurrences. Never consolidate person-scoped or protected material.
    row = conn.execute("""
        SELECT id,job_id,sha256,size_bytes,media_type,artifact_type,reason,metadata_json
        FROM artifacts WHERE id=? AND status='STAGED' AND disposition='REVIEW_REQUIRED'
        AND proposed_route='review/neutral' AND domain='archive' AND person_ref IS NULL
        AND NOT EXISTS (SELECT 1 FROM artifact_people p WHERE p.artifact_id=artifacts.id)
        AND NOT EXISTS (SELECT 1 FROM artifact_decisions d WHERE d.artifact_id=artifacts.id)
        """, (artifact_id,)).fetchone()
    if row is None:
        return None
    def permitted(raw):
        try:
            metadata = json.loads(raw)
        except (ValueError, TypeError):
            return False
        if not isinstance(metadata, dict):
            return False
        trace = metadata.get("route_trace")
        package = metadata.get("package") or {}
        analysis = metadata.get("content_analysis") or {}
        return (isinstance(trace, dict) and trace.get("routing_status") == "neutral_unassigned"
                and trace.get("observed_domain_codes") == []
                and trace.get("format_condition") in {"not_verified", "signature_consistent"}
                and isinstance(package, dict) and not package
                and isinstance(analysis, dict) and not analysis.get("person_candidates")
                and analysis.get("status") in {"parsed", "profiled", "structure_profiled"}
                and not metadata.get("related_person_refs")
                and not metadata.get("owner_review"))
    if not permitted(row[7]):
        return None
    candidates = conn.execute("""
        SELECT id,metadata_json FROM artifacts
        WHERE job_id=? AND sha256=? AND size_bytes=? AND media_type=? AND artifact_type=? AND reason=?
        AND status='STAGED' AND disposition='REVIEW_REQUIRED'
        AND proposed_route='review/neutral' AND domain='archive' AND person_ref IS NULL
        AND NOT EXISTS (SELECT 1 FROM artifact_people p WHERE p.artifact_id=artifacts.id)
        AND NOT EXISTS (SELECT 1 FROM artifact_decisions d WHERE d.artifact_id=artifacts.id)
        ORDER BY id LIMIT ?
        """, (*tuple(row[1:7]), MAX_GROUP_MEMBERS + 1)).fetchall()
    if len(candidates) > MAX_GROUP_MEMBERS:
        return None  # no partial group presented as complete
    ids = [candidate[0] for candidate in candidates if permitted(candidate[1])]
    if artifact_id not in ids or len(ids) < 2:
        return None
    key = json.dumps(list(row[1:7]), separators=(",", ":"), ensure_ascii=True)
    return {"schema": SCHEMA, "group_id": "review:" + hashlib.sha256(key.encode()).hexdigest(),
            "member_artifact_ids": ids, "occurrence_count": len(ids),
            "same_job_only": True, "individual_decisions_required": True,
            "occurrence_receipts_preserved": True, "evidence_credit_changed": False}
