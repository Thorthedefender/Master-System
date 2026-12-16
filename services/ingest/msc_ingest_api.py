from __future__ import annotations

import json
import shutil
import threading
from http import HTTPStatus
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

import msc_ingest_node as runtime
from msc_ingest_auto import AUTO_ACTOR, auto_resolve_job
from msc_ingest_content_analysis import analyze_content
from msc_ingest_delivery import IngestDelivery
from msc_ingest_people import routing_snapshot
from msc_ingest_package_repair import (
    inspect_learning_thor_split,
    repair_learning_thor_split,
)
from msc_ingest_review import IngestReview, routing_options
from msc_ingest_review_control import authorize_job
from msc_ingest_projection_retry import fingerprint
from msc_ingest_block_recovery import probe_dependency
from msc_ingest_recovery_control import authorize_action
import os
from msc_ingest_integrity import inspect_source, SourceIntegrityError
from msc_ingest_upload import (
    UploadError,
    UploadStorageInsufficient,
    UploadTooLarge,
    abort_folder_batch,
    finalize_folder_batch,
    receive_upload,
    receive_resumable_chunk,
    start_folder_batch,
)


# API module import must remain bounded. Historical job reconciliation is
# performed by the post-listen legacy bootstrap worker instead.
REVIEW = IngestReview(runtime.STORE, reconcile_existing=False)
DELIVERY = IngestDelivery(runtime.STORE)
_ADAPTER_RETRY_LOCK = threading.Lock()
_ADAPTER_RETRY_ACTIVE: set[str] = set()
_ADAPTER_RETRY_PENDING: set[str] = set()


def _reanalyze_artifact(artifact_id: str, *, queue_projection: bool = True) -> dict[str, Any]:
    artifact = REVIEW.get_artifact(str(artifact_id or "").strip())
    if not artifact:
        raise KeyError(artifact_id)
    if str(artifact.get("status") or "").upper() == "SUPERSEDED":
        raise ValueError("superseded artifacts are immutable")
    staged_raw = str(artifact.get("staged_path") or "").strip()
    try:
        if not staged_raw:
            raise SourceIntegrityError("staged_file_missing")
        staged_path = Path(staged_raw)
        inspect_source(staged_path,artifact.get("sha256"),expected_size=artifact.get("size_bytes"),root=runtime.STAGE_DIR)
    except SourceIntegrityError as exc:
        runtime.STORE.hold_source_integrity(artifact["id"],expected_sha256=artifact.get("sha256"),code=exc.code,expected_staged_path=artifact.get("staged_path"))
        raise

    metadata = (
        dict(artifact.get("metadata"))
        if isinstance(artifact.get("metadata"), dict)
        else {}
    )
    prior = (
        metadata.get("content_analysis")
        if isinstance(metadata.get("content_analysis"), dict)
        else {}
    )
    analysis = analyze_content(
        staged_path,
        relative_path=str(artifact.get("relative_path") or staged_path.name),
        media_type=str(artifact.get("media_type") or "application/octet-stream"),
    )
    # Verify again before accepting derived metadata.
    try:
        inspect_source(staged_path,artifact.get("sha256"),expected_size=artifact.get("size_bytes"),root=runtime.STAGE_DIR)
    except SourceIntegrityError as exc:
        runtime.STORE.hold_source_integrity(artifact["id"],expected_sha256=artifact.get("sha256"),code=exc.code,expected_staged_path=artifact.get("staged_path"))
        raise
    metadata["content_analysis"] = analysis
    updated = runtime.STORE.replace_artifact_metadata(
        artifact["id"],
        metadata,
        note="owner-requested deterministic staged-artifact reanalysis",
        queue_projection=queue_projection,
    )
    runtime.STORE.event(
        job_id=artifact.get("job_id"),
        artifact_id=artifact.get("id"),
        event_type="ARTIFACT_CONTENT_REANALYZED",
        detail={
            "prior_status": prior.get("status"),
            "status": analysis.get("status"),
            "parser": analysis.get("parser"),
            "review_candidate_text_extracted": bool(
                analysis.get("review_candidate_text_extracted")
            ),
            "sha256_verified": True,
        },
    )
    return updated


def _artifact_recycle_signature(artifact: dict[str, Any]) -> str:
    artifact_id = str(artifact.get("id") or "").strip()
    if not artifact_id:
        raise ValueError("artifact_id is required")
    return runtime.STORE.artifact_recycle_signature(artifact_id)


def _recycle_artifact(
    artifact_id: str,
    *,
    reason: str,
    max_recycles: int | None = None,
) -> dict[str, Any]:
    artifact = REVIEW.get_artifact(str(artifact_id or "").strip())
    if not artifact:
        raise KeyError(artifact_id)
    signature = _artifact_recycle_signature(artifact)
    workflow = runtime.STORE.request_artifact_recycle(
        artifact["id"],
        reason=reason,
        delta_hash=signature,
        max_recycles=max_recycles,
    )
    if not workflow.get("recycle_started"):
        return {
            "ok": True,
            "workflow": workflow,
            "artifact": artifact,
            "reanalyzed": False,
        }
    try:
        # Do not publish the Master handoff from the metadata write. The final
        # recycle state must be durable first; otherwise a fast projection can
        # verify the artifact and then be overwritten back to recycle_pending.
        _reanalyze_artifact(artifact["id"], queue_projection=False)
    except Exception as exc:
        runtime.STORE.transition_artifact_workflow(
            artifact["id"],
            stage="recycle_failed",
            work_state="blocked",
            reason="recycle pass could not reanalyze the staged source",
            error=str(exc),
        )
        raise

    updated = REVIEW.get_artifact(artifact["id"])
    post_analysis_signature = _artifact_recycle_signature(updated or artifact)
    workflow = runtime.STORE.transition_artifact_workflow(
        artifact["id"],
        stage="recycle_pending",
        work_state="active",
        reason="reanalysis completed; awaiting native projection verification",
        delta_hash=post_analysis_signature,
    )
    try:
        runtime.STORE.queue_projection_job(
            str((updated or artifact).get("job_id") or ""),
            reason="recycle reanalysis completed",
        )
    except Exception as exc:
        workflow = runtime.STORE.transition_artifact_workflow(
            artifact["id"],
            stage="recycle_handoff_failed",
            work_state="blocked",
            reason="reanalysis completed but Master handoff could not be queued",
            error=str(exc),
            delta_hash=post_analysis_signature,
        )
        raise
    return {
        "ok": True,
        "workflow": workflow,
        "artifact": updated,
        "reanalyzed": True,
    }


def _reanalyze_batch(
    *,
    job_id: str | None = None,
    limit: int = 1000,
) -> dict[str, Any]:
    requested_limit = int(limit)
    if requested_limit < 0:
        raise ValueError("limit must be zero or greater")
    remaining = requested_limit if requested_limit > 0 else None
    updated = []
    unchanged = []
    skipped = []
    errors = []
    attempted = 0
    jobs_scanned = 0
    inventory_complete = True

    def process_artifacts(items: list[dict[str, Any]]) -> None:
        nonlocal remaining, attempted
        for artifact in items:
            if remaining is not None and remaining <= 0:
                return
            if not isinstance(artifact, dict):
                continue
            artifact_id = str(artifact.get("id") or "").strip()
            if not artifact_id:
                continue
            attempted += 1
            if remaining is not None:
                remaining -= 1
            if str(artifact.get("status") or "").upper() == "SUPERSEDED":
                skipped.append(
                    {"artifact_id": artifact_id, "reason": "superseded"}
                )
                continue
            try:
                revised = _reanalyze_artifact(artifact_id)
                analysis = (
                    (revised.get("metadata") or {}).get("content_analysis")
                    if isinstance(revised.get("metadata"), dict)
                    else {}
                )
                item = {
                    "artifact_id": artifact_id,
                    "job_id": revised.get("job_id"),
                    "relative_path": revised.get("relative_path"),
                    "status": analysis.get("status")
                    if isinstance(analysis, dict) else None,
                    "review_candidate_text_extracted": bool(
                        isinstance(analysis, dict)
                        and analysis.get("review_candidate_text_extracted")
                    ),
                }
                if revised.get("metadata_changed", True):
                    updated.append(item)
                else:
                    unchanged.append(item)
            except Exception as exc:
                errors.append(
                    {
                        "artifact_id": artifact_id,
                        "relative_path": artifact.get("relative_path"),
                        "error": str(exc),
                    }
                )

    if job_id:
        job = runtime.STORE.get_job(str(job_id).strip(), include_artifacts=True)
        if not job:
            raise KeyError(job_id)
        jobs_scanned = 1
        artifacts = [
            item for item in (job.get("artifacts") or [])
            if isinstance(item, dict)
        ]
        process_artifacts(artifacts)
        inventory_complete = (
            requested_limit == 0 or attempted >= len(artifacts)
        )
    else:
        offset = 0
        seen_offsets: set[int] = set()
        while remaining is None or remaining > 0:
            if offset in seen_offsets:
                inventory_complete = False
                errors.append({
                    "error": "job_inventory_pagination_stalled",
                    "offset": offset,
                })
                break
            seen_offsets.add(offset)
            page = runtime.STORE.job_inventory(limit=500, offset=offset)
            jobs = [
                row for row in (page.get("jobs") or [])
                if isinstance(row, dict)
            ]
            if not jobs:
                inventory_complete = bool(page.get("complete"))
                if not inventory_complete:
                    errors.append({
                        "error": "job_inventory_incomplete",
                        "offset": offset,
                    })
                break
            for row in jobs:
                if remaining is not None and remaining <= 0:
                    inventory_complete = False
                    break
                detail = runtime.STORE.get_job(
                    str(row.get("id") or ""),
                    include_artifacts=True,
                )
                if not isinstance(detail, dict):
                    errors.append({
                        "job_id": row.get("id"),
                        "error": "job_unavailable_for_reanalysis",
                    })
                    continue
                jobs_scanned += 1
                process_artifacts([
                    item for item in (detail.get("artifacts") or [])
                    if isinstance(item, dict)
                ])
            if remaining is not None and remaining <= 0:
                inventory_complete = False
                break
            next_offset = page.get("next_offset")
            if next_offset is None:
                inventory_complete = bool(page.get("complete", True))
                break
            try:
                next_offset = int(next_offset)
            except (TypeError, ValueError):
                inventory_complete = False
                errors.append({
                    "error": "invalid_job_inventory_next_offset",
                    "next_offset": next_offset,
                })
                break
            if next_offset <= offset:
                inventory_complete = False
                errors.append({
                    "error": "job_inventory_pagination_stalled",
                    "offset": offset,
                    "next_offset": next_offset,
                })
                break
            offset = next_offset

    return {
        "ok": not bool(errors),
        "schema": "MSC-INGEST-REANALYZE-1.0",
        "job_id": str(job_id).strip() if job_id else None,
        "requested_limit": requested_limit,
        "unbounded": requested_limit == 0,
        "jobs_scanned": jobs_scanned,
        "inventory_complete": inventory_complete,
        "attempted": attempted,
        "updated": updated,
        "updated_count": len(updated),
        "unchanged": unchanged,
        "unchanged_count": len(unchanged),
        "skipped": skipped,
        "errors": errors,
        "authoritative_semantic_promotion_performed": False,
    }


