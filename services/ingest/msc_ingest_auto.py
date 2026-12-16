from __future__ import annotations

from typing import Any

from msc_ingest_delivery import IngestDelivery
from msc_ingest_review import IngestReview
from msc_ingest_store import IngestStore


AUTO_ACTOR = "msc-auto-router"


def auto_resolve_job(store: IngestStore, job_id: str) -> dict[str, Any]:
    """Automatically complete deterministic ingest decisions and retry auto handoff.

    STAGED/AUTO_STAGE artifacts are auto-approved. Artifacts that were previously
    approved by this same auto-router are also eligible for idempotent delivery
    retry. Human-approved artifacts are never silently adopted by the auto-router.
    Anything review-gated, quarantined, rejected, or superseded remains untouched.
    """
    review = IngestReview(store, reconcile_existing=False)
    delivery = IngestDelivery(store)
    configured = {
        row["adapter_id"]: row
        for row in delivery.adapter_status()
        if row.get("configured")
    }

    job = store.get_job(job_id, include_artifacts=True)
    if not job:
        raise KeyError(job_id)
    if job.get("status") in {"FAILED","PROCESSING"}:
        return {"job_id":job_id,"handoff_status":"SOURCE_NOT_READY","approved":[],"retried":[],"skipped":[]}

    approved: list[str] = []
    retried: list[str] = []
    eligible: list[str] = []
    delivered: list[str] = []
    in_progress: list[str] = []
    blocked: list[dict[str, str]] = []
    skipped: list[str] = []

    for raw in job.get("artifacts", []):
        artifact_id = str(raw["id"])
        artifact = review.get_artifact(artifact_id) or raw
        status = str(artifact.get("status") or "")
        disposition = str(artifact.get("disposition") or "")
        latest = artifact.get("latest_decision") or {}

        if status == "STAGED" and disposition == "AUTO_STAGE":
            try:
                review.decide(
                    artifact_id,
                    action="approve",
                    actor=AUTO_ACTOR,
                    expected_revision=artifact.get("review_revision"),
                    note="Automatic approval: deterministic classifier produced AUTO_STAGE.",
                )
            except ValueError as exc:
                if str(exc) not in {"stale_review_revision", "automatic review eligibility changed"}:
                    raise
                skipped.append(artifact_id)
                continue
            approved.append(artifact_id)
            eligible.append(artifact_id)
        elif (
            status == "APPROVED"
            and str(latest.get("action") or "").upper() == "APPROVE"
            and str(latest.get("actor") or "") == AUTO_ACTOR
        ):
            retried.append(artifact_id)
            eligible.append(artifact_id)
        else:
            skipped.append(artifact_id)
            continue

        envelope = review.promotion_for_artifact(artifact_id)
        if not envelope:
            blocked.append({"artifact_id": artifact_id, "reason": "promotion_envelope_missing"})
            continue

        if delivery.is_delivered(envelope):
            delivered.append(artifact_id)
            continue

        try:
            validation = delivery.validate(envelope)
        except Exception as exc:
            blocked.append({"artifact_id": artifact_id, "reason": f"validation_error:{exc}"})
            continue

        adapter = validation.get("adapter") or {}
        adapter_id = str(adapter.get("adapter_id") or "")
        if not validation.get("ok"):
            reason = "; ".join(str(x) for x in validation.get("problems") or []) or "adapter_not_ready"
            blocked.append({"artifact_id": artifact_id, "reason": reason})
            continue
        if adapter_id not in configured:
            blocked.append({"artifact_id": artifact_id, "reason": "adapter_not_configured"})
            continue

        result = delivery.dispatch(envelope)
        if result.get("ok"):
            delivered.append(artifact_id)
        elif result.get("deferred"):
            in_progress.append(artifact_id)
        else:
            blocked.append({"artifact_id": artifact_id, "reason": str(result.get("error") or "delivery_failed")})

    store.reconcile_job(job_id)
    if eligible:
        if blocked and (delivered or in_progress):
            handoff_status = "PARTIAL"
        elif blocked:
            handoff_status = "BLOCKED"
        elif in_progress:
            handoff_status = "IN_PROGRESS"
        elif len(delivered) == len(eligible):
            handoff_status = "DELIVERED"
        else:
            handoff_status = "APPROVED_NOT_DELIVERED"
    else:
        handoff_status = "NO_AUTO_STAGE"

    handoff = {
        "status": handoff_status,
        "auto_eligible_count": len(eligible),
        "auto_approved_count": len(approved),
        "auto_retry_count": len(retried),
        "delivered_count": len(delivered),
        "in_progress_count": len(in_progress),
        "blocked_count": len(blocked),
        "skipped_count": len(skipped),
        "blocked_examples": blocked[:100],
    }
    store.patch_job_summary(
        job_id,
        {"handoff": handoff},
    )
    store.event(
        job_id=job_id,
        event_type="JOB_AUTO_RESOLUTION_COMPLETED",
        detail={
            "approved": approved,
            "retried": retried,
            "eligible": eligible,
            "delivered": delivered,
            "in_progress": in_progress,
            "blocked": blocked,
            "skipped": skipped,
            "handoff": handoff,
            "policy": (
                "AUTO_STAGE plus prior approvals by msc-auto-router only; "
                "human approvals and REVIEW_REQUIRED/QUARANTINE remain owner-gated"
            ),
        },
    )
    return {
        "job_id": job_id,
        "approved": approved,
        "retried": retried,
        "eligible": eligible,
        "delivered": delivered,
        "in_progress": in_progress,
        "blocked": blocked,
        "skipped": skipped,
        "handoff": handoff,
    }
