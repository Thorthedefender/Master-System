"""Execution bridge for an approved Learning Thor migration plan.

The Migration Center never opens ingest-owned databases. Execution revalidates
the hash-locked package inventory, then streams the original read-only ZIP to
the normal Ingest upload API with a real Content-Length. Ingest remains
responsible for unpacking, member SHA verification, classification, workflow,
native projection callbacks, review, and downstream handoff.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from services.migrations.msc_learning_thor_translation import (
    LearningThorSourceTranslator,
)
from services.migrations.msc_source_discovery import MigrationSourceDiscovery


class LearningThorMigrationExecutionError(RuntimeError):
    pass


def _source_path(
    discovery: MigrationSourceDiscovery,
    source_id: str,
) -> tuple[Path, dict[str, Any]]:
    translator = LearningThorSourceTranslator(discovery)
    return translator._resolve(source_id)  # same containment/symlink checks as preview


def execute_learning_thor_migration(
    plan: dict[str, Any],
    discovery: MigrationSourceDiscovery,
    ingest_base: str,
    *,
    timeout: float = 3600.0,
) -> dict[str, Any]:
    if str(plan.get("migration_type") or "") != "learning_thor":
        raise ValueError("plan is not a Learning Thor migration")
    if str(plan.get("status") or "") not in {"approved", "failed"}:
        raise ValueError("Learning Thor plan must be approved before execution or retry")

    bundle = plan.get("bundle") if isinstance(plan.get("bundle"), dict) else {}
    source = bundle.get("source") if isinstance(bundle.get("source"), dict) else {}
    source_id = str(source.get("source_id") or "").strip()
    if not source_id:
        raise ValueError("Learning Thor plan has no source_id")

    translator = LearningThorSourceTranslator(discovery)
    try:
        fresh = translator.translate(source_id)
    except (KeyError, OSError, ValueError) as exc:
        raise LearningThorMigrationExecutionError(
            "Learning Thor source no longer matches the approved discovery record: "
            + str(exc)
        ) from exc
    if fresh["bundle_sha256"] != plan.get("bundle_sha256"):
        raise LearningThorMigrationExecutionError(
            "Learning Thor source inventory changed after plan approval"
        )

    path, candidate = _source_path(discovery, source_id)
    size_bytes = path.stat().st_size
    expected_size = int(source.get("size_bytes") or 0)
    if expected_size and expected_size != size_bytes:
        raise LearningThorMigrationExecutionError(
            f"Learning Thor source size changed after approval: {size_bytes} != {expected_size}"
        )

    base = str(ingest_base or "").strip().rstrip("/")
    if not base:
        raise ValueError("ingest_base is required")
    query = urllib.parse.urlencode(
        {
            "filename": path.name,
            "relative_path": path.name,
            "source_project": "Learning Thor",
        }
    )
    url = f"{base}/api/ingest/upload?{query}"
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/octet-stream",
        "Content-Length": str(size_bytes),
        "User-Agent": "MSC-Migration/learning-thor",
    }

    try:
        with path.open("rb") as body:
            request = urllib.request.Request(
                url,
                data=body,
                method="POST",
                headers=headers,
            )
            with urllib.request.urlopen(request, timeout=max(30.0, float(timeout))) as response:
                status = int(response.status)
                payload = json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8") or "{}")
        except Exception:
            payload = {}
        detail = payload.get("detail") or payload.get("error") or str(exc)
        raise LearningThorMigrationExecutionError(
            f"Ingest rejected Learning Thor migration upload ({exc.code}): {detail}"
        ) from exc
    except Exception as exc:
        if isinstance(exc, LearningThorMigrationExecutionError):
            raise
        raise LearningThorMigrationExecutionError(
            f"Learning Thor migration upload failed: {exc}"
        ) from exc

    if status not in {200, 201} or not isinstance(payload, dict):
        raise LearningThorMigrationExecutionError(
            f"unexpected Learning Thor ingest response: HTTP {status}"
        )
    job = payload.get("job") if isinstance(payload.get("job"), dict) else {}
    if not str(job.get("id") or "").strip():
        raise LearningThorMigrationExecutionError(
            "Learning Thor ingest accepted bytes but returned no job id"
        )

    return {
        **payload,
        "migration_source": {
            "source_id": source_id,
            "relative_path": candidate.get("relative_path"),
            "size_bytes": size_bytes,
            "bundle_sha256": fresh["bundle_sha256"],
        },
        "execution": {
            "transport": "stream_to_ingest_api",
            "source_read_only": True,
            "ingest_owns_runtime_state": True,
            "raw_bytes_buffered_in_master": False,
        },
    }
