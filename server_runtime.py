#!/usr/bin/env python3
"""Canonical portable MSC runtime.

This host-neutral entrypoint layers stable application routes and deployment
status on top of the current cognitive integrated runtime. The Secure Connector
is a separate edge service; Master talks to its internal admin API with a
host-local token but never opens the Connector database directly.
"""
from __future__ import annotations

import html
import json
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

import server_attention_integrated as cognitive
from services.notifications.msc_notification_router import NotificationRouter
from services.identity.msc_identity_store import HumanIdentityStore
from services.learning.msc_learning_store import LearningFabricStore
from services.medical.msc_medical_store import MedicalStore
from services.generation.msc_generation_store import GenerationStore
from services.generation.msc_generation_provider import GenerationProviderRegistry, GenerationProviderError
from services.migrations.msc_migration_store import MigrationStore
from services.migrations.msc_source_discovery import MigrationSourceDiscovery, roots_from_env
from services.migrations.msc_identity_translation import IdentitySourceTranslator


REMOTE_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "remote" / "index.html"
CONNECTOR_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "connector" / "index.html"
NOTIFICATIONS_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "notifications" / "index.html"
CAPABILITIES_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "capabilities" / "index.html"
AUDIT_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "audit" / "index.html"
LEARNING_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "learning" / "index.html"
MEDICAL_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "medical" / "index.html"
GENERATORS_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "generators" / "index.html"
MIGRATIONS_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "migrations" / "index.html"

DASHBOARD_SCRIPTS = [
    "/assets/dashboard-attention.js",
    "/assets/dashboard-decision.js",
    "/assets/dashboard-homeostasis.js",
    "/assets/dashboard-skills.js",
    "/assets/dashboard-remote.js",
    "/assets/dashboard-readiness.js",
]
BRAIN_SCRIPTS = [
    "/assets/brain-attention.js",
    "/assets/brain-decision.js",
    "/assets/brain-homeostasis.js",
    "/assets/brain-skills.js",
]
ATTENTION_SCRIPTS = [
    "/assets/attention-curiosity.js",
    "/assets/attention-conflicts.js",
]
GLOBAL_PAGE_SCRIPTS = ["/assets/msc-nav.js"]

# Canonical owner-facing routes. Anything under /master that is not listed
# here is deliberately not allowed to fall through to the pre-integration
# generic shell in server.py.
CANONICAL_PAGES = {
    "/master/dashboard": (cognitive.integrated.DASHBOARD_PAGE, DASHBOARD_SCRIPTS),
    "/master/node": (cognitive.integrated.NODE_PAGE, []),
    "/master/control": (cognitive.integrated.CONTROL_PAGE, []),
    "/master/ingest": (cognitive.integrated.INGEST_PAGE, []),
    "/master/people": (cognitive.integrated.PEOPLE_PAGE, []),
    "/master/handoff-lab": (cognitive.integrated.HANDOFF_LAB_PAGE, []),
    "/master/updates": (cognitive.integrated.UPDATES_PAGE, []),
    "/master/fabrics": (cognitive.integrated.FABRICS_PAGE, []),
    "/master/brain": (cognitive.integrated.BRAIN_PAGE, BRAIN_SCRIPTS),
    "/master/memory": (cognitive.integrated.MEMORY_PAGE, []),
    "/master/world": (cognitive.integrated.WORLD_PAGE, []),
    "/master/attention": (cognitive.ATTENTION_PAGE, ATTENTION_SCRIPTS),
    "/master/decision": (cognitive.DECISION_PAGE, []),
    "/master/homeostasis": (cognitive.HOMEOSTASIS_PAGE, []),
    "/master/skills": (cognitive.SKILLS_PAGE, []),
    "/master/capabilities": (CAPABILITIES_PAGE, []),
    "/master/audit": (AUDIT_PAGE, []),
    "/master/learning": (LEARNING_PAGE, []),
    "/master/medical": (MEDICAL_PAGE, []),
    "/master/generators": (GENERATORS_PAGE, []),
    "/master/migrations": (MIGRATIONS_PAGE, []),
}
IDENTITY_STORE = HumanIdentityStore(cognitive.integrated.master.STATE_DIR / "human-identity.sqlite3")
LEARNING_STORE = LearningFabricStore(cognitive.integrated.master.STATE_DIR / "learning-fabric.sqlite3")
MEDICAL_STORE = MedicalStore(cognitive.integrated.master.STATE_DIR / "medical-node.sqlite3")
GENERATION_STORE = GenerationStore(cognitive.integrated.master.STATE_DIR / "generation-jobs.sqlite3")
MIGRATION_STORE = MigrationStore(cognitive.integrated.master.STATE_DIR / "migration-plans.sqlite3")
_NOTIFICATION_ROUTER: NotificationRouter | None = None


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def remote_status() -> dict:
    mode = os.environ.get("MSC_REMOTE_ACCESS_MODE", "disabled").strip().lower() or "disabled"
    remote_url = os.environ.get("MSC_REMOTE_ACCESS_URL", "").strip()
    lan_url = os.environ.get("MSC_LAN_URL", "").strip()
    hostname = os.environ.get("MSC_REMOTE_HOSTNAME", "").strip()
    deployment_host = os.environ.get("MSC_DEPLOYMENT_HOST", "portable-docker").strip() or "portable-docker"
    direct_modes = {"secure-connector", "connector", "direct-https", "https-device-key"}
    public_enabled = _bool_env("MSC_REMOTE_PUBLIC", False) and mode in direct_modes
    private_overlay = mode in {"tailscale", "tailnet"}
    connector_configured = bool(os.environ.get("MSC_CONNECTOR_INTERNAL_URL", "").strip())
    configured = public_enabled if mode in direct_modes else (private_overlay and bool(remote_url))
    return {
        "ok": True,
        "schema": "MSC-REMOTE-ACCESS-2.1",
        "deployment_host": deployment_host,
        "stable_entrypoint": "/msc",
        "lan_url": lan_url or None,
        "remote": {
            "mode": mode,
            "configured": configured,
            "hostname": hostname or None,
            "url": remote_url or None,
            "private_overlay_required": private_overlay,
            "public_exposure": public_enabled,
            "public_component": "https-edge-to-secure-connector" if public_enabled else None,
            "device_bound_authentication": mode in direct_modes,
            "new_device_enrollment_remote": _bool_env("MSC_CONNECTOR_ALLOW_REMOTE_ENROLLMENT", False),
            "vpn_required": False if mode in direct_modes else private_overlay,
        },
        "portability": {
            "container_runtime": True,
            "host_identity_required_by_clients": False,
            "persistent_state_externalized": True,
        },
        "safety": {
            "router_port_forward_required": public_enabled,
            "master_publicly_exposed": False,
            "connector_configured": connector_configured,
            "device_private_keys_stored_by_master": False,
            "docker_socket_exposed_to_master": False,
            "connector_database_opened_by_master": False,
            "remote_enrollment_disabled_by_default": True,
            "https_transport_required_for_public_edge": True,
        },
    }