def _promotion_envelope(artifact_id: str) -> Optional[dict[str, Any]]:
    return REVIEW.promotion_for_artifact(artifact_id)


def _automatic_handoff_after_approval(
    envelope: dict[str, Any] | None,
) -> dict[str, Any]:
    """Attempt an already-authorized external handoff without blocking approval."""
    if not isinstance(envelope, dict):
        return {
            "automatic": True,
            "attempted": False,
            "state": "NOT_READY",
            "ok": False,
        }
    artifact_id = str(envelope.get("artifact_id") or "").strip()
    workflow = (
        runtime.STORE.workflow_for_artifact(artifact_id)
        if artifact_id
        else None
    )
    if workflow and str(workflow.get("work_state") or "") not in {
        "active", "completed"
    }:
        return {
            "automatic": True,
            "attempted": False,
            "state": "WORKFLOW_STOPPED",
            "ok": False,
            "workflow_stage": workflow.get("stage"),
            "workflow_state": workflow.get("work_state"),
        }
    try:
        spec = DELIVERY.select_adapter(envelope)
    except ValueError as exc:
        return {
            "automatic": True,
            "attempted": False,
            "state": "NO_ADAPTER",
            "ok": False,
            "error": str(exc),
        }

    status = next(
        (
            item for item in DELIVERY.adapter_status()
            if item.get("adapter_id") == spec.adapter_id
        ),
        None,
    )
    if not status or not status.get("configured"):
        return {
            "automatic": True,
            "attempted": False,
            "state": "WAITING_FOR_ADAPTER",
            "ok": False,
            "adapter_id": spec.adapter_id,
        }

    result = DELIVERY.dispatch(envelope)
    if result.get("ok"):
        state = "DELIVERED"
    elif result.get("deferred"):
        state = "IN_PROGRESS"
    else:
        state = "FAILED"
    return {
        "automatic": True,
        "attempted": True,
        "state": state,
        "adapter_id": spec.adapter_id,
        **result,
    }


def _promotion_pages(
    *,
    page_size: int = 250,
    scan_limit: int = 10000,
):
    page_size = max(1, min(int(page_size), 500))
    scan_limit = max(page_size, int(scan_limit))
    offset = 0
    scanned = 0
    while scanned < scan_limit:
        requested = min(page_size, scan_limit - scanned)
        batch = REVIEW.ready_for_promotion(limit=requested, offset=offset)
        if not batch:
            break
        for envelope in batch:
            yield envelope
        count = len(batch)
        scanned += count
        offset += count
        if count < requested:
            break


def _ready_rows(limit: int = 100) -> list[dict[str, Any]]:
    # Owner-facing acceptance asks for up to 10k ready handoffs. Promotion
    # storage is paged at 500 rows internally so old delivered approvals do
    # not cap or hide newer undelivered work.
    target = max(1, min(int(limit), 10000))
    scan_limit = min(100000, max(10000, target * 20))
    statuses = {x["adapter_id"]: x for x in DELIVERY.adapter_status()}
    rows: list[dict[str, Any]] = []
    for envelope in _promotion_pages(scan_limit=scan_limit):
        if DELIVERY.is_delivered(envelope):
            continue
        row = dict(envelope)
        try:
            spec = DELIVERY.select_adapter(envelope)
            configured = bool(statuses.get(spec.adapter_id, {}).get("configured"))
            row["adapter"] = {
                "adapter_id": spec.adapter_id,
                "title": spec.title,
                "configured": configured,
            }
        except ValueError as exc:
            row["adapter"] = {
                "adapter_id": None,
                "title": "No optional external adapter",
                "configured": False,
                "error": str(exc),
            }
        rows.append(row)
        if len(rows) >= target:
            break
    return rows


def _retry_ready_handoffs_for_adapter(adapter_id: str) -> dict[str, Any]:
    adapter_id = str(adapter_id or "").strip().lower()
    summary: dict[str, Any] = {
        "adapter_id": adapter_id,
        "scanned": 0,
        "eligible": 0,
        "delivered": 0,
        "deferred": 0,
        "failed": 0,
        "errors": [],
    }
    status = next(
        (
            row for row in DELIVERY.adapter_status()
            if row.get("adapter_id") == adapter_id
        ),
        None,
    )
    if not status or not status.get("configured"):
        summary["skipped"] = "adapter_not_configured"
        return summary

    touched_auto_jobs: set[str] = set()
    # A configuration change is a one-shot bounded wake-up, not a scanner loop.
    # Cover large historical ingests while retaining a hard upper bound.
    for envelope in _promotion_pages(page_size=500, scan_limit=100000):
        summary["scanned"] += 1
        if DELIVERY.is_delivered(envelope):
            continue
        try:
            spec = DELIVERY.select_adapter(envelope)
        except ValueError:
            continue
        if spec.adapter_id != adapter_id:
            continue

        summary["eligible"] += 1
        result = DELIVERY.dispatch(envelope)
        if result.get("ok"):
            summary["delivered"] += 1
            approval = envelope.get("approval") or {}
            if str(approval.get("actor") or "") == AUTO_ACTOR:
                job_id = str(envelope.get("job_id") or "").strip()
                if job_id:
                    touched_auto_jobs.add(job_id)
        elif result.get("deferred"):
            summary["deferred"] += 1
        else:
            summary["failed"] += 1
            if len(summary["errors"]) < 100:
                summary["errors"].append({
                    "artifact_id": envelope.get("artifact_id"),
                    "error": str(result.get("error") or "delivery_failed"),
                })

    refreshed = 0
    for job_id in sorted(touched_auto_jobs):
        try:
            auto_resolve_job(runtime.STORE, job_id)
            refreshed += 1
        except Exception as exc:
            if len(summary["errors"]) < 100:
                summary["errors"].append({
                    "job_id": job_id,
                    "error": f"handoff_summary_refresh_failed:{exc}",
                })
    summary["handoff_summaries_refreshed"] = refreshed

    runtime.STORE.event(
        job_id=None,
        event_type="ADAPTER_HANDOFF_RETRY_COMPLETED",
        detail=summary,
    )
    return summary


def _schedule_adapter_handoff_retry(item: dict[str, Any]) -> bool:
    adapter_id = str(item.get("adapter_id") or "").strip().lower()
    if not adapter_id or not item.get("configured") or not item.get("enabled"):
        return False

    with _ADAPTER_RETRY_LOCK:
        if adapter_id in _ADAPTER_RETRY_ACTIVE:
            _ADAPTER_RETRY_PENDING.add(adapter_id)
            runtime.STORE.event(
                job_id=None,
                event_type="ADAPTER_HANDOFF_RETRY_COALESCED",
                detail={"adapter_id": adapter_id},
            )
            return True
        _ADAPTER_RETRY_ACTIVE.add(adapter_id)

    runtime.STORE.event(
        job_id=None,
        event_type="ADAPTER_HANDOFF_RETRY_SCHEDULED",
        detail={"adapter_id": adapter_id},
    )

    def worker() -> None:
        try:
            while True:
                try:
                    _retry_ready_handoffs_for_adapter(adapter_id)
                except Exception as exc:
                    runtime.STORE.event(
                        job_id=None,
                        event_type="ADAPTER_HANDOFF_RETRY_FAILED",
                        detail={"adapter_id": adapter_id, "error": str(exc)},
                    )
                with _ADAPTER_RETRY_LOCK:
                    if adapter_id in _ADAPTER_RETRY_PENDING:
                        _ADAPTER_RETRY_PENDING.discard(adapter_id)
                        continue
                    _ADAPTER_RETRY_ACTIVE.discard(adapter_id)
                    break
        finally:
            with _ADAPTER_RETRY_LOCK:
                _ADAPTER_RETRY_PENDING.discard(adapter_id)
                _ADAPTER_RETRY_ACTIVE.discard(adapter_id)

    threading.Thread(
        target=worker,
        name=f"msc-adapter-retry-{adapter_id}"[:64],
        daemon=True,
    ).start()
    return True


