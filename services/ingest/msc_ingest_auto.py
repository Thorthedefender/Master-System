from __future__ import annotations

from typing import Any

from msc_ingest_delivery import IngestDelivery, adapter_status
from msc_ingest_review import IngestReview
from msc_ingest_store import IngestStore


AUTO_ACTOR = "msc-auto-router"


def auto_resolve_job(store: IngestStore, job_id: str) -> dict[str, Any]:
    """Automatically complete deterministic ingest decisions.

    Only artifacts already classified as AUTO_STAGE are eligible here.
    Anything review-gated or quarantined remains untouched for owner review.
    """
    review = IngestReview(store, reconcile_existing=False)
    delivery = IngestDelivery(store)
    configured = {row["adapter_id"]: row for row in adapter_status() if row.get("configured")}

    job = store.get_job(job_id, include_artifacts=True)
    if not job:
        raise KeyError(job_id)

    approved: list[str] = []
    delivered: list[str] = []
    blocked: list[dict[str, str]] = []
    skipped: list[str] = []

    for raw in job.get("artifacts", []):
        artifact_id = str(raw["id"])
        artifact = review.get_artifact(artifact_id) or raw

        if artifact.get("status") != "STAGED":
            skipped.append(artifact_id)
            continue
        if artifact.get("disposition") != "AUTO_STAGE":
            skipped.append(artifact_id)
            continue

        decision = review.decide(
            artifact_id,
            action="approve",
            actor=AUTO_ACTOR,
            note="Automatic approval: deterministic classifier produced AUTO_STAGE.",
        )
        approved.append(artifact_id)

        envelope = next(
            (
                item
                for item in review.ready_for_promotion(limit=500)
                if item.get("artifact_id") == artifact_id
            ),
            None,
        )
        if not envelope:
            blocked.append({"artifact_id": artifact_id, "reason": "promotion_envelope_missing"})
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
        else:
            blocked.append({"artifact_id": artifact_id, "reason": str(result.get("error") or "delivery_failed")})

    store.reconcile_job(job_id)
    if approved:
        if blocked and delivered:
            handoff_status = "PARTIAL"
        elif blocked:
            handoff_status = "BLOCKED"
        elif len(delivered) == len(approved):
            handoff_status = "DELIVERED"
        else:
            handoff_status = "APPROVED_NOT_DELIVERED"
    else:
        handoff_status = "NO_AUTO_STAGE"

    handoff = {
        "status": handoff_status,
        "auto_approved_count": len(approved),
        "delivered_count": len(delivered),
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
            "delivered": delivered,
            "blocked": blocked,
            "skipped": skipped,
            "handoff": handoff,
            "policy": "AUTO_STAGE only; REVIEW_REQUIRED and QUARANTINE remain owner-gated",
        },
    )
    return {
        "job_id": job_id,
        "approved": approved,
        "delivered": delivered,
        "blocked": blocked,
        "skipped": skipped,
        "handoff": handoff,
    }