def _json_get(url: str, timeout: float = 4.0) -> tuple[int, dict]:
    request = urllib.request.Request(url, method="GET", headers={"Accept": "application/json", "User-Agent": "MSC-Master/data-readiness"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return int(response.status), json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8") or "{}")
        except Exception:
            payload = {"ok": False, "error": "http_error", "status": exc.code}
        return int(exc.code), payload
    except Exception as exc:
        return 0, {"ok": False, "error": "unavailable", "detail": str(exc)}


def data_readiness() -> dict:
    """Describe whether MSC is empty because data is absent or because a service is broken."""
    master = cognitive.integrated.master
    fabric = cognitive.integrated.FABRIC_STORE.snapshot(event_limit=1, memory_limit=1)
    memory = cognitive.integrated.MEMORY_STORE.state(limit=1)
    world = cognitive.integrated.WORLD_STORE.state(limit=1)
    brain = cognitive.COGNITIVE_RUNTIME.state()

    ingest_base = cognitive.integrated.INGEST_UPSTREAM
    ingest_status, ingest_health = _json_get(ingest_base + "/api/health")
    people_status, people = _json_get(ingest_base + "/api/ingest/people?limit=1")

    master_snapshot = master.snapshot()
    people_summary = people.get("summary") if people_status == 200 else {}
    people_summary = people_summary if isinstance(people_summary, dict) else {}
    queue = ingest_health.get("queue") if ingest_status == 200 else {}
    queue = queue if isinstance(queue, dict) else {}

    state_files = []
    for candidate in sorted(master.STATE_DIR.glob("*.sqlite3")) + [master.DB]:
        if candidate.is_file() and not any(x["name"] == candidate.name for x in state_files):
            state_files.append({"name": candidate.name, "size_bytes": candidate.stat().st_size})

    identity_state = IDENTITY_STORE.state()
    learning_state = LEARNING_STORE.state(limit=1)
    medical_state = MEDICAL_STORE.state()
    generation_state = GENERATION_STORE.state(limit=1)
    learning_summary = learning_state.get("summary") if isinstance(learning_state.get("summary"), dict) else {}

    counts = {
        "master_decisions": int(master_snapshot.get("decisions") or 0),
        "master_proposals": int(master_snapshot.get("proposals") or 0),
        "master_tasks": int(master_snapshot.get("tasks") or 0),
        "fabric_memories": int((fabric.get("totals") or {}).get("memories") or 0),
        "memory_active": int((memory.get("summary") or {}).get("active") or 0),
        "world_entities": int((world.get("summary") or {}).get("entities") or 0),
        "brain_cycles": int((brain.get("summary") or {}).get("cycles") or 0),
        "identity_people": int((identity_state.get("summary") or {}).get("people") or 0),
        "identity_assertions": int((identity_state.get("summary") or {}).get("assertions") or 0),
        "learning_sources": int(
            learning_summary.get("sources_registered")
            if learning_summary.get("sources_registered") is not None
            else learning_summary.get("sources") or 0
        ),
        "learning_observations": int(
            learning_summary.get("observations_active")
            if learning_summary.get("observations_active") is not None
            else learning_summary.get("observations") or 0
        ),
        "medical_events": int((medical_state.get("summary") or {}).get("events") or 0),
        "medical_people": int((medical_state.get("summary") or {}).get("people") or 0),
        "generation_jobs": int((generation_state.get("summary") or {}).get("jobs") or 0),
        "people_known": int(people_summary.get("people_known") or 0),
        "ingest_artifacts": int(people_summary.get("artifacts_total") or 0),
        "ingest_queued": sum(int(v or 0) for v in queue.values()) if queue else 0,
    }
    substantive = sum(counts.values())
    historical_learning = max(
        0,
        int(learning_summary.get("sources") or 0) - counts["learning_sources"],
    ) + max(
        0,
        int(learning_summary.get("observations") or 0) - counts["learning_observations"],
    )
    fresh = substantive == 0 and historical_learning == 0
    reasons = []
    if fresh:
        reasons.append("Runtime stores are initialized but contain no substantive owner data yet.")
    if counts["identity_people"] == 0:
        reasons.append("The authoritative Human Identity store is initialized but has no people yet.")
    if counts["people_known"] == 0:
        reasons.append("The transitional ingest routing inventory has no person references yet.")
    if counts["learning_sources"] == 0 and int(learning_summary.get("sources") or 0) > 0:
        reasons.append("Learning Fabric retains retired provenance history, but no active registered sources.")
    if (master.ROOT / ".test-runtime3" / "master.db").is_file():
        reasons.append("A repository test-runtime database exists, but production does not auto-import test fixtures.")
    if people_status != 200:
        reasons.append("Ingest person-routing inventory is unavailable.")

    return {
        "ok": True,
        "schema": "MSC-DATA-READINESS-1.0",
        "state_root": str(master.STATE_DIR),
        "fresh_install_likely": fresh,
        "counts": counts,
        "state_files": state_files,
        "services": {
            "ingest": {"reachable": ingest_status == 200, "status": ingest_status},
            "people_routing": {"reachable": people_status == 200, "status": people_status, "mode": people.get("mode") if people_status == 200 else None},
        },
        "identity": {
            "authoritative_person_store": True,
            "schema": identity_state.get("schema"),
            "people": counts["identity_people"],
            "assertions": counts["identity_assertions"],
            "transitional_ingest_people": counts["people_known"],
            "automatic_legacy_import": False,
        },
        "learning": {
            "schema": learning_state.get("schema"),
            "sources": counts["learning_sources"],
            "sources_total": int(learning_summary.get("sources") or 0),
            "sources_superseded": int(learning_summary.get("sources_superseded") or 0),
            "observations": counts["learning_observations"],
            "observations_total": int(learning_summary.get("observations") or 0),
            "observations_outdated": int(learning_summary.get("outdated") or 0),
            "automatic_authoritative_promotion": False,
        },
        "medical": {
            "schema": medical_state.get("schema"),
            "events": counts["medical_events"],
            "people": counts["medical_people"],
            "diagnostic_engine": False,
        },
        "generation": {
            "schema": generation_state.get("schema"),
            "jobs": counts["generation_jobs"],
            "provider_bundled": False,
            "medical_context_default": "excluded",
        },
        "migration": {
            "legacy_test_db_detected": (master.ROOT / ".test-runtime3" / "master.db").is_file(),
            "required_for_existing_owner_data": fresh,
            "automatic_import_allowed": False,
        },
        "reasons": reasons,
    }


def generation_provider_registry() -> GenerationProviderRegistry:
    return GenerationProviderRegistry.from_env()


def generation_context(person_ids: list[str]) -> dict:
    people = []
    learning = []
    for person_id in sorted(set(str(x).strip() for x in person_ids if str(x).strip())):
        profile = IDENTITY_STORE.resolved_profile(person_id)
        people.append({
            "person_id": person_id,
            "profile": profile.get("profile") or {},
            "unresolved_conflicts": profile.get("unresolved_conflicts") or [],
        })
        approved = LEARNING_STORE.context(person_id=person_id, limit=200)
        learning.extend(approved.get("items") or [])
    return {
        "schema": "MSC-GENERATION-CONTEXT-1.0",
        "human_identity": people,
        "approved_learning": learning,
        "medical_included": False,
        "policy": {
            "identity_projection_with_provenance": True,
            "learning_approved_only": True,
            "medical_excluded_by_default": True,
            "raw_source_bytes_included": False,
        },
    }


def migration_source_discovery() -> MigrationSourceDiscovery:
    roots = roots_from_env(os.environ.get("MSC_MIGRATION_SOURCE_ROOTS"))
    hash_limit = int(os.environ.get("MSC_MIGRATION_DISCOVERY_HASH_LIMIT", str(64 * 1024 * 1024)))
    parse_limit = int(os.environ.get("MSC_MIGRATION_DISCOVERY_PARSE_LIMIT", str(8 * 1024 * 1024)))
    return MigrationSourceDiscovery(
        roots,
        deny_roots=[cognitive.integrated.master.STATE_DIR],
        hash_limit_bytes=hash_limit,
        parse_limit_bytes=parse_limit,
    )


def migration_source_inventory(max_files: int = 500) -> dict:
    return migration_source_discovery().discover(max_files=max_files)


def connector_admin_request(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    base = os.environ.get("MSC_CONNECTOR_INTERNAL_URL", "").strip().rstrip("/")
    token = os.environ.get("MSC_CONNECTOR_INTERNAL_TOKEN", "")
    if not base or not token:
        return 503, {"ok": False, "error": "connector_admin_not_configured"}
    url = base + path
    raw = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=raw,
        method=method,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-MSC-Internal-Token": token,
            "User-Agent": "MSC-Master/connector-admin",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8") or "{}")
            return int(response.status), payload
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8") or "{}")
        except Exception:
            payload = {"ok": False, "error": "connector_admin_http_error", "status": exc.code}
        return int(exc.code), payload
    except Exception as exc:
        return 502, {"ok": False, "error": "connector_admin_unavailable", "detail": str(exc)}


def _learning_register_job(job: dict, *, stats: dict[str, int] | None = None) -> int:
    """Project ingest provenance into Learning while honoring ingest lifecycle.

    Source bytes remain owned by ingest; no semantic observation is fabricated.
    Superseded/rejected ingest artifacts retire matching Learning sources rather
    than being re-registered as active evidence.
    """
    registered = 0
    job_id = str(job.get("id") or "")

    def record_retirement(result: dict) -> None:
        if not isinstance(stats, dict):
            return
        if not result.get("found"):
            stats["sources_retirement_missing"] = int(stats.get("sources_retirement_missing") or 0) + 1
            return
        if result.get("status_changed") or int(result.get("observations_outdated") or 0):
            stats["sources_retired"] = int(stats.get("sources_retired") or 0) + 1
            stats["observations_outdated"] = (
                int(stats.get("observations_outdated") or 0)
                + int(result.get("observations_outdated") or 0)
            )

    summary = job.get("summary") if isinstance(job.get("summary"), dict) else {}
    reconciliation = (
        summary.get("trusted_package_reconciliation")
        if isinstance(summary.get("trusted_package_reconciliation"), dict)
        else {}
    )
    superseded_refs = reconciliation.get("superseded_artifact_ids")
    if isinstance(superseded_refs, list):
        for artifact_ref in sorted(set(str(value).strip() for value in superseded_refs if str(value).strip())):
            result = LEARNING_STORE.retire_source(
                source_kind="ingest_artifact",
                source_ref=artifact_ref,
                status="superseded",
                reason=f"superseded by trusted ingest job {job_id}",
                replacement_ref=job_id or None,
                actor="msc-ingest-sync",
            )
            record_retirement(result)

    for artifact in job.get("artifacts") or []:
        if not isinstance(artifact, dict):
            continue
        artifact_id = str(artifact.get("id") or "")
        if not artifact_id:
            continue

        artifact_status = str(artifact.get("status") or "").strip().upper()
        if artifact_status in {"SUPERSEDED", "REJECTED"}:
            result = LEARNING_STORE.retire_source(
                source_kind="ingest_artifact",
                source_ref=artifact_id,
                status="superseded" if artifact_status == "SUPERSEDED" else "rejected",
                reason=str(artifact.get("reason") or f"ingest artifact {artifact_status.lower()}"),
                replacement_ref=job_id or None,
                actor="msc-ingest-sync",
            )
            record_retirement(result)
            continue

        metadata = artifact.get("metadata") if isinstance(artifact.get("metadata"), dict) else {}
        multimodal = metadata.get("multimodal") if isinstance(metadata.get("multimodal"), dict) else {}
        extraction = multimodal.get("extraction") if isinstance(multimodal.get("extraction"), dict) else {}
        modality = str(multimodal.get("modality") or "unknown")
        package = metadata.get("package") if isinstance(metadata.get("package"), dict) else {}
        related_people = metadata.get("related_person_refs")
        if not isinstance(related_people, list):
            related_people = package.get("related_person_refs") if isinstance(package.get("related_person_refs"), list) else []
        LEARNING_STORE.register_source(
            source_kind="ingest_artifact",
            source_ref=artifact_id,
            modality=modality,
            person_id=artifact.get("person_ref"),
            related_person_ids=related_people,
            content_sha256=artifact.get("sha256"),
            authorization_scope="owner",
            metadata={
                "job_id": job_id or artifact.get("job_id"),
                "relative_path": artifact.get("relative_path"),
                "domain": artifact.get("domain"),
                "artifact_type": artifact.get("artifact_type"),
                "media_type": multimodal.get("media_type") or artifact.get("media_type"),
                "classification_confidence": artifact.get("confidence"),
                "ingest_status": artifact_status or None,
                "disposition": artifact.get("disposition"),
                "proposed_route": artifact.get("proposed_route"),
                "extraction_status": extraction.get("status"),
                "model_required": extraction.get("model_required"),
                "planned_features": extraction.get("planned_features") or [],
                "layers": multimodal.get("layers") if isinstance(multimodal.get("layers"), dict) else {},
                "identity_link_status": (
                    "unverified" if artifact.get("person_ref")
                    else "multi_person" if related_people
                    else "unassigned"
                ),
                "related_person_ids": related_people,
                "package": package,
            },
        )
        registered += 1
    return registered

def _completed_ingest_jobs(route: str, payload: dict) -> list[dict]:
    """Resolve completed ingest response shapes into full job records."""
    route = str(route or "").rstrip("/") or "/"

    if route == "/api/ingest/upload" or (
        route.startswith("/api/ingest/folder-batches/")
        and route.endswith("/finalize")
    ):
        job = payload.get("job")
        return [job] if isinstance(job, dict) else []

    processed = None
    if route == "/api/ingest/scan":
        processed = payload.get("processed")
    elif route.startswith("/api/ingest/scan-tasks/"):
        task = payload.get("task") if isinstance(payload.get("task"), dict) else {}
        if str(task.get("status") or "").lower() != "completed":
            return []
        result = task.get("result") if isinstance(task.get("result"), dict) else {}
        processed = result.get("processed")

    jobs: list[dict] = []
    if isinstance(processed, list):
        seen: set[str] = set()
        for item in processed:
            if not isinstance(item, dict):
                continue
            job_id = str(item.get("job_id") or "")
            if not job_id or job_id in seen:
                continue
            seen.add(job_id)
            status, detail = _json_get(
                cognitive.integrated.INGEST_UPSTREAM + "/api/ingest/jobs/" + urllib.parse.quote(job_id, safe=""),
                timeout=6.0,
            )
            if status == 200 and isinstance(detail.get("job"), dict):
                jobs.append(detail["job"])
    return jobs


def _capture_ingest_sources(route: str, payload: dict) -> int:
    """Project completed ingest responses into Learning source provenance."""
    registered = 0
    for job in _completed_ingest_jobs(route, payload):
        registered += _learning_register_job(job)
    return registered


def _notify_ingest_job(job: dict, payload: dict | None = None) -> bool:
    payload = payload if isinstance(payload, dict) else {}
    job_id = str(job.get("id") or "")
    disposition = str(job.get("disposition") or "").upper()
    summary = job.get("summary") if isinstance(job.get("summary"), dict) else {}
    if not summary and isinstance(job.get("summary_json"), dict):
        summary = job.get("summary_json")
    source_name = str(
        job.get("source_name")
        or payload.get("filename")
        or "Ingest source"
    )
    if not job_id:
        return False

    if disposition == "REVIEW_REQUIRED":
        count = summary.get("review_required_count")
        body = f"{source_name} requires owner review" + (
            f" for {count} artifact(s)." if count is not None else "."
        )
        notification_router().emit(
            event_type="ingest.review_required",
            severity="attention",
            title="Ingest review required",
            body=body,
            entity_ref=f"job:{job_id}",
            payload={
                "job_id": job_id,
                "source_name": source_name,
                "disposition": disposition,
            },
            dedupe_key=f"ingest.job.{job_id}",
            dedupe_value=disposition,
        )
        return True

    if disposition == "QUARANTINE":
        count = summary.get("quarantine_count")
        body = f"{source_name} was quarantined" + (
            f" with {count} artifact(s)." if count is not None else "."
        )
        notification_router().emit(
            event_type="ingest.quarantined",
            severity="warning",
            title="Ingest item quarantined",
            body=body,
            entity_ref=f"job:{job_id}",
            payload={
                "job_id": job_id,
                "source_name": source_name,
                "disposition": disposition,
            },
            dedupe_key=f"ingest.job.{job_id}",
            dedupe_value=disposition,
        )
        return True
    return False


def _process_ingest_completion(route: str, payload: dict) -> dict[str, int]:
    stats = {
        "jobs": 0,
        "learning_sources_registered": 0,
        "learning_errors": 0,
        "notifications_emitted": 0,
        "notification_errors": 0,
    }
    try:
        jobs = _completed_ingest_jobs(route, payload)
    except Exception as exc:
        print(f"[ingest-completion] job resolution failed: {exc}", flush=True)
        stats["learning_errors"] += 1
        return stats

    stats["jobs"] = len(jobs)
    for job in jobs:
        try:
            stats["learning_sources_registered"] += _learning_register_job(job)
        except Exception as exc:
            stats["learning_errors"] += 1
            print(
                f"[ingest-completion] Learning projection failed for {job.get('id')}: {exc}",
                flush=True,
            )
        try:
            if _notify_ingest_job(job, payload):
                stats["notifications_emitted"] += 1
        except Exception as exc:
            stats["notification_errors"] += 1
            print(
                f"[ingest-completion] notification failed for {job.get('id')}: {exc}",
                flush=True,
            )
    return stats


def _handle_ingest_completion_async(route: str, payload: dict) -> None:
    def worker() -> None:
        _process_ingest_completion(route, payload)

    threading.Thread(
        target=worker,
        name="msc-ingest-completion-projection",
        daemon=True,
    ).start()


def _capture_ingest_sources_async(route: str, payload: dict) -> None:
    """Backward-compatible Learning-only async capture helper."""
    def worker() -> None:
        try:
            _capture_ingest_sources(route, payload)
        except Exception as exc:
            print(f"[learning-fabric] ingest source capture failed: {exc}", flush=True)

    threading.Thread(target=worker, name="msc-learning-ingest-capture", daemon=True).start()


def _ingest_response_may_complete_sources(method: str, route: str) -> bool:
    route = str(route or "").rstrip("/") or "/"
    method = str(method or "").upper()
    if method == "POST":
        return (
            route in {"/api/ingest/upload", "/api/ingest/scan"}
            or (
                route.startswith("/api/ingest/folder-batches/")
                and route.endswith("/finalize")
            )
        )
    if method == "GET":
        return route.startswith("/api/ingest/scan-tasks/")
    return False

def learning_sync_ingest(limit: int = 1000) -> dict:
    """Backfill Learning provenance from paginated ingest history over HTTP."""
    limit = max(1, min(int(limit), 10000))
    base = cognitive.integrated.INGEST_UPSTREAM
    registered = 0
    inspected = 0
    jobs_seen = 0
    errors = []
    sync_stats = {
        "sources_retired": 0,
        "sources_retirement_missing": 0,
        "observations_outdated": 0,
    }

    offset = 0
    while jobs_seen < limit:
        page_limit = min(500, limit - jobs_seen)
        status, payload = _json_get(
            base + "/api/ingest/jobs?limit=" + str(page_limit) + "&offset=" + str(offset),
            timeout=8.0,
        )
        if status != 200:
            if jobs_seen == 0:
                return {
                    "ok": False,
                    "error": "ingest_inventory_unavailable",
                    "status": status,
                    "detail": payload,
                }
            errors.append({
                "inventory_offset": offset,
                "status": status,
                "error": "ingest_inventory_page_unavailable",
            })
            break

        jobs = payload.get("jobs") if isinstance(payload.get("jobs"), list) else []
        if not jobs:
            break

        jobs_seen += len(jobs)
        for item in jobs:
            if not isinstance(item, dict):
                continue
            job_id = str(item.get("id") or "")
            if not job_id:
                continue
            detail_status, detail = _json_get(
                base + "/api/ingest/jobs/" + urllib.parse.quote(job_id, safe=""),
                timeout=8.0,
            )
            if detail_status != 200 or not isinstance(detail.get("job"), dict):
                errors.append({"job_id": job_id, "status": detail_status})
                continue
            inspected += 1
            registered += _learning_register_job(detail["job"], stats=sync_stats)

        page = payload.get("page") if isinstance(payload.get("page"), dict) else {}
        next_offset = page.get("next_offset")
        if next_offset is None:
            break
        try:
            next_offset = int(next_offset)
        except (TypeError, ValueError):
            next_offset = offset + len(jobs)
        if next_offset <= offset:
            break
        offset = next_offset

    return {
        "ok": True,
        "schema": "MSC-LEARNING-INGEST-SYNC-1.1",
        "requested_limit": limit,
        "jobs_seen": jobs_seen,
        "jobs_inspected": inspected,
        "sources_registered": registered,
        "sources_retired": sync_stats["sources_retired"],
        "sources_retirement_missing": sync_stats["sources_retirement_missing"],
        "observations_outdated": sync_stats["observations_outdated"],
        "errors": errors,
        "authoritative_writes_performed": False,
    }

def notification_router() -> NotificationRouter:
    global _NOTIFICATION_ROUTER
    if _NOTIFICATION_ROUTER is None:
        state_path = cognitive.integrated.master.STATE_DIR / "notification-fabric.json"
        _NOTIFICATION_ROUTER = NotificationRouter(
            state_path,
            lambda payload: connector_admin_request("POST", "/internal/notifications", payload),
        )
    return _NOTIFICATION_ROUTER


def _emit_async(**kwargs) -> None:
    def worker() -> None:
        try:
            notification_router().emit(**kwargs)
        except Exception as exc:
            print(f"[notification-fabric] emit failed: {exc}", flush=True)
    threading.Thread(target=worker, name="msc-notification-emit", daemon=True).start()


def _host_notification_monitor(stop: threading.Event) -> None:
    """Translate durable updater/deployer fault state into deduplicated alerts."""
    router = notification_router()
    update_root = cognitive.integrated.UPDATE_STATE_DIR
    while not stop.is_set():
        try:
            checker = cognitive.integrated._read_json(update_root / "update-status.json") or {}
            deploy = cognitive.integrated._read_json(update_root / "deploy-state.json") or {}

            checker_status = str(checker.get("status") or "").upper()
            checker_value = ":".join([
                checker_status,
                str(checker.get("local_sha") or ""),
                str(checker.get("approved_sha") or ""),
                str(checker.get("detail") or ""),
            ])
            if checker_status in {"ERROR", "DIVERGED", "BLOCKED_DIRTY"}:
                severity = "critical" if checker_status == "ERROR" else "warning"
                title = {
                    "ERROR": "MSC update failed",
                    "DIVERGED": "MSC update channel diverged",
                    "BLOCKED_DIRTY": "MSC automatic update blocked",
                }[checker_status]
                router.emit(
                    event_type=f"update.{checker_status.lower()}",
                    severity=severity,
                    title=title,
                    body=str(checker.get("detail") or checker_status),
                    entity_ref="runtime:update",
                    payload={"status": checker_status, "local_sha": checker.get("local_sha"), "approved_sha": checker.get("approved_sha")},
                    dedupe_key="runtime.update.problem",
                    dedupe_value=checker_value,
                )
            elif checker_status:
                router.remember("runtime.update.problem", checker_value)

            deploy_status = str(deploy.get("status") or "").upper()
            deploy_value = ":".join([
                deploy_status,
                str(deploy.get("deployed_sha") or ""),
                str(deploy.get("deployed_at_utc") or ""),
            ])
            if deploy_status in {"ROLLED_BACK", "ROLLBACK_UNHEALTHY"}:
                router.emit(
                    event_type="deployment.rollback_unhealthy" if deploy_status == "ROLLBACK_UNHEALTHY" else "deployment.rolled_back",
                    severity="critical" if deploy_status == "ROLLBACK_UNHEALTHY" else "warning",
                    title="MSC rollback unhealthy" if deploy_status == "ROLLBACK_UNHEALTHY" else "MSC deployment rolled back",
                    body=("Deployment failed and rollback did not restore Master health." if deploy_status == "ROLLBACK_UNHEALTHY"
                          else "A deployment failed; MSC restored the previous tested runtime."),
                    entity_ref="runtime:deployment",
                    payload={"status": deploy_status, "deployed_sha": deploy.get("deployed_sha")},
                    dedupe_key="runtime.deployment.problem",
                    dedupe_value=deploy_value,
                )
            elif deploy_status:
                router.remember("runtime.deployment.problem", deploy_value)
        except Exception as exc:
            print(f"[notification-fabric] host monitor error: {exc}", flush=True)
        stop.wait(30)


class H(cognitive.H):
    server_version = "MasterSystem/portable-runtime"

    def _send_augmented_page(self, path, scripts: list[str]) -> None:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            self.send_error(404)
            return

        # Route HTML files preserve historical markup for repository context, but
        # the runtime never serves those stale flattened nav links. The current
        # navigation script owns the live menu.
        fallback_nav = (
            '<nav class="mainnav" aria-label="Primary navigation">'
            '<a href="/master/dashboard">Dashboard</a>'
            '<span class="micro">Loading current navigation…</span>'
            '</nav>'
        )
        text = re.sub(
            r'<nav class="mainnav">.*?</nav>',
            fallback_nav,
            text,
            count=1,
            flags=re.IGNORECASE | re.DOTALL,
        )
        tags = "\n".join(f'<script src="{src}"></script>' for src in scripts)
        text = text.replace("</body>", tags + "\n</body>", 1) if "</body>" in text else text + tags
        raw = text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)

    def _redirect(self, location: str, status: int = 302) -> None:
        self.send_response(status)
        self.send_header("Location", location)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _master_route_not_available(self, route: str) -> None:
        payload = {
            "ok": False,
            "error": "msc_route_not_available",
            "route": route,
            "dashboard": "/master/dashboard",
        }
        accept = self.headers.get("Accept", "").lower()
        if "text/html" not in accept:
            return self.json(404, payload)

        safe_route = html.escape(route, quote=True)
        raw = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MSC route unavailable</title>
<link rel="stylesheet" href="/assets/master.css">
</head>
<body data-route="{safe_route}">
<main class="shell">
  <section class="hero">
    <div class="eyebrow">MSC navigation recovery</div>
    <h1>That route is no longer available.</h1>
    <p><code>{safe_route}</code> is not part of the current owner-facing route set. You can return to the previous MSC page or go straight to the dashboard.</p>
    <div class="actions">
      <button class="btn" id="msc-recovery-back" type="button">← Back</button>
      <a class="btn" href="/master/dashboard">Dashboard</a>
    </div>
  </section>
</main>
<script>
(() => {{
  const key='msc-safe-nav-history-v1';
  const back=document.getElementById('msc-recovery-back');
  if(!back)return;
  back.addEventListener('click',()=>{{
    let items=[];
    try{{const parsed=JSON.parse(sessionStorage.getItem(key)||'[]');if(Array.isArray(parsed))items=parsed;}}catch(_err){{}}
    const current=location.pathname+location.search;
    while(items.length && items[items.length-1]===current)items.pop();
    const target=items.pop()||'/master/dashboard';
    sessionStorage.setItem(key,JSON.stringify(items));
    location.assign(target);
  }});
}})();
</script>
</body>
</html>""".encode("utf-8")
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)

    def _serve_canonical_page(self, route: str) -> bool:
        entry = CANONICAL_PAGES.get(route)
        if not entry:
            return False
        page, scripts = entry
        self._send_augmented_page(page, GLOBAL_PAGE_SCRIPTS + list(scripts))
        return True

    def _person_auth_required(self) -> bool:
        return _bool_env("MSC_REQUIRE_PERSON_AUTH", False)

    def _device_role(self) -> str:
        return self.headers.get("X-MSC-Device-Role", "").strip()

    def _device_id(self) -> str:
        return self.headers.get("X-MSC-Device-ID", "").strip()

    def _actor_person_id(self) -> str:
        return self.headers.get("X-MSC-Person-ID", "").strip()

    def _identity_mutation_allowed(self) -> bool:
        if not self._person_auth_required():
            return True
        return bool(self._device_id()) and self._device_role() in {"owner_admin", "owner_mobile"}

    def _identity_denied(self, error: str = "person_authorization_required", **detail) -> None:
        payload = {"ok": False, "error": error}
        payload.update(detail)
        self.json(403, payload)

    def _profile_access(self, target_person_id: str, permission: str) -> dict:
        actor = self._actor_person_id()
        if not self._person_auth_required():
            return {
                "ok": True,
                "actor_person_id": actor or "local-dev",
                "target_person_id": target_person_id,
                "permissions": sorted(IDENTITY_STORE.state().get("permissions") or []),
                "self_access": bool(actor and actor == target_person_id),
                "local_dev_bypass": True,
            }
        if not actor:
            raise PermissionError("authenticated device is not bound to a Human Identity person")
        access = IDENTITY_STORE.access_for(actor, target_person_id)
        if permission not in set(access.get("permissions") or []):
            raise PermissionError(f"profile permission required: {permission}")
        return access

    def _identity_post(self, route: str) -> None:
        if not self._identity_mutation_allowed():
            return self._identity_denied("trusted_person_device_required")
        try:
            body = self._body_json()
            actor = self._actor_person_id()
            device_role = self._device_role()
            if route == "/api/identity/people":
                if self._person_auth_required() and device_role != "owner_admin":
                    return self._identity_denied("owner_admin_device_required_for_person_creation")
                person = IDENTITY_STORE.create_person(
                    body.get("display_name"),
                    body.get("relationship_role") or "household_member",
                    person_id=body.get("person_id"),
                    authority_mode=body.get("authority_mode") or "self_controlled",
                )
                return self.json(201, {"ok": True, **person})
            if route == "/api/identity/relationships":
                source_person_id = str(body.get("source_person_id") or "").strip()
                target_person_id = str(body.get("target_person_id") or "").strip()
                role = str(body.get("role") or "").strip().lower()
                if self._person_auth_required():
                    if not actor:
                        raise PermissionError("device must be bound to a person before relationship grants")
                    target = IDENTITY_STORE.get_person(target_person_id)["person"]
                    self_grant_by_subject = actor == target_person_id
                    guardian_bootstrap = (
                        target.get("authority_mode") == "guardian_managed"
                        and actor == source_person_id
                        and role in {"parent", "guardian", "caregiver"}
                        and device_role == "owner_admin"
                    )
                    existing_admin = IDENTITY_STORE.can(actor, target_person_id, "administer")
                    if not (self_grant_by_subject or guardian_bootstrap or existing_admin):
                        raise PermissionError("only the profile subject or an authorized guardian/admin may grant profile access")
                relationship = IDENTITY_STORE.link_people(
                    source_person_id,
                    target_person_id,
                    role,
                    permissions=body.get("permissions") or ["view"],
                    provenance=body.get("provenance") or (
                        "subject_declared" if actor == target_person_id else "guardian_declared"
                    ),
                )
                return self.json(201, {"ok": True, "relationship": relationship})
            if route == "/api/identity/assertions":
                person_id = str(body.get("person_id") or "").strip()
                evidence_class = str(body.get("evidence_class") or "").strip().lower()
                review_state = body.get("review_state")
                source_actor = body.get("source_actor")
                if self._person_auth_required():
                    if not actor:
                        raise PermissionError("authenticated device is not bound to a Human Identity person")
                    try:
                        access = IDENTITY_STORE.access_for(actor, person_id)
                    except KeyError:
                        raise
                    is_self = bool(access.get("self_access"))
                    source_actor = actor
                    if not is_self and evidence_class in {
                        "self_confirmed", "self_corrected", "first_person_self_attested"
                    }:
                        raise PermissionError("cross-person assertions cannot claim first-person evidence")
                    permissions = set(access.get("permissions") or [])
                    explicit_add = "add" in permissions or "administer" in permissions
                    owner_observation = (
                        device_role == "owner_admin"
                        and evidence_class in {
                            "observed", "inferred", "third_party_reported",
                            "documented_sourced", "historical", "conflicting_unresolved"
                        }
                    )
                    if not is_self and not explicit_add and not owner_observation:
                        raise PermissionError("profile add permission required for this cross-person assertion")
                    if not is_self and owner_observation and not explicit_add:
                        # Owner observations/inferences may be contributed to a
                        # self-controlled profile, but never arrive pre-validated.
                        review_state = "pending"
                    elif not is_self and review_state not in {None, "", "pending"}:
                        if not ("validate" in permissions or "administer" in permissions):
                            raise PermissionError("cross-person assertions require validate permission before non-pending review state")
                        review_state = str(review_state).lower()
                assertion = IDENTITY_STORE.add_assertion(
                    person_id,
                    body.get("subject_key"),
                    body.get("value"),
                    evidence_class,
                    source_actor,
                    source_ref=body.get("source_ref"),
                    confidence=float(body.get("confidence", 0.7)),
                    review_state=review_state,
                    supersedes_id=body.get("supersedes_id"),
                )
                return self.json(201, {"ok": True, "assertion": assertion})
            prefix = "/api/identity/assertions/"
            if route.startswith(prefix) and route.endswith("/review"):
                assertion_id = route[len(prefix):-len("/review")].strip("/")
                if not assertion_id:
                    return self.json(404, {"ok": False, "error": "identity_route_not_found"})
                reviewer = body.get("reviewer")
                correction_evidence_class = "self_corrected"
                if self._person_auth_required():
                    assertion = IDENTITY_STORE.get_assertion(assertion_id)
                    target_person_id = assertion["person_id"]
                    action = str(body.get("action") or "").strip().lower()
                    permission = "correct" if action == "corrected" else "validate"
                    self._profile_access(target_person_id, permission)
                    reviewer = actor
                    if actor != target_person_id:
                        correction_evidence_class = "third_party_reported"
                result = IDENTITY_STORE.review_assertion(
                    assertion_id,
                    body.get("action"),
                    reviewer,
                    note=body.get("note") or "",
                    corrected_value=body.get("corrected_value"),
                    correction_evidence_class=correction_evidence_class,
                )
                return self.json(200, {"ok": True, **result})
            return self.json(404, {"ok": False, "error": "identity_route_not_found"})
        except PermissionError as exc:
            return self.json(403, {"ok": False, "error": "identity_permission_denied", "detail": str(exc),
                                   "actor_person_id": self._actor_person_id() or None})
        except KeyError as exc:
            return self.json(404, {"ok": False, "error": "identity_item_not_found", "detail": str(exc)})
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_identity_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "identity_runtime_error", "detail": str(exc)})

    def _learning_mutation_allowed(self) -> bool:
        if not _bool_env("MSC_REQUIRE_CONNECTOR_ADMIN_ROLE", False):
            return True
        return self.headers.get("X-MSC-Device-Role", "").strip() == "owner_admin"

    def _learning_denied(self) -> None:
        self.json(403, {"ok": False, "error": "owner_admin_device_required_for_learning_mutation"})

    def _learning_post(self, route: str) -> None:
        if not self._learning_mutation_allowed():
            return self._learning_denied()
        try:
            body = self._body_json()
            if route == "/api/learning/sync-ingest":
                return self.json(200, learning_sync_ingest(int(body.get("limit", 1000))))
            if route == "/api/learning/sources":
                source = LEARNING_STORE.register_source(
                    source_kind=body.get("source_kind"),
                    source_ref=body.get("source_ref"),
                    modality=body.get("modality"),
                    person_id=body.get("person_id"),
                    content_sha256=body.get("content_sha256"),
                    authorization_scope=body.get("authorization_scope") or "owner",
                    metadata=body.get("metadata") if isinstance(body.get("metadata"), dict) else {},
                    related_person_ids=body.get("related_person_ids") if isinstance(body.get("related_person_ids"), list) else [],
                )
                return self.json(201, {"ok": True, "source": source})
            if route == "/api/learning/observations":
                observation = LEARNING_STORE.add_observation(
                    source_id=body.get("source_id"),
                    feature_type=body.get("feature_type"),
                    value=body.get("value"),
                    confidence=float(body.get("confidence", 0.5)),
                    derivation_type=body.get("derivation_type"),
                    extractor=body.get("extractor"),
                    review_state=body.get("review_state") or "pending",
                )
                return self.json(201, {"ok": True, "observation": observation})
            prefix = "/api/learning/observations/"
            if route.startswith(prefix) and route.endswith("/review"):
                observation_id = route[len(prefix):-len("/review")].strip("/")
                if not observation_id:
                    return self.json(404, {"ok": False, "error": "learning_route_not_found"})
                observation = LEARNING_STORE.review_observation(
                    observation_id,
                    body.get("action"),
                    body.get("reviewer"),
                    note=body.get("note") or "",
                )
                return self.json(200, {"ok": True, "observation": observation})
            return self.json(404, {"ok": False, "error": "learning_route_not_found"})
        except KeyError as exc:
            return self.json(404, {"ok": False, "error": "learning_item_not_found", "detail": str(exc)})
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_learning_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "learning_runtime_error", "detail": str(exc)})

    def _medical_mutation_allowed(self) -> bool:
        if not _bool_env("MSC_REQUIRE_CONNECTOR_ADMIN_ROLE", False):
            return True
        return self.headers.get("X-MSC-Device-Role", "").strip() == "owner_admin"

    def _medical_denied(self) -> None:
        self.json(403, {"ok": False, "error": "owner_admin_device_required_for_medical_mutation"})

    @staticmethod
    def _require_identity_person(person_id: str) -> None:
        IDENTITY_STORE.get_person(str(person_id or "").strip())

    def _medical_post(self, route: str) -> None:
        if not self._medical_mutation_allowed():
            return self._medical_denied()
        try:
            body = self._body_json()
            if route == "/api/medical/events":
                self._require_identity_person(body.get("person_id"))
                event = MEDICAL_STORE.add_event(
                    person_id=body.get("person_id"),
                    event_type=body.get("event_type"),
                    title=body.get("title"),
                    data=body.get("data") if isinstance(body.get("data"), dict) else {},
                    event_at=body.get("event_at"),
                    source_kind=body.get("source_kind") or "manual",
                    source_ref=body.get("source_ref"),
                    provider=provider,
                    confidence=float(body.get("confidence", 1.0)),
                    status=body.get("status") or "active",
                    supersedes_id=body.get("supersedes_id"),
                    created_by=body.get("created_by") or "owner-admin",
                )
                return self.json(201, {"ok": True, "event": event})
            if route == "/api/medical/access-grants":
                self._require_identity_person(body.get("subject_person_id"))
                self._require_identity_person(body.get("grantee_person_id"))
                grant = MEDICAL_STORE.grant_access(
                    subject_person_id=body.get("subject_person_id"),
                    grantee_person_id=body.get("grantee_person_id"),
                    scope=body.get("scope") or "medical",
                    permissions=body.get("permissions") or ["view"],
                    provenance=body.get("provenance") or "owner_declared",
                    actor=body.get("actor") or "owner-admin",
                )
                return self.json(201, {"ok": True, "grant": grant})
            prefix = "/api/medical/events/"
            if route.startswith(prefix) and route.endswith("/correct"):
                event_id = route[len(prefix):-len("/correct")].strip("/")
                if not event_id:
                    return self.json(404, {"ok": False, "error": "medical_route_not_found"})
                result = MEDICAL_STORE.correct_event(
                    event_id,
                    corrected_title=body.get("title") or "",
                    corrected_data=body.get("data") if isinstance(body.get("data"), dict) else None,
                    actor=body.get("actor") or "owner-admin",
                    note=body.get("note") or "",
                )
                return self.json(200, {"ok": True, **result})
            if route.startswith(prefix) and route.endswith("/attachments"):
                event_id = route[len(prefix):-len("/attachments")].strip("/")
                if not event_id:
                    return self.json(404, {"ok": False, "error": "medical_route_not_found"})
                attachment = MEDICAL_STORE.add_attachment(
                    event_id,
                    artifact_ref=body.get("artifact_ref"),
                    media_type=body.get("media_type"),
                    content_sha256=body.get("content_sha256"),
                    source_ref=body.get("source_ref"),
                    actor=body.get("actor") or "owner-admin",
                )
                return self.json(201, {"ok": True, "attachment": attachment})
            return self.json(404, {"ok": False, "error": "medical_route_not_found"})
        except KeyError as exc:
            return self.json(404, {"ok": False, "error": "medical_identity_or_event_not_found", "detail": str(exc)})
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_medical_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "medical_runtime_error", "detail": str(exc)})

    def _generation_mutation_allowed(self) -> bool:
        if not _bool_env("MSC_REQUIRE_CONNECTOR_ADMIN_ROLE", False):
            return True
        return self.headers.get("X-MSC-Device-Role", "").strip() == "owner_admin"

    def _generation_denied(self) -> None:
        self.json(403, {"ok": False, "error": "owner_admin_device_required_for_generation_mutation"})

    def _generation_post(self, route: str) -> None:
        if not self._generation_mutation_allowed():
            return self._generation_denied()
        try:
            body = self._body_json()
            if route == "/api/generation/jobs":
                person_ids = body.get("person_ids") or []
                if isinstance(person_ids, str):
                    person_ids = [x.strip() for x in person_ids.split(",") if x.strip()]
                if not isinstance(person_ids, list):
                    raise ValueError("person_ids must be a list or comma-separated string")
                context = generation_context(person_ids)
                provider = body.get("provider")
                if provider:
                    generation_provider_registry().get(provider, body.get("generator_kind"))
                job = GENERATION_STORE.create_job(
                    generator_kind=body.get("generator_kind"),
                    prompt=body.get("prompt"),
                    adult_mode=bool(body.get("adult_mode", False)),
                    subjects=body.get("subjects") if isinstance(body.get("subjects"), list) else [],
                    person_ids=person_ids,
                    style=body.get("style") if isinstance(body.get("style"), dict) else {},
                    context=context,
                    created_by=body.get("created_by") or "owner-admin",
                    provider=body.get("provider"),
                )
                return self.json(201, {"ok": True, "job": job})
            prefix = "/api/generation/jobs/"
            if route.startswith(prefix) and route.endswith("/execute"):
                job_id = route[len(prefix):-len("/execute")].strip("/")
                if not job_id:
                    return self.json(404, {"ok": False, "error": "generation_route_not_found"})
                job = GENERATION_STORE.get_job(job_id)
                actor = body.get("actor") or "owner-admin"
                if not job.get("provider"):
                    raise ValueError("generation job has no configured provider")
                GENERATION_STORE.set_status(job_id, "running", actor)
                try:
                    result = generation_provider_registry().execute(job)
                except ValueError as exc:
                    GENERATION_STORE.set_status(job_id, "failed", actor, error=str(exc))
                    return self.json(400, {"ok": False, "error": "generation_provider_configuration_error", "detail": str(exc)})
                except GenerationProviderError as exc:
                    GENERATION_STORE.set_status(job_id, "failed", actor, error=str(exc))
                    return self.json(502, {"ok": False, "error": "generation_provider_execution_error", "detail": str(exc)})
                completed = GENERATION_STORE.set_status(
                    job_id,
                    "completed",
                    actor,
                    output_refs=result["output_refs"],
                    error=None,
                )
                return self.json(200, {"ok": True, "job": completed, "provider_result": result})
            if route.startswith(prefix) and route.endswith("/status"):
                job_id = route[len(prefix):-len("/status")].strip("/")
                if not job_id:
                    return self.json(404, {"ok": False, "error": "generation_route_not_found"})
                job = GENERATION_STORE.set_status(
                    job_id,
                    body.get("status"),
                    body.get("actor") or "owner-admin",
                    output_refs=body.get("output_refs") if isinstance(body.get("output_refs"), list) else None,
                    error=body.get("error"),
                )
                return self.json(200, {"ok": True, "job": job})
            return self.json(404, {"ok": False, "error": "generation_route_not_found"})
        except KeyError as exc:
            return self.json(404, {"ok": False, "error": "generation_item_or_person_not_found", "detail": str(exc)})
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_generation_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "generation_runtime_error", "detail": str(exc)})

    def _migration_post(self, route: str) -> None:
        if not self._connector_admin_allowed():
            return self._connector_admin_denied()
        try:
            body = self._body_json()
            if route == "/api/migrations/translate":
                mapping = body.get("mapping") if isinstance(body.get("mapping"), dict) else {}
                preview = IdentitySourceTranslator(migration_source_discovery()).translate(
                    body.get("source_id"),
                    mapping,
                )
                return self.json(200, preview)
            if route == "/api/migrations/plans":
                plan = MIGRATION_STORE.create_identity_plan(
                    body.get("bundle"),
                    body.get("actor") or "owner-admin",
                )
                return self.json(201, {"ok": True, "plan": plan})
            prefix = "/api/migrations/plans/"
            if route.startswith(prefix):
                tail = route[len(prefix):]
                plan_id, sep, action = tail.partition("/")
                if not sep or not plan_id:
                    return self.json(404, {"ok": False, "error": "migration_route_not_found"})
                actor = body.get("actor") or "owner-admin"
                if action == "approve":
                    plan = MIGRATION_STORE.approve(
                        plan_id, actor, body.get("expected_sha256")
                    )
                elif action == "apply":
                    plan = MIGRATION_STORE.apply_identity_plan(plan_id, IDENTITY_STORE, actor)
                elif action == "rollback":
                    plan = MIGRATION_STORE.rollback_identity_plan(plan_id, IDENTITY_STORE, actor)
                elif action == "cancel":
                    plan = MIGRATION_STORE.cancel(plan_id, actor, note=body.get("note") or "")
                else:
                    return self.json(404, {"ok": False, "error": "migration_route_not_found"})
                return self.json(200, {"ok": True, "plan": plan})
            return self.json(404, {"ok": False, "error": "migration_route_not_found"})
        except KeyError as exc:
            return self.json(404, {"ok": False, "error": "migration_plan_not_found", "detail": str(exc)})
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_migration_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "migration_runtime_error", "detail": str(exc)})

    def _connector_admin_allowed(self) -> bool:
        if not _bool_env("MSC_REQUIRE_CONNECTOR_ADMIN_ROLE", False):
            return True
        return self.headers.get("X-MSC-Device-Role", "").strip() == "owner_admin"

    def _connector_admin_denied(self) -> None:
        self.json(403, {"ok": False, "error": "owner_admin_device_required"})

    def _connector_admin_post(self, route: str) -> None:
        if not self._connector_admin_allowed():
            return self._connector_admin_denied()
        try:
            body = self._body_json()
        except Exception as exc:
            return self.json(400, {"ok": False, "error": "invalid_connector_admin_request", "detail": str(exc)})
        if route == "/api/connector-admin/enrollments":
            status, payload = connector_admin_request("POST", "/internal/enrollments", body)
            return self.json(status, payload)
        if route == "/api/connector-admin/notifications":
            status, payload = connector_admin_request("POST", "/internal/notifications", body)
            return self.json(status, payload)
        prefix = "/api/connector-admin/devices/"
        if route.startswith(prefix):
            tail = route[len(prefix):]
            device_id, sep, action = tail.partition("/")
            if not sep or action not in {"approve", "revoke", "bind-person", "clear-person"} or not device_id:
                return self.json(404, {"ok": False, "error": "connector_admin_route_not_found"})
            if action == "bind-person":
                person_id = str(body.get("person_id") or "").strip()
                if not person_id:
                    return self.json(400, {"ok": False, "error": "person_id_required"})
                try:
                    IDENTITY_STORE.get_person(person_id)
                except KeyError:
                    return self.json(404, {"ok": False, "error": "identity_person_not_found"})
            safe_id = urllib.parse.quote(device_id, safe="")
            status, payload = connector_admin_request("POST", f"/internal/devices/{safe_id}/{action}", body)
            return self.json(status, payload)
        return self.json(404, {"ok": False, "error": "connector_admin_route_not_found"})

    def _relay(self, status: int, content_type: str | None, raw: bytes) -> None:
        if 200 <= int(status) < 300 and "json" in str(content_type or "application/json").lower():
            route = urllib.parse.urlparse(self.path).path.rstrip("/") or "/"
            if _ingest_response_may_complete_sources(self.command, route):
                try:
                    payload = json.loads(raw.decode("utf-8"))
                    if isinstance(payload, dict):
                        _handle_ingest_completion_async(route, payload)
                except Exception as exc:
                    print(f"[ingest-completion] response parse failed: {exc}", flush=True)
        return super()._relay(status, content_type, raw)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path.rstrip("/") or "/"

        # /msc is the stable client entrypoint. /master is retained only as a
        # compatibility alias and immediately lands on the canonical dashboard.
        if route in {"/", "/master"}:
            return self._redirect("/master/dashboard")
        if route == "/msc":
            return self._send_augmented_page(cognitive.integrated.DASHBOARD_PAGE, GLOBAL_PAGE_SCRIPTS + DASHBOARD_SCRIPTS)

        if route == "/master/migrations" and not self._connector_admin_allowed():
            return self._connector_admin_denied()
        if self._serve_canonical_page(route):
            return

        if route == "/master/remote":
            return self._send_augmented_page(REMOTE_PAGE, GLOBAL_PAGE_SCRIPTS)
        if route == "/master/notifications":
            return self._send_augmented_page(NOTIFICATIONS_PAGE, GLOBAL_PAGE_SCRIPTS)
        if route == "/master/connector":
            if not self._connector_admin_allowed():
                return self._connector_admin_denied()
            return self._send_augmented_page(CONNECTOR_PAGE, GLOBAL_PAGE_SCRIPTS)
        if parsed.path == "/api/remote/status":
            return self.json(200, remote_status())
        if parsed.path == "/api/migrations/state":
            if not self._connector_admin_allowed():
                return self._connector_admin_denied()
            return self.json(200, MIGRATION_STORE.state())
        if parsed.path == "/api/migrations/sources":
            if not self._connector_admin_allowed():
                return self._connector_admin_denied()
            query = urllib.parse.parse_qs(parsed.query)
            try:
                max_files = int((query.get("max_files") or ["500"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_migration_source_limit"})
            try:
                return self.json(200, migration_source_inventory(max_files=max_files))
            except (TypeError, ValueError) as exc:
                return self.json(400, {"ok": False, "error": "invalid_migration_source_configuration", "detail": str(exc)})
        if route.startswith("/api/migrations/plans/"):
            if not self._connector_admin_allowed():
                return self._connector_admin_denied()
            plan_id = urllib.parse.unquote(route[len("/api/migrations/plans/"):])
            try:
                return self.json(200, {"ok": True, "plan": MIGRATION_STORE.get_plan(plan_id)})
            except KeyError:
                return self.json(404, {"ok": False, "error": "migration_plan_not_found"})
        if parsed.path == "/api/runtime/data-readiness":
            return self.json(200, data_readiness())
        if parsed.path == "/api/identity/state":
            payload = IDENTITY_STORE.state()
            payload["session_actor"] = {
                "person_id": self._actor_person_id() or None,
                "device_id": self._device_id() or None,
                "device_role": self._device_role() or None,
                "person_auth_required": self._person_auth_required(),
            }
            return self.json(200, payload)
        if parsed.path == "/api/identity/me":
            actor = self._actor_person_id()
            if not actor:
                return self.json(200, {
                    "ok": True,
                    "person_id": None,
                    "bound": False,
                    "device_id": self._device_id() or None,
                    "device_role": self._device_role() or None,
                    "person_auth_required": self._person_auth_required(),
                })
            try:
                person = IDENTITY_STORE.get_person(actor)
            except KeyError:
                return self.json(409, {
                    "ok": False,
                    "error": "bound_identity_person_not_found",
                    "person_id": actor,
                })
            return self.json(200, {
                "ok": True,
                "bound": True,
                "person_id": actor,
                "device_id": self._device_id() or None,
                "device_role": self._device_role() or None,
                **person,
            })
        if parsed.path == "/api/identity/access":
            query = urllib.parse.parse_qs(parsed.query)
            target = (query.get("person_id") or [""])[0]
            if not target:
                return self.json(400, {"ok": False, "error": "person_id_required"})
            actor = self._actor_person_id()
            if not actor:
                return self.json(200, {
                    "ok": True,
                    "bound": False,
                    "actor_person_id": None,
                    "target_person_id": target,
                    "permissions": [] if self._person_auth_required() else sorted(IDENTITY_STORE.state().get("permissions") or []),
                    "person_auth_required": self._person_auth_required(),
                })
            try:
                access = IDENTITY_STORE.access_for(actor, target)
                access["bound"] = True
                access["person_auth_required"] = self._person_auth_required()
                return self.json(200, access)
            except KeyError:
                return self.json(404, {"ok": False, "error": "identity_person_not_found"})
        if parsed.path == "/api/learning/state":
            query = urllib.parse.parse_qs(parsed.query)
            try:
                limit = int((query.get("limit") or ["100"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_learning_limit"})
            return self.json(200, LEARNING_STORE.state(limit=limit))
        if parsed.path == "/api/learning/context":
            query = urllib.parse.parse_qs(parsed.query)
            person_id = (query.get("person_id") or [None])[0]
            try:
                limit = int((query.get("limit") or ["100"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_learning_limit"})
            return self.json(200, LEARNING_STORE.context(person_id=person_id, limit=limit))
        if parsed.path == "/api/medical/state":
            return self.json(200, MEDICAL_STORE.state())
        if parsed.path == "/api/generation/providers":
            return self.json(200, generation_provider_registry().state())
        if parsed.path == "/api/generation/state":
            query = urllib.parse.parse_qs(parsed.query)
            try:
                limit = int((query.get("limit") or ["100"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_generation_limit"})
            return self.json(200, GENERATION_STORE.state(limit=limit))
        if parsed.path == "/api/medical/timeline":
            query = urllib.parse.parse_qs(parsed.query)
            person_id = (query.get("person_id") or [""])[0]
            if not person_id:
                return self.json(400, {"ok": False, "error": "person_id_required"})
            try:
                self._require_identity_person(person_id)
                limit = int((query.get("limit") or ["200"])[0])
                return self.json(200, MEDICAL_STORE.timeline(person_id, limit=limit))
            except KeyError:
                return self.json(404, {"ok": False, "error": "identity_person_not_found"})
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_medical_limit"})
        if route.startswith("/api/medical/events/"):
            event_id = urllib.parse.unquote(route[len("/api/medical/events/"):])
            try:
                return self.json(200, {"ok": True, "event": MEDICAL_STORE.get_event(event_id)})
            except KeyError:
                return self.json(404, {"ok": False, "error": "medical_event_not_found"})
        if route.startswith("/api/generation/jobs/"):
            job_id = urllib.parse.unquote(route[len("/api/generation/jobs/"):])
            try:
                return self.json(200, {"ok": True, "job": GENERATION_STORE.get_job(job_id)})
            except KeyError:
                return self.json(404, {"ok": False, "error": "generation_job_not_found"})
        if parsed.path == "/api/identity/profile":
            query = urllib.parse.parse_qs(parsed.query)
            person_id = (query.get("person_id") or [""])[0]
            if not person_id:
                return self.json(400, {"ok": False, "error": "person_id_required"})
            try:
                return self.json(200, IDENTITY_STORE.resolved_profile(person_id))
            except KeyError:
                return self.json(404, {"ok": False, "error": "identity_person_not_found"})
        if route.startswith("/api/identity/people/"):
            person_id = urllib.parse.unquote(route[len("/api/identity/people/"):])
            try:
                return self.json(200, {"ok": True, **IDENTITY_STORE.get_person(person_id)})
            except KeyError:
                return self.json(404, {"ok": False, "error": "identity_person_not_found"})
        if route.startswith("/api/identity/assertions/"):
            assertion_id = urllib.parse.unquote(route[len("/api/identity/assertions/"):])
            try:
                return self.json(200, {"ok": True, "assertion": IDENTITY_STORE.get_assertion(assertion_id)})
            except KeyError:
                return self.json(404, {"ok": False, "error": "identity_assertion_not_found"})
        if parsed.path == "/api/connector-admin/state":
            if not self._connector_admin_allowed():
                return self._connector_admin_denied()
            status, payload = connector_admin_request("GET", "/internal/status")
            return self.json(status, payload)

        # Critical migration guard: never let an unknown/legacy /master route
        # fall through to server.py's generic SPA. That behavior made old
        # project shells look like live MSC modules and broke navigation.
        if route.startswith("/master/"):
            return self._master_route_not_available(route)
        return super().do_GET()

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path.rstrip("/") or "/"
        if route.startswith("/api/connector-admin/"):
            return self._connector_admin_post(route)
        if route.startswith("/api/identity/"):
            return self._identity_post(route)
        if route.startswith("/api/learning/"):
            return self._learning_post(route)
        if route.startswith("/api/medical/"):
            return self._medical_post(route)
        if route.startswith("/api/generation/"):
            return self._generation_post(route)
        if route.startswith("/api/migrations/"):
            return self._migration_post(route)
        return super().do_POST()


if __name__ == "__main__":
    host = os.environ.get("MASTER_HOST", "0.0.0.0")
    port = int(os.environ.get("MASTER_PORT", "8000"))
    print(f"MSC portable runtime: http://{host}:{port}/msc")
    print(f"Dashboard: http://{host}:{port}/master/dashboard")
    print(f"Remote access: http://{host}:{port}/master/remote")
    print(f"Secure Connector admin: http://{host}:{port}/master/connector")
    print(f"Notifications: http://{host}:{port}/master/notifications")
    stop = threading.Event()
    monitor = threading.Thread(target=_host_notification_monitor, args=(stop,), name="msc-host-notification-monitor", daemon=True)
    monitor.start()
    try:
        ThreadingHTTPServer((host, port), H).serve_forever()
    finally:
        stop.set()