class Handler(runtime.Handler):
    """v0.4 upload + review + routing inventory + receipt-driven handoff API."""

    server_version = "MSCIngest/0.4"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        parts = [p for p in path.split("/") if p]

        if path == "/health":
            # Docker/Compose liveness must remain constant-time and must not
            # depend on queue size, projection backlog, or adapter registry
            # scans. Operational diagnostics live on /api/health.
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "service": "msc-ingest-node",
                    "version": "0.4.0",
                    "liveness": True,
                },
            )
            return

        if path == "/api/health":
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "service": "msc-ingest-node",
                    "version": "0.4.0",
                    "drop_dir": str(runtime.DROP_DIR),
                    "data_dir": str(runtime.DATA_DIR),
                    "queue": runtime.STORE.queue_counts(),
                    "adapters": DELIVERY.adapter_status(),
                    "upload_enabled": True,
                    "decryption": {
                        "protocols": runtime.ingest_limits().get("decryption_protocols", []),
                        "secret_storage": "memory-only",
                        "loaded_secret_count": runtime.DECRYPTION_SECRETS.inventory()["count"],
                    },
                    "authoritative_writes": False,
                },
            )
            return

        if path in {"/api/ingest/handoff/evidence","/api/ingest/handoff/export"}:
            try:
                allowed={"job_id","after","limit"} if path.endswith("/evidence") else {"job_id"}
                if set(query)-allowed or any(len(x)!=1 for x in query.values()):
                    raise ValueError("invalid_query")
                job_id=query.get("job_id",[""])[0]
                authorize_job(self.headers.get("Authorization"),job_id)
                if path.endswith("/export"):
                    result=DELIVERY.handoff_export(job_id)
                else:
                    result=DELIVERY.receipt_page(job_id,after=query.get("after",[""])[0],limit=int(query.get("limit",["100"])[0]))
                self._send(HTTPStatus.OK,{"ok":True,**result})
            except PermissionError:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":"not_authorized"})
            except (ValueError,TypeError):
                self._send(HTTPStatus.BAD_REQUEST,{"ok":False,"error":"invalid_evidence_query"})
            return

        if path == "/api/ingest/handoff/stopped":
            try:
                if set(query)-{"job_id","state","reason","limit","after","eligibility"} or any(len(x)!=1 for x in query.values()):
                    raise ValueError("invalid_query")
                job_id=query.get("job_id",[""])[0]
                authorize_job(self.headers.get("Authorization"),job_id)
                filters={k:query[k][0] for k in ("state","reason","after","eligibility") if k in query}
                result=DELIVERY.stopped_queue(job_id,limit=int(query.get("limit",["50"])[0]),**filters)
                self._send(HTTPStatus.OK,{"ok":True,**result})
            except PermissionError:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":"not_authorized"})
            except (ValueError,TypeError,KeyError):
                self._send(HTTPStatus.BAD_REQUEST,{"ok":False,"error":"invalid_handoff_query"})
            return

        if path == "/api/ingest/handoff/census":
            try:
                job_id=query.get("job_id",[""])[0]
                authorize_job(self.headers.get("Authorization"),job_id)
                self._send(HTTPStatus.OK,{"ok":True,**DELIVERY.handoff_census(job_id)})
            except PermissionError:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":"not_authorized"})
            return

        if path == "/api/ingest/recovery/telemetry":
            try:
                job_id=query.get("job_id",[""])[0]
                authorize_job(self.headers.get("Authorization"),job_id)
                self._send(HTTPStatus.OK,{"ok":True,**runtime.STORE.recovery_telemetry(job_id)})
            except PermissionError:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":"not_authorized"})
            return

        if path == "/api/ingest/projection-retry/dead-letters":
            try:
                job_id=query.get("job_id",[""])[0]
                authorize_job(self.headers.get("Authorization"),job_id)
                result=runtime.STORE.projection_dead_letters(job_id,limit=int(query.get("limit",["50"])[0]),
                    before_generation=int(query["before_generation"][0]) if "before_generation" in query else None)
                self._send(HTTPStatus.OK,{"ok":True,**result})
            except PermissionError:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":"not_authorized"})
            except (ValueError,TypeError,KeyError):
                self._send(HTTPStatus.BAD_REQUEST,{"ok":False,"error":"invalid_dead_letter_query"})
            return

        if path in {"/api/ingest/blocked-inventory","/api/ingest/dependency-probe"}:
            try:
                job_id=query.get("job_id",[""])[0]
                authorize_job(self.headers.get("Authorization"),job_id)
                if path.endswith("dependency-probe"):
                    # Never accept a client-supplied URL or credential.
                    result=probe_dependency(runtime.MASTER_CALLBACK_URL,token=runtime.MASTER_CALLBACK_TOKEN)
                else:
                    result=runtime.STORE.blocked_inventory(job_id,limit=int(query.get("limit",["100"])[0]),
                        after_id=query.get("after_id",[""])[0],overdue_seconds=int(query.get("overdue_seconds",["86400"])[0]))
                self._send(HTTPStatus.OK,{"ok":True,"result":result})
            except PermissionError as exc:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":str(exc)})
            except (ValueError,TypeError) as exc:
                self._send(HTTPStatus.BAD_REQUEST,{"ok":False,"error":str(exc)})
            return

        if path == "/api/ingest/review-queue/export":
            try:
                if set(query) != {"job_id"} or len(query["job_id"]) != 1:
                    raise ValueError("one job_id required")
                job_id = query["job_id"][0]
                authorize_job(self.headers.get("Authorization"),job_id)
                self._send(HTTPStatus.OK,{"ok":True,**REVIEW.export_review_queue(job_id)})
            except PermissionError as exc:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":str(exc)})
            except (ValueError,TypeError) as exc:
                self._send(HTTPStatus.BAD_REQUEST,{"ok":False,"error":str(exc)})
            return

        if path == "/api/ingest/review-queue":
            try:
                job_id = query.get("job_id", [""])[0]
                authorize_job(self.headers.get("Authorization"), job_id)
                allowed = {"job_id","limit","cursor","detail","status","domain","reason","min_age_seconds","max_age_seconds","q","sort"}
                if set(query) - allowed or any(len(values) != 1 for values in query.values()):
                    raise ValueError("unknown or repeated review query parameter")
                filters = {key: values[0] for key,values in query.items()
                           if key in {"status","domain","reason","min_age_seconds","max_age_seconds","q","sort"}}
                for key in ("min_age_seconds","max_age_seconds"):
                    if key in filters:
                        filters[key] = int(filters[key])
                detail = query.get("detail",["false"])[0]
                if detail not in {"true","false"}:
                    raise ValueError("invalid detail option")
                result = REVIEW.review_queue(job_id, limit=int(query.get("limit", ["50"])[0]),
                                             cursor=query.get("cursor", [None])[0],filters=filters,detail=detail=="true")
                self._send(HTTPStatus.OK, {"ok": True, **result})
            except PermissionError as exc:
                self._send(HTTPStatus.FORBIDDEN, {"ok": False, "error": str(exc)})
            except (ValueError, TypeError) as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/ingest/routing-options":
            destinations = list(routing_options())
            for adapter in DELIVERY.adapter_status():
                if not isinstance(adapter, dict) or not adapter.get("enabled"):
                    continue
                prefixes = adapter.get("route_prefixes")
                if not isinstance(prefixes, list):
                    continue
                system_prefix = next(
                    (
                        str(prefix or "").strip().strip("/")
                        for prefix in prefixes
                        if str(prefix or "").strip().strip("/").startswith("system/")
                    ),
                    "",
                )
                if not system_prefix:
                    continue
                destinations.append(
                    {
                        "destination": "system:" + str(adapter.get("adapter_id") or ""),
                        "label": "System · " + str(
                            adapter.get("title") or adapter.get("adapter_id") or "engine"
                        ),
                        "person_scoped": False,
                        "system_adapter": True,
                        "route_prefix": system_prefix,
                        "configured": bool(adapter.get("configured")),
                    }
                )
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "schema": "MSC-INGEST-ROUTING-OPTIONS-1.1",
                    "destinations": destinations,
                    "policy": {
                        "owner_selects_destination_not_route_string": True,
                        "original_classification_preserved": True,
                        "activated_system_routes_are_explicit": True,
                    },
                },
            )
            return

        if path.startswith("/api/ingest/jobs/"):
            job_id = path.rsplit("/", 1)[-1]
            job = runtime.STORE.get_job(job_id)
            if not job:
                self._send(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "job_not_found"},
                )
                return
            self._send(
                HTTPStatus.OK,
                {"ok": True, "job": REVIEW.enrich_job(job)},
            )
            return

        if path == "/api/ingest/decryption":
            source = query.get("source", [None])[0]
            try:
                if source:
                    status = runtime.DECRYPTION_SECRETS.status(source)
                    preflight = runtime.preflight_drop(source)
                    self._send(HTTPStatus.OK, {
                        "ok": True,
                        "schema": "MSC-INGEST-DECRYPTION-1.0",
                        "secret": status,
                        "preflight": preflight["sources"][0] if preflight.get("sources") else None,
                        "policy": runtime.DECRYPTION_SECRETS.inventory()["policy"],
                    })
                else:
                    self._send(HTTPStatus.OK, {
                        "ok": True,
                        "schema": "MSC-INGEST-DECRYPTION-1.0",
                        **runtime.DECRYPTION_SECRETS.inventory(),
                    })
            except FileNotFoundError:
                self._send(HTTPStatus.NOT_FOUND, {"ok": False, "error": "source_not_found"})
            except ValueError as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_decryption_source", "detail": str(exc)})
            return

        if path == "/api/ingest/inventory":
            try:
                limit = int(query.get("limit", ["5000"])[0])
                offset = int(query.get("offset", ["0"])[0])
                inventory = runtime.STORE.artifact_inventory(
                    limit=limit,
                    offset=offset,
                )
                self._send(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "schema": "MSC-INGEST-ARTIFACT-INVENTORY-1.0",
                        **inventory,
                    },
                )
            except (TypeError, ValueError) as exc:
                self._send(
                    HTTPStatus.BAD_REQUEST,
                    {
                        "ok": False,
                        "error": "invalid_inventory_request",
                        "detail": str(exc),
                    },
                )
            return

        if path == "/api/ingest/people":
            try:
                limit = int(query.get("limit", ["100"])[0])
                offset = int(query.get("offset", ["0"])[0])
                raw_person = query.get("person_ref", [None])[0]
                person_ref = (
                    None
                    if raw_person is None
                    else str(raw_person)
                )
                snapshot = routing_snapshot(
                    runtime.STORE,
                    limit=limit,
                    offset=offset,
                    person_ref=person_ref,
                )
            except (TypeError, ValueError) as exc:
                self._send(
                    HTTPStatus.BAD_REQUEST,
                    {
                        "ok": False,
                        "error": "invalid_people_routing_request",
                        "detail": str(exc),
                    },
                )
                return
            self._send(HTTPStatus.OK, snapshot)
            return

        if path == "/api/ingest/adapters":
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "mode": "HTTP_HANDOFF_ONLY",
                    "authoritative_writes": False,
                    "adapters": DELIVERY.adapter_status(),
                },
            )
            return

        if path == "/api/ingest/package-repairs/learning-thor":
            try:
                self._send(
                    HTTPStatus.OK,
                    inspect_learning_thor_split(runtime),
                )
            except ValueError as exc:
                self._send(
                    HTTPStatus.CONFLICT,
                    {
                        "ok": False,
                        "error": "learning_thor_split_package_not_repairable",
                        "detail": str(exc),
                    },
                )
            return

        if path == "/api/ingest/ready":
            try:
                limit = int(query.get("limit", ["100"])[0])
            except ValueError:
                limit = 100
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "mode": "HANDOFF_ONLY",
                    "authoritative_writes": False,
                    "envelopes": _ready_rows(limit=limit),
                },
            )
            return

        if path == "/api/ingest/deliveries":
            artifact_id = query.get("artifact_id", [None])[0]
            try:
                limit = int(query.get("limit", ["100"])[0])
            except ValueError:
                limit = 100
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "deliveries": DELIVERY.list_attempts(artifact_id=artifact_id, limit=limit),
                },
            )
            return

        if len(parts) == 4 and parts[:3] == ["api", "ingest", "promotions"]:
            envelope = _promotion_envelope(parts[3])
            if not envelope:
                self._send(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "approved_promotion_not_found"},
                )
                return
            self._send(HTTPStatus.OK, {"ok": True, "promotion": envelope})
            return

        if (
            len(parts) == 5
            and parts[:3] == ["api", "ingest", "artifacts"]
            and parts[4] == "preview"
        ):
            artifact = REVIEW.get_artifact(parts[3])
            if not artifact:
                self._send(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "artifact_not_found"},
                )
                return
            media_type = str(artifact.get("media_type") or "")
            if not media_type.startswith("image/"):
                self._send(
                    HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
                    {"ok": False, "error": "preview_not_supported_for_media_type"},
                )
                return
            staged_path = artifact.get("staged_path")
            if not staged_path:
                self._send(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "staged_artifact_not_available"},
                )
                return
            try:
                stage_root = runtime.STAGE_DIR.resolve()
                preview_path = Path(str(staged_path)).resolve()
                preview_path.relative_to(stage_root)
            except (OSError, ValueError):
                self._send(
                    HTTPStatus.FORBIDDEN,
                    {"ok": False, "error": "unsafe_preview_path"},
                )
                return
            if not preview_path.is_file():
                self._send(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "staged_artifact_not_available"},
                )
                return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", media_type)
            self.send_header("Content-Length", str(preview_path.stat().st_size))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Disposition", "inline")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            with preview_path.open("rb") as source:
                shutil.copyfileobj(source, self.wfile, length=1024 * 1024)
            return

        if len(parts) == 4 and parts[:3] == ["api", "ingest", "artifacts"]:
            artifact = REVIEW.get_artifact(parts[3])
            if not artifact:
                self._send(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "artifact_not_found"},
                )
                return
            self._send(HTTPStatus.OK, {"ok": True, "artifact": artifact})
            return

        if (
            len(parts) == 5
            and parts[:3] == ["api", "ingest", "artifacts"]
            and parts[4] == "decisions"
        ):
            artifact = REVIEW.get_artifact(parts[3])
            if not artifact:
                self._send(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "artifact_not_found"},
                )
                return
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "artifact_id": parts[3],
                    "decisions": REVIEW.list_decisions(parts[3]),
                },
            )
            return

        super().do_GET()

    def _review_decision(self, artifact_id: str, action: str, body: dict[str, Any]) -> None:
        try:
            destination = str(body.get("destination") or "").strip().lower()
            actor = str(body.get("actor", "control-center")).strip()
            if actor in {AUTO_ACTOR, "owner-batch-review", "owner-scoped-review"}:
                raise ValueError("reserved review actor")
            review_controls = {"expected_revision": body.get("expected_revision"),
                               "idempotency_key": body.get("idempotency_key")}
            if action == "reroute" and destination:
                decision = REVIEW.decide_destination(
                    artifact_id,
                    destination=destination,
                    person_ref=body.get("person_ref"),
                    actor=actor,
                    note=str(body.get("note", "")),
                    **review_controls,
                )
            else:
                decision = REVIEW.decide(
                    artifact_id,
                    action=action,
                    route=body.get("route"),
                    person_ref=body.get("person_ref"),
                    actor=actor,
                    note=str(body.get("note", "")),
                    **review_controls,
                )
        except KeyError:
            self._send(
                HTTPStatus.NOT_FOUND,
                {"ok": False, "error": "artifact_not_found"},
            )
            return
        except ValueError as exc:
            self._send(
                HTTPStatus.CONFLICT,
                {"ok": False, "error": "review_decision_rejected", "detail": str(exc)},
            )
            return

        promotion = _promotion_envelope(artifact_id)
        handoff = (
            _automatic_handoff_after_approval(promotion)
            if action == "approve" and not decision.get("idempotent_replay")
            else None
        )
        self._send(
            HTTPStatus.OK,
            {
                "ok": True,
                "decision": decision,
                "artifact": REVIEW.get_artifact(artifact_id),
                "promotion": promotion,
                "handoff": handoff,
            },
        )

    def _artifact_review_update(
        self,
        artifact_id: str,
        body: dict[str, Any],
    ) -> None:
        try:
            artifact = REVIEW.get_artifact(artifact_id)
            if not artifact:
                raise KeyError(artifact_id)
            actor = str(body.get("actor") or "control-center").strip()
            if actor in {AUTO_ACTOR, "owner-batch-review", "owner-scoped-review"}:
                raise ValueError("reserved review actor")
            note = str(body.get("note") or "owner corrected ingest review metadata")
            destination = str(body.get("destination") or "").strip().lower()
            person_ref = body.get("person_ref")
            if destination:
                if destination.startswith("system:"):
                    adapter_id = destination.split(":", 1)[1].strip()
                    adapter = next(
                        (
                            item
                            for item in DELIVERY.adapter_status()
                            if str(item.get("adapter_id") or "") == adapter_id
                            and bool(item.get("enabled"))
                        ),
                        None,
                    )
                    if not adapter:
                        raise ValueError("selected system adapter is unavailable")
                    route = next(
                        (
                            str(prefix or "").strip().strip("/")
                            for prefix in (adapter.get("route_prefixes") or [])
                            if str(prefix or "").strip().strip("/").startswith("system/")
                        ),
                        "",
                    )
                    if not route:
                        raise ValueError("selected system adapter has no explicit system route")
                    REVIEW.decide(
                        artifact_id,
                        action="REROUTE",
                        route=route,
                        person_ref=None,
                        actor=actor,
                        note=note,
                    )
                else:
                    REVIEW.decide_destination(
                        artifact_id,
                        destination=destination,
                        person_ref=person_ref,
                        actor=actor,
                        note=note,
                    )

            artifact_type = str(body.get("artifact_type") or "").strip()
            if artifact_type:
                if len(artifact_type) > 120:
                    raise ValueError("artifact type is too long")
                if not all(
                    ch.isalnum() or ch in {"_", "-", ".", "/"}
                    for ch in artifact_type
                ):
                    raise ValueError(
                        "artifact type may contain letters, numbers, _, -, ., and /"
                    )
                current = REVIEW.get_artifact(artifact_id) or artifact
                metadata = (
                    dict(current.get("metadata"))
                    if isinstance(current.get("metadata"), dict)
                    else {}
                )
                owner_review = (
                    dict(metadata.get("owner_review"))
                    if isinstance(metadata.get("owner_review"), dict)
                    else {}
                )
                owner_review["artifact_type_override"] = artifact_type
                owner_review["artifact_type_override_actor"] = actor
                owner_review["artifact_type_override_note"] = note
                metadata["owner_review"] = owner_review
                runtime.STORE.replace_artifact_metadata(
                    artifact_id,
                    metadata,
                    note="owner corrected artifact type",
                )

            if "source_project" in body:
                current = REVIEW.get_artifact(artifact_id) or artifact
                runtime.STORE.update_job_project(
                    str(current.get("job_id") or ""),
                    body.get("source_project"),
                    note=note,
                )

            reanalyzed = False
            if bool(body.get("reanalyze")):
                _reanalyze_artifact(artifact_id)
                reanalyzed = True

            approval = None
            handoff = None
            if bool(body.get("approve")):
                approval = REVIEW.decide(
                    artifact_id,
                    action="APPROVE",
                    person_ref=person_ref,
                    actor=actor,
                    note=note,
                )
                promotion = _promotion_envelope(artifact_id)
                handoff = _automatic_handoff_after_approval(promotion)
            else:
                promotion = _promotion_envelope(artifact_id)

            updated = REVIEW.get_artifact(artifact_id)
            job = runtime.STORE.get_job(
                str((updated or artifact).get("job_id") or ""),
                include_artifacts=True,
            )
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "artifact": updated,
                    "job": job,
                    "reanalyzed": reanalyzed,
                    "approval": approval,
                    "promotion": promotion,
                    "handoff": handoff,
                    "workflow": runtime.STORE.workflow_for_artifact(artifact_id),
                },
            )
        except KeyError:
            self._send(
                HTTPStatus.NOT_FOUND,
                {"ok": False, "error": "artifact_not_found"},
            )
        except (TypeError, ValueError) as exc:
            self._send(
                HTTPStatus.CONFLICT,
                {
                    "ok": False,
                    "error": "artifact_review_update_rejected",
                    "detail": str(exc),
                },
            )
        except Exception as exc:
            self._send(
                HTTPStatus.UNPROCESSABLE_ENTITY,
                {
                    "ok": False,
                    "error": "artifact_review_update_failed",
                    "detail": str(exc),
                },
            )

    def _artifact_people(self, artifact_id: str, body: dict[str, Any]) -> None:
        people = body.get("people")
        if not isinstance(people, list):
            self._send(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "people must be a list"},
            )
            return
        try:
            updated = runtime.STORE.replace_artifact_people(
                artifact_id,
                people,
                actor=str(body.get("actor") or "control-center"),
                note=str(body.get("note") or ""),
            )
        except KeyError:
            self._send(
                HTTPStatus.NOT_FOUND,
                {"ok": False, "error": "artifact_not_found"},
            )
            return
        except (TypeError, ValueError) as exc:
            self._send(
                HTTPStatus.CONFLICT,
                {"ok": False, "error": "artifact_people_rejected", "detail": str(exc)},
            )
            return
        artifact = REVIEW.get_artifact(artifact_id)
        promotion = _promotion_envelope(artifact_id)
        workflow = runtime.STORE.workflow_for_artifact(artifact_id)
        handoff = None
        if (
            artifact
            and str(artifact.get("status") or "").upper() == "APPROVED"
        ):
            if (
                promotion is None
                and workflow
                and str(workflow.get("work_state") or "")
                not in {"active", "completed"}
            ):
                handoff = {
                    "automatic": True,
                    "attempted": False,
                    "state": "WORKFLOW_STOPPED",
                    "ok": False,
                    "workflow_stage": workflow.get("stage"),
                    "workflow_state": workflow.get("work_state"),
                }
            else:
                handoff = _automatic_handoff_after_approval(promotion)
        self._send(
            HTTPStatus.OK,
            {
                "ok": True,
                "people": updated,
                "artifact": artifact,
                "promotion": promotion,
                "handoff": handoff,
                "workflow": workflow,
            },
        )

    def _promotion_action(self, artifact_id: str, action: str) -> None:
        envelope = _promotion_envelope(artifact_id)
        if not envelope:
            self._send(
                HTTPStatus.CONFLICT,
                {"ok": False, "error": "artifact_is_not_approved_for_promotion"},
            )
            return

        result = DELIVERY.validate(envelope) if action == "validate" else DELIVERY.dispatch(envelope)
        if (
            action != "validate"
            and result.get("ok")
            and str((envelope.get("approval") or {}).get("actor") or "") == AUTO_ACTOR
        ):
            try:
                result["job_auto_resolution"] = auto_resolve_job(
                    runtime.STORE,
                    str(envelope.get("job_id") or ""),
                )
            except Exception as exc:
                runtime.STORE.event(
                    job_id=envelope.get("job_id"),
                    artifact_id=envelope.get("artifact_id"),
                    event_type="JOB_AUTO_RESOLUTION_REFRESH_FAILED",
                    detail={"error": str(exc)},
                )
        status = HTTPStatus.OK if result.get("ok") else HTTPStatus.CONFLICT
        self._send(status, result)

    def _upload(self, query: dict[str, list[str]]) -> None:
        filename = query.get("filename", [""])[0]
        relative_path = query.get("relative_path", [""])[0]
        batch_id = query.get("batch_id", [""])[0]
        source_project = query.get("source_project", [""])[0]
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid Content-Length"})
            return

        try:
            result = receive_upload(
                runtime,
                self.rfile,
                content_length=content_length,
                filename=filename,
                relative_path=relative_path,
                batch_id=batch_id,
                source_project=source_project,
            )
        except UploadTooLarge as exc:
            self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "upload_too_large", "detail": str(exc)})
            return
        except UploadError as exc:
            self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_upload", "detail": str(exc)})
            return
        except Exception as exc:
            self._send(HTTPStatus.UNPROCESSABLE_ENTITY, {"ok": False, "error": "ingest_upload_failed", "detail": str(exc)})
            return

        self._send(HTTPStatus.OK if result.get("deduplicated") else HTTPStatus.CREATED, result)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        parts = [p for p in path.split("/") if p]

        if path in {"/api/ingest/recovery/retry","/api/ingest/recovery/hold","/api/ingest/recovery/release","/api/ingest/recovery/dismiss"}:
            try:
                body=runtime._json_body(self)
                if not isinstance(body,dict):
                    raise ValueError("invalid_recovery_request")
                job_id,artifact_id=body.get("job_id"),body.get("artifact_id")
                action=path.rsplit("/",1)[-1]
                authorize_action(self.headers.get("Authorization"),job_id,action,authorize_job)
                if body.get("confirm") is not True:
                    raise ValueError("confirmation_required")
                if not isinstance(artifact_id,str) or not 1<=len(artifact_id)<=128:
                    raise ValueError("invalid_artifact_id")
                if action=="retry":
                    result=DELIVERY.partial_recover(job_id,[artifact_id],REVIEW)
                elif action=="dismiss":
                    result=REVIEW.decide(artifact_id,action="REJECT",actor="owner-scoped-review",
                        note="owner dismissed blocked recovery",expected_revision=body.get("expected_revision"),
                        idempotency_key=body.get("operation_key"),scoped_job_id=job_id,recovery_dismiss=True)
                else:
                    verified_sha=verified_path=None
                    if action=="release":
                        artifact=REVIEW.get_artifact(artifact_id)
                        if not artifact or artifact["job_id"]!=job_id:
                            raise KeyError("artifact_not_found")
                        verified_path=artifact.get("staged_path")
                        if not verified_path:
                            raise ValueError("staged_file_missing")
                        receipt,_=inspect_source(Path(verified_path),artifact["sha256"],
                            expected_size=artifact["size_bytes"],root=runtime.STAGE_DIR)
                        verified_sha=receipt["sha256"]
                    result=runtime.STORE.recovery_transition(job_id,artifact_id,action=action,
                        expected_revision=body.get("expected_revision"),operation_key=body.get("operation_key"),
                        verified_sha=verified_sha,verified_path=verified_path)
                self._send(HTTPStatus.OK,{"ok":True,"result":result})
            except PermissionError:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":"not_authorized"})
            except KeyError:
                self._send(HTTPStatus.NOT_FOUND,{"ok":False,"error":"artifact_not_found"})
            except (ValueError,TypeError,OSError):
                self._send(HTTPStatus.CONFLICT,{"ok":False,"error":"recovery_request_rejected"})
            return

        if path == "/api/ingest/handoff/credential-retry":
            try:
                body=runtime._json_body(self)
                if not isinstance(body,dict) or set(body)!={"job_id","artifact_id","expected_revision","operation_key","confirm"} or body["confirm"] is not True:
                    raise ValueError("invalid_request")
                authorize_action(self.headers.get("Authorization"),body["job_id"],"retry",authorize_job)
                result=DELIVERY.credential_recovery(body["job_id"],body["artifact_id"],body["operation_key"],body["expected_revision"])
                self._send(HTTPStatus.OK,{"ok":True,"result":result})
            except PermissionError:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":"not_authorized"})
            except Exception:
                self._send(HTTPStatus.CONFLICT,{"ok":False,"error":"credential_recovery_rejected"})
            return

        if path in {"/api/ingest/handoff/cancel","/api/ingest/handoff/replay/preview","/api/ingest/handoff/replay/commit"}:
            try:
                body=runtime._json_body(self)
                if not isinstance(body,dict):
                    raise ValueError("invalid_request")
                job_id,artifact_id=body.get("job_id"),body.get("artifact_id")
                action="hold" if path.endswith("/cancel") else "retry"
                authorize_action(self.headers.get("Authorization"),job_id,action,authorize_job)
                common={"job_id","artifact_id"}
                fields=common|({"decision_id","expected_revision","operation_key","confirm"} if action=="hold" else
                    set() if path.endswith("/preview") else {"operation_key","preview_token","confirm"})
                if set(body)!=fields or not isinstance(artifact_id,str) or not 1<=len(artifact_id)<=128:
                    raise ValueError("invalid_request")
                if not path.endswith("/preview") and body.get("confirm") is not True:
                    raise ValueError("confirmation_required")
                if action=="hold":
                    result=DELIVERY.cancel_handoff(job_id,artifact_id,body["decision_id"],body["expected_revision"],body["operation_key"])
                elif path.endswith("/preview"):
                    result=DELIVERY.replay_preview(job_id,artifact_id)
                else:
                    result=DELIVERY.replay_authorize(job_id,artifact_id,body["operation_key"],body["preview_token"])
                self._send(HTTPStatus.OK,{"ok":True,"result":result})
            except PermissionError:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":"not_authorized"})
            except KeyError:
                self._send(HTTPStatus.NOT_FOUND,{"ok":False,"error":"operation_not_found"})
            except (ValueError,TypeError):
                self._send(HTTPStatus.CONFLICT,{"ok":False,"error":"handoff_transition_rejected"})
            return

        if path in {"/api/ingest/delivery-recovery/reconcile","/api/ingest/delivery-recovery/partial",
                    "/api/ingest/delivery-recovery/reroute/preview","/api/ingest/delivery-recovery/reroute/commit"}:
            try:
                body=runtime._json_body(self)
                job_id=body.get("job_id")
                authorize_job(self.headers.get("Authorization"),job_id)
                if not path.endswith("/preview") and body.get("confirm") is not True:
                    raise ValueError("confirmation_required")
                if path.endswith("/partial"):
                    authorize_action(self.headers.get("Authorization"),job_id,"retry",authorize_job)
                    result=DELIVERY.partial_recover(job_id,body.get("artifact_ids"),REVIEW)
                else:
                    artifact_id=body.get("artifact_id")
                    artifact=REVIEW.get_artifact(artifact_id)
                    if not artifact or artifact["job_id"]!=job_id:
                        raise KeyError("artifact_not_found")
                    if path.endswith("/reconcile"):
                        envelope=REVIEW.promotion_for_artifact(artifact_id)
                        if not envelope:
                            raise ValueError("active_approval_required")
                        result=DELIVERY.recover_receipt(envelope)
                    elif path.endswith("/preview"):
                        result=REVIEW.guided_reroute_preview(job_id,artifact_id,body.get("destination"),body.get("person_ref"),recovery=True)
                    else:
                        authorize_action(self.headers.get("Authorization"),job_id,"release",authorize_job)
                        result=REVIEW.guided_reroute(job_id,artifact_id,body.get("destination"),body.get("person_ref"),
                            expected_revision=body.get("expected_revision"),idempotency_key=body.get("idempotency_key"),
                            note=body.get("note","owner delivery recovery reroute"),recovery=True)
                self._send(HTTPStatus.OK,{"ok":True,"result":result})
            except PermissionError:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":"not_authorized"})
            except KeyError:
                self._send(HTTPStatus.NOT_FOUND,{"ok":False,"error":"artifact_not_found"})
            except Exception as exc:
                self._send(HTTPStatus.CONFLICT,{"ok":False,"error":str(exc) if isinstance(exc,ValueError) else "delivery_recovery_unavailable"})
            return

        if path in {"/api/ingest/projection-retry/cancel","/api/ingest/projection-retry/preview","/api/ingest/projection-retry/replay"}:
            try:
                body=runtime._json_body(self)
                job_id,generation=body.get("job_id"),body.get("generation")
                authorize_job(self.headers.get("Authorization"),job_id)
                if type(generation) is not int or generation<1:
                    raise ValueError("invalid_generation")
                if path.endswith("/cancel"):
                    authorize_action(self.headers.get("Authorization"),job_id,"hold",authorize_job)
                    if body.get("confirm") is not True:
                        raise ValueError("confirmation_required")
                    result=runtime.STORE.cancel_projection(job_id,generation,body.get("operation_key"))
                else:
                    if path.endswith("/replay"):
                        authorize_action(self.headers.get("Authorization"),job_id,"retry",authorize_job)
                        if body.get("confirm") is not True:
                            raise ValueError("confirmation_required")
                        prior=runtime.STORE.projection_replay_receipt(job_id,generation,body.get("operation_key"),body.get("preview_token"))
                        if prior is not None:
                            self._send(HTTPStatus.OK,{"ok":True,**prior})
                            return
                    snapshot=runtime.STORE.projection_replay_snapshot(job_id,generation)
                    if not runtime.MASTER_CALLBACK_URL or not runtime.MASTER_CALLBACK_TOKEN:
                        raise ValueError("projection_dependency_not_configured")
                    for artifact in snapshot["artifacts"]:
                        inspect_source(Path(artifact["staged_path"]),artifact["sha256"],
                                       expected_size=artifact["size_bytes"],root=runtime.STAGE_DIR)
                    token=fingerprint(snapshot)
                    if path.endswith("/preview"):
                        result={"schema":"MSC-INGEST-PROJECTION-REPLAY-PREVIEW-1.0","job_id":job_id,"generation":generation,
                            "eligible":True,"preview_token":token,"artifact_ids":[x["id"] for x in snapshot["artifacts"]],
                            "failure_code":snapshot["failure_code"],"checksums_verified":True,
                            "scope":"job projection","writes_performed":False,"authorization_granted":False}
                    else:
                        if body.get("preview_token")!=token:
                            raise ValueError("stale_replay_preview")
                        result=runtime.STORE.authorize_projection_replay(job_id,generation,body.get("operation_key"),token)
                self._send(HTTPStatus.OK,{"ok":True,**result})
            except PermissionError:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":"not_authorized"})
            except KeyError:
                self._send(HTTPStatus.NOT_FOUND,{"ok":False,"error":"projection_not_found"})
            except (ValueError,TypeError,OSError) as exc:
                self._send(HTTPStatus.CONFLICT,{"ok":False,"error":str(exc) if isinstance(exc,ValueError) else "recovery_check_failed"})
            return

        if path == "/api/ingest/source-recovery/encoding":
            try:
                body=runtime._json_body(self)
                job_id,artifact_id=body.get("job_id"),body.get("artifact_id")
                authorize_job(self.headers.get("Authorization"),job_id)
                if body.get("confirm") is not True:
                    raise ValueError("confirmation_required")
                artifact=REVIEW.get_artifact(artifact_id)
                if not artifact or artifact["job_id"]!=job_id or artifact["status"]!="STAGED" or artifact["disposition"] not in {"REVIEW_REQUIRED","QUARANTINE"}:
                    raise ValueError("active_review_required")
                prior=artifact.get("metadata",{}).get("content_analysis",{})
                if prior.get("status")!="decode_failed":
                    raise ValueError("decode_failure_required")
                path=Path(artifact["staged_path"])
                inspect_source(path,artifact["sha256"],expected_size=artifact["size_bytes"],root=runtime.STAGE_DIR)
                encoding=body.get("encoding")
                if not isinstance(encoding,str) or encoding not in {"cp1252","iso-8859-1","utf-16-le","utf-16-be"}:
                    raise ValueError("unsupported_owner_encoding")
                analysis=analyze_content(path,relative_path=artifact["relative_path"],media_type=artifact["media_type"],owner_encoding=encoding)
                inspect_source(path,artifact["sha256"],expected_size=artifact["size_bytes"],root=runtime.STAGE_DIR)
                runtime.STORE.record_encoding_recovery(artifact_id,job_id,body.get("expected_revision"),analysis,artifact["sha256"],str(path))
                self._send(HTTPStatus.OK,{"ok":True,"status":analysis.get("status"),"approval_granted":False})
            except PermissionError:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":"not_authorized"})
            except (ValueError,TypeError,KeyError,OSError):
                self._send(HTTPStatus.CONFLICT,{"ok":False,"error":"encoding_retry_rejected"})
            return

        if path == "/api/ingest/source-recovery/decrypt":
            try:
                body=runtime._json_body(self)
                job_id=body.get("job_id")
                authorize_job(self.headers.get("Authorization"),job_id)
                if body.get("confirm") is not True:
                    raise ValueError("confirmation_required")
                job=runtime.STORE.get_job(job_id,include_artifacts=False)
                if not job or job["status"]!="FAILED":
                    raise ValueError("failed_job_required")
                sources=runtime._scan_sources(body.get("source"))
                if len(sources)!=1:
                    raise ValueError("one_source_required")
                source=sources[0]
                inspect_source(source,job["source_sha256"],expected_size=job["size_bytes"],root=runtime.DROP_DIR)
                if not runtime.preflight_source(source)["decryption"]["required"]:
                    raise ValueError("encrypted_source_required")
                with runtime.INTAKE_LOCK:
                    inspect_source(source,job["source_sha256"],expected_size=job["size_bytes"],root=runtime.DROP_DIR)
                    runtime.DECRYPTION_SECRETS.put(source.name,body.get("passphrase"),source_signature=runtime._source_signature(source))
                    try:
                        result=runtime.process_source(source,assume_settled=True)
                    finally:
                        runtime.DECRYPTION_SECRETS.clear(source.name)
                self._send(HTTPStatus.OK,{"ok":True,"job_id":result["job"]["id"]})
            except PermissionError:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":"not_authorized"})
            except Exception:
                self._send(HTTPStatus.CONFLICT,{"ok":False,"error":"decryption_retry_failed"})
            return

        if path == "/api/ingest/review-notification":
            try:
                body = runtime._json_body(self)
                if not isinstance(body,dict) or set(body) != {"job_id","artifact_id","confirm"} or body["confirm"] is not True:
                    raise ValueError("explicit notification confirmation required")
                authorize_job(self.headers.get("Authorization"),body["job_id"])
                if not isinstance(body["artifact_id"],str) or not 1 <= len(body["artifact_id"]) <= 128:
                    raise ValueError("invalid artifact ID")
                self._send(HTTPStatus.OK,{"ok":True,**REVIEW.notify_review(body["job_id"],body["artifact_id"])})
            except PermissionError as exc:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":str(exc)})
            except KeyError:
                self._send(HTTPStatus.NOT_FOUND,{"ok":False,"error":"artifact_not_found"})
            except (ValueError,TypeError) as exc:
                self._send(HTTPStatus.CONFLICT,{"ok":False,"error":str(exc)})
            return

        if path in {"/api/ingest/review-priority", "/api/ingest/guided-reroute/preview",
                    "/api/ingest/guided-reroute/commit", "/api/ingest/reconsider"}:
            try:
                body = runtime._json_body(self)
                if not isinstance(body,dict):
                    raise ValueError("expected object")
                job_id, artifact_id = body.get("job_id"),body.get("artifact_id")
                authorize_job(self.headers.get("Authorization"),job_id)
                if not isinstance(artifact_id,str) or not artifact_id or len(artifact_id)>128:
                    raise ValueError("invalid artifact ID")
                if path.endswith("/preview"):
                    result = REVIEW.guided_reroute_preview(job_id,artifact_id,body.get("destination"),body.get("person_ref"))
                else:
                    if body.get("confirm") is not True:
                        raise ValueError("explicit confirmation required")
                    if path.endswith("/review-priority"):
                        result = REVIEW.set_review_priority(job_id,artifact_id,priority=body.get("priority"),
                                                           expected_revision=body.get("expected_revision"))
                    elif path.endswith("/reconsider"):
                        result = REVIEW.reconsider(job_id,artifact_id,expected_revision=body.get("expected_revision"),
                                                   idempotency_key=body.get("idempotency_key"),note=body.get("note"))
                    else:
                        result = REVIEW.guided_reroute(job_id,artifact_id,body.get("destination"),body.get("person_ref"),
                            expected_revision=body.get("expected_revision"),idempotency_key=body.get("idempotency_key"),
                            note=body.get("note","owner guided reroute"))
                self._send(HTTPStatus.OK,{"ok":True,"result":result})
            except PermissionError as exc:
                self._send(HTTPStatus.FORBIDDEN,{"ok":False,"error":str(exc)})
            except KeyError:
                self._send(HTTPStatus.NOT_FOUND,{"ok":False,"error":"artifact_not_found"})
            except (ValueError,TypeError) as exc:
                self._send(HTTPStatus.CONFLICT,{"ok":False,"error":str(exc)})
            return

        if path in {"/api/ingest/review-batch/preview", "/api/ingest/review-batch/commit"}:
            try:
                body = runtime._json_body(self)
                if not isinstance(body, dict) or set(body) != {"job_id", "items"}:
                    raise ValueError("batch requires only job_id and items")
                job_id = body["job_id"]
                authorize_job(self.headers.get("Authorization"), job_id)
                if path.endswith("/preview"):
                    result = REVIEW.batch_preview(job_id, body["items"])
                else:
                    result = REVIEW.batch_commit(job_id, body["items"])
                self._send(HTTPStatus.OK, {"ok": True, **result})
            except PermissionError as exc:
                self._send(HTTPStatus.FORBIDDEN, {"ok": False, "error": str(exc)})
            except (ValueError, TypeError) as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/ingest/reanalyze":
            try:
                body = runtime._json_body(self)
                result = _reanalyze_batch(
                    job_id=str(body.get("job_id") or "").strip() or None,
                    limit=int(body.get("limit", 1000)),
                )
                self._send(HTTPStatus.OK, result)
            except KeyError:
                self._send(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "job_not_found"},
                )
            except (TypeError, ValueError) as exc:
                self._send(
                    HTTPStatus.BAD_REQUEST,
                    {
                        "ok": False,
                        "error": "reanalyze_request_rejected",
                        "detail": str(exc),
                    },
                )
            return

        if path == "/api/ingest/adapters":
            try:
                body = runtime._json_body(self)
                item = DELIVERY.upsert_adapter(body)
                retry_scheduled = _schedule_adapter_handoff_retry(item)
                self._send(
                    HTTPStatus.CREATED,
                    {
                        "ok": True,
                        "adapter": item,
                        "adapters": DELIVERY.adapter_status(),
                        "handoff_retry_scheduled": retry_scheduled,
                    },
                )
            except (TypeError, ValueError) as exc:
                self._send(
                    HTTPStatus.BAD_REQUEST,
                    {
                        "ok": False,
                        "error": "adapter_registry_rejected",
                        "detail": str(exc),
                    },
                )
            return

        if (
            len(parts) == 4
            and parts[:3] == ["api", "ingest", "adapters"]
        ):
            try:
                body = runtime._json_body(self)
                body["adapter_id"] = parts[3]
                item = DELIVERY.upsert_adapter(body)
                retry_scheduled = _schedule_adapter_handoff_retry(item)
                self._send(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "adapter": item,
                        "adapters": DELIVERY.adapter_status(),
                        "handoff_retry_scheduled": retry_scheduled,
                    },
                )
            except (TypeError, ValueError) as exc:
                self._send(
                    HTTPStatus.BAD_REQUEST,
                    {
                        "ok": False,
                        "error": "adapter_registry_rejected",
                        "detail": str(exc),
                    },
                )
            return

        if path == "/api/ingest/package-repairs/learning-thor":
            try:
                runtime._json_body(self)
                result = repair_learning_thor_split(runtime)
                self._send(HTTPStatus.OK, result)
            except ValueError as exc:
                self._send(
                    HTTPStatus.CONFLICT,
                    {
                        "ok": False,
                        "error": "learning_thor_split_package_repair_rejected",
                        "detail": str(exc),
                    },
                )
            except Exception as exc:
                self._send(
                    HTTPStatus.UNPROCESSABLE_ENTITY,
                    {
                        "ok": False,
                        "error": "learning_thor_split_package_repair_failed",
                        "detail": str(exc),
                    },
                )
            return

        if path == "/api/ingest/folder-batches/chunk":
            # Offset conflicts can return before reading the request body.
            # Do not parse leftover bytes as a subsequent HTTP request.
            self.close_connection=True
            try:
                result=receive_resumable_chunk(runtime,self.rfile,batch_id=query.get("batch_id",[""])[0],
                    relative_path=query.get("relative_path",[""])[0],offset=int(query.get("offset",["-1"])[0]),
                    total_bytes=int(query.get("total_bytes",["0"])[0]),content_length=int(self.headers.get("Content-Length","0")),
                    expected_sha256=self.headers.get("X-MSC-File-SHA256",""),
                    prefix_sha256=self.headers.get("X-MSC-Prefix-SHA256",""),
                    chunk_sha256=self.headers.get("X-MSC-Chunk-SHA256",""))
                self._send(HTTPStatus.OK if result["received"] else HTTPStatus.CONFLICT,{"ok":result["received"],**result})
            except (UploadError,ValueError,TypeError) as exc:
                self._send(HTTPStatus.CONFLICT,{"ok":False,"error":"resumable_chunk_rejected","detail":str(exc)})
            return

        if path == "/api/ingest/folder-batches/start":
            try:
                body = runtime._json_body(self)
                result = start_folder_batch(
                    runtime,
                    root_name=str(body.get("root_name") or "folder"),
                    expected_files=int(body.get("expected_files") or 0),
                    expected_bytes=int(body.get("expected_bytes") or 0),
                    source_project=str(body.get("source_project") or "").strip() or None,
                )
                self._send(HTTPStatus.CREATED, result)
            except UploadTooLarge as exc:
                self._send(
                    HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                    {"ok": False, "error": "folder_batch_too_large", "detail": str(exc)},
                )
            except (TypeError, ValueError, UploadError) as exc:
                self._send(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "invalid_folder_batch", "detail": str(exc)},
                )
            return

        if (
            len(parts) == 5
            and parts[:3] == ["api", "ingest", "folder-batches"]
            and parts[4] in {"finalize", "abort"}
        ):
            batch_id = parts[3]
            try:
                if parts[4] == "abort":
                    result = abort_folder_batch(runtime, batch_id)
                else:
                    result = finalize_folder_batch(runtime, batch_id)
                self._send(HTTPStatus.OK, result)
            except UploadTooLarge as exc:
                self._send(
                    HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                    {"ok": False, "error": "folder_batch_too_large", "detail": str(exc)},
                )
            except UploadStorageInsufficient as exc:
                self._send(
                    HTTPStatus.INSUFFICIENT_STORAGE,
                    {"ok": False, "error": "folder_batch_storage_insufficient", "detail": str(exc)},
                )
            except UploadError as exc:
                self._send(
                    HTTPStatus.CONFLICT,
                    {"ok": False, "error": "folder_batch_not_ready", "detail": str(exc)},
                )
            except Exception as exc:
                self._send(
                    HTTPStatus.UNPROCESSABLE_ENTITY,
                    {"ok": False, "error": "folder_batch_finalize_failed", "detail": str(exc)},
                )
            return

        if path == "/api/ingest/decryption/secret":
            try:
                body = runtime._json_body(self)
                source = str(body.get("source") or "").strip()
                passphrase = body.get("passphrase")
                ttl_seconds = body.get("ttl_seconds")
                sources = runtime._scan_sources(source)
                if len(sources) != 1:
                    raise ValueError("exactly one source is required")
                source_path = sources[0]
                preflight_before = runtime.preflight_source(source_path)
                if not (preflight_before.get("decryption") or {}).get("required"):
                    raise ValueError("source is not an encrypted ZIP archive")
                secret = runtime.DECRYPTION_SECRETS.put(
                    source,
                    passphrase,
                    ttl_seconds=int(ttl_seconds) if ttl_seconds is not None else None,
                    source_signature=runtime._source_signature(source_path),
                )
                try:
                    preflight_after = runtime.preflight_source(source_path)
                    if not preflight_after["accepted"]:
                        runtime.DECRYPTION_SECRETS.clear(source)
                        secret=runtime.DECRYPTION_SECRETS.status(source)
                except Exception:
                    runtime.DECRYPTION_SECRETS.clear(source)
                    raise
                self._send(HTTPStatus.OK, {
                    "ok": True,
                    "schema": "MSC-INGEST-DECRYPTION-SECRET-1.0",
                    "secret": secret,
                    "preflight": preflight_after,
                    "policy": runtime.DECRYPTION_SECRETS.inventory()["policy"],
                })
            except FileNotFoundError:
                self._send(HTTPStatus.NOT_FOUND, {"ok": False, "error": "source_not_found"})
            except (TypeError, ValueError) as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "decryption_secret_rejected"})
            return

        if path == "/api/ingest/decryption/clear":
            try:
                body = runtime._json_body(self)
                source = str(body.get("source") or "").strip()
                cleared = runtime.DECRYPTION_SECRETS.clear(source)
                self._send(HTTPStatus.OK, {
                    "ok": True,
                    "source": source,
                    "cleared": cleared,
                    "secret_persisted": False,
                })
            except ValueError as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_decryption_source", "detail": str(exc)})
            return

        if path == "/api/ingest/upload":
            self._upload(query)
            return

        if len(parts) == 5 and parts[:3] == ["api", "ingest", "promotions"]:
            action = parts[4].lower()
            if action in {"validate", "dispatch"}:
                try:
                    runtime._json_body(self)
                except (ValueError, json.JSONDecodeError) as exc:
                    self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                    return
                self._promotion_action(parts[3], action)
                return

        if len(parts) == 5 and parts[:3] == ["api", "ingest", "artifacts"]:
            action = parts[4].lower()
            if action == "recycle":
                try:
                    body = runtime._json_body(self)
                    raw_max = body.get("max_recycles")
                    result = _recycle_artifact(
                        parts[3],
                        reason=str(
                            body.get("reason")
                            or "owner-requested bounded recycle pass"
                        ),
                        max_recycles=(
                            int(raw_max)
                            if raw_max is not None
                            else None
                        ),
                    )
                    self._send(HTTPStatus.OK, result)
                except KeyError:
                    self._send(
                        HTTPStatus.NOT_FOUND,
                        {"ok": False, "error": "artifact_not_found"},
                    )
                except (TypeError, ValueError) as exc:
                    self._send(
                        HTTPStatus.CONFLICT,
                        {
                            "ok": False,
                            "error": "artifact_recycle_rejected",
                            "detail": str(exc),
                        },
                    )
                except Exception as exc:
                    self._send(
                        HTTPStatus.UNPROCESSABLE_ENTITY,
                        {
                            "ok": False,
                            "error": "artifact_recycle_failed",
                            "detail": str(exc),
                        },
                    )
                return
            if action == "reanalyze":
                try:
                    runtime._json_body(self)
                    artifact = _reanalyze_artifact(parts[3])
                    self._send(
                        HTTPStatus.OK,
                        {
                            "ok": True,
                            "artifact": artifact,
                            "workflow": runtime.STORE.workflow_for_artifact(
                                parts[3]
                            ),
                        },
                    )
                except KeyError:
                    self._send(
                        HTTPStatus.NOT_FOUND,
                        {"ok": False, "error": "artifact_not_found"},
                    )
                except ValueError as exc:
                    self._send(
                        HTTPStatus.CONFLICT,
                        {
                            "ok": False,
                            "error": "artifact_reanalysis_rejected",
                            "detail": str(exc),
                        },
                    )
                return
            if action == "review-update":
                try:
                    body = runtime._json_body(self)
                except (ValueError, json.JSONDecodeError) as exc:
                    self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                    return
                self._artifact_review_update(parts[3], body)
                return
            if action == "people":
                try:
                    body = runtime._json_body(self)
                except (ValueError, json.JSONDecodeError) as exc:
                    self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                    return
                self._artifact_people(parts[3], body)
                return

            if action in {"approve", "reject", "reroute", "decision"}:
                try:
                    body = runtime._json_body(self)
                except (ValueError, json.JSONDecodeError) as exc:
                    self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                    return

                if action == "decision":
                    requested = str(body.get("action", "")).strip().lower()
                    if requested not in {"approve", "reject", "reroute"}:
                        self._send(
                            HTTPStatus.BAD_REQUEST,
                            {"ok": False, "error": "action must be approve, reject, or reroute"},
                        )
                        return
                    action = requested

                self._review_decision(parts[3], action, body)
                return

        super().do_POST()


    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        parts = [p for p in path.split("/") if p]
        if len(parts) == 4 and parts[:3] == ["api", "ingest", "adapters"]:
            try:
                item = DELIVERY.disable_adapter(parts[3])
                self._send(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "adapter": item,
                        "adapters": DELIVERY.adapter_status(),
                    },
                )
            except KeyError:
                self._send(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "adapter_not_found"},
                )
            except ValueError as exc:
                self._send(
                    HTTPStatus.BAD_REQUEST,
                    {
                        "ok": False,
                        "error": "adapter_disable_rejected",
                        "detail": str(exc),
                    },
                )
            return
        self._send(
            HTTPStatus.NOT_FOUND,
            {"ok": False, "error": "route_not_found"},
        )


class RecoveryScanner(threading.Thread):
    def __init__(self):
        super().__init__(name="msc-ingest-recovery-scanner",daemon=True)

    def run(self):
        while not runtime.STOP.is_set():
            try:
                for item in runtime.STORE.recovery_page(limit=20):
                    if runtime.STOP.is_set():
                        break
                    envelope=REVIEW.promotion_for_artifact(item["artifact_id"])
                    if envelope and envelope["job_id"]==item["job_id"]:
                        DELIVERY.dispatch(envelope)
            except Exception as exc:
                runtime.STORE.event(event_type="RECOVERY_SCANNER_ERROR",detail={"code":type(exc).__name__})
            runtime.STOP.wait(10)


def main() -> None:
    runtime.signal.signal(runtime.signal.SIGTERM, runtime._stop)
    runtime.signal.signal(runtime.signal.SIGINT, runtime._stop)

    # Bind the listener before starting any background database work. Docker
    # liveness must be able to succeed even while large historical workflow
    # state is being migrated in bounded batches.
    server = runtime.ThreadingHTTPServer((runtime.HOST, runtime.PORT), Handler)
    server.daemon_threads = True
    server.timeout = 1

    scanner = runtime.ScannerThread() if runtime.AUTO_SCAN else None
    projection_outbox = runtime.ProjectionOutboxThread()
    legacy_bootstrap = runtime.LegacyWorkflowBootstrapThread()
    recovery_scanner=RecoveryScanner() if os.getenv("MSC_INGEST_RECOVERY_SCANNER","false").lower()=="true" else None

    if scanner is not None:
        scanner.start()
    projection_outbox.start()
    legacy_bootstrap.start()
    if recovery_scanner is not None:
        recovery_scanner.start()

    print(
        f"MSC Ingest Node 0.4 listening on http://{runtime.HOST}:{runtime.PORT} "
        f"drop={runtime.DROP_DIR} data={runtime.DATA_DIR} "
        f"auto_scan={runtime.AUTO_SCAN} projection_outbox=enabled "
        f"legacy_bootstrap=background "
        f"upload=enabled review=enabled delivery=enabled",
        flush=True,
    )
    try:
        while not runtime.STOP.is_set():
            server.handle_request()
            runtime.DECRYPTION_SECRETS.expire()
    finally:
        server.server_close()
        runtime.STOP.set()
        if scanner is not None:
            scanner.join(timeout=2)
        projection_outbox.join(timeout=2)
        legacy_bootstrap.join(timeout=2)
        if recovery_scanner is not None:
            recovery_scanner.join(timeout=2)


if __name__ == "__main__":
    main()
