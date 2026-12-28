#!/usr/bin/env python3
"""Read-only cross-store acceptance check for a clean MSC ingest run.

Native MSC completion is authoritative. Optional external adapters are audited
separately and are only required when --require-external is supplied.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from contextlib import closing, contextmanager
from collections import Counter
from pathlib import Path
from typing import Any


CORE_PROJECTIONS = {
    "evidence": "stored",
    "learning": "source_registered",
    "memory_provenance": "stored",
}
EXTERNAL_FAILURE_STATES = {"FAILED", "VALIDATION_FAILED"}


@contextmanager
def _read_only_db(path: Path):
    # Do not create databases or write to live native stores during acceptance.
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as con:
        con.execute("PRAGMA query_only=ON")
        yield con


def _load_json(raw: str | None) -> dict[str, Any]:
    try:
        value = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def _table_exists(con: sqlite3.Connection, table: str) -> bool:
    return con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone() is not None


def _learning_source_state(
    learning_db: Path,
    job_id: str,
    artifact_ids: set[str],
) -> dict[str, Any] | None:
    if not learning_db.is_file():
        return None
    sources: dict[str, str] = {}
    sorted_ids = sorted(artifact_ids)
    chunk_size = 400
    with _read_only_db(learning_db) as con:
        con.row_factory = sqlite3.Row
        try:
            for start in range(0, len(sorted_ids), chunk_size):
                chunk = sorted_ids[start:start + chunk_size]
                if not chunk:
                    continue
                placeholders = ",".join("?" for _ in chunk)
                rows = con.execute(
                    f"""
                    SELECT source_ref,status,metadata_json
                    FROM sources
                    WHERE source_kind='ingest_artifact'
                      AND source_ref IN ({placeholders})
                    """,
                    tuple(chunk),
                ).fetchall()
                for row in rows:
                    source_ref = str(row["source_ref"] or "")
                    metadata = _load_json(row["metadata_json"])
                    if str(metadata.get("job_id") or "") != job_id:
                        continue
                    sources[source_ref] = str(row["status"] or "")
        except sqlite3.Error:
            return None
    active = {
        source_ref
        for source_ref, status in sources.items()
        if status == "registered"
    }
    return {
        "total": len(sources),
        "active": len(active),
        "active_ids": active,
        "statuses": sources,
    }


def _memory_state(
    memory_db: Path,
    artifact_ids: set[str],
) -> dict[str, Any] | None:
    if not memory_db.is_file():
        return None
    matched: dict[str, str] = {}
    sorted_ids = sorted(artifact_ids)
    chunk_size = 400
    with _read_only_db(memory_db) as con:
        con.row_factory = sqlite3.Row
        try:
            for start in range(0, len(sorted_ids), chunk_size):
                chunk = sorted_ids[start:start + chunk_size]
                if not chunk:
                    continue
                placeholders = ",".join("?" for _ in chunk)
                rows = con.execute(
                    f"""
                    SELECT source_ref,status
                    FROM memories
                    WHERE source_kind='ingest_artifact'
                      AND kind='provenance'
                      AND source_ref IN ({placeholders})
                    """,
                    tuple(chunk),
                ).fetchall()
                for row in rows:
                    matched[str(row["source_ref"] or "")] = str(
                        row["status"] or ""
                    )
        except sqlite3.Error:
            return None
    active = {
        source_ref
        for source_ref, status in matched.items()
        if status == "active"
    }
    return {
        "total": len(matched),
        "active": len(active),
        "active_ids": active,
        "statuses": matched,
    }


def _memory_extracted_state(
    memory_db: Path,
    artifact_ids: set[str],
) -> dict[str, Any] | None:
    if not memory_db.is_file():
        return None
    matched: dict[str, str] = {}
    sorted_ids = sorted(artifact_ids)
    chunk_size = 400
    with _read_only_db(memory_db) as con:
        con.row_factory = sqlite3.Row
        try:
            for start in range(0, len(sorted_ids), chunk_size):
                chunk = sorted_ids[start:start + chunk_size]
                if not chunk:
                    continue
                placeholders = ",".join("?" for _ in chunk)
                rows = con.execute(
                    f"""
                    SELECT source_ref,status
                    FROM memories
                    WHERE source_kind='ingest_artifact_content'
                      AND source_ref IN ({placeholders})
                    """,
                    tuple(chunk),
                ).fetchall()
                for row in rows:
                    matched[str(row["source_ref"] or "")] = str(
                        row["status"] or ""
                    )
        except sqlite3.Error:
            return None
    active = {
        source_ref
        for source_ref, status in matched.items()
        if status == "active"
    }
    return {
        "total": len(matched),
        "active": len(active),
        "active_ids": active,
        "statuses": matched,
    }


def _world_source_state(
    world_db: Path,
    artifact_ids: set[str],
) -> dict[str, Any] | None:
    if not world_db.is_file():
        return None
    matched: set[str] = set()
    sorted_ids = sorted(artifact_ids)
    chunk_size = 400
    with _read_only_db(world_db) as con:
        con.row_factory = sqlite3.Row
        try:
            for start in range(0, len(sorted_ids), chunk_size):
                chunk = sorted_ids[start:start + chunk_size]
                if not chunk:
                    continue
                placeholders = ",".join("?" for _ in chunk)
                rows = con.execute(
                    f"""
                    SELECT source_ref
                    FROM world_entities
                    WHERE kind='source_artifact'
                      AND source_kind='ingest_artifact'
                      AND source_ref IN ({placeholders})
                    """,
                    tuple(chunk),
                ).fetchall()
                matched.update(str(row["source_ref"] or "") for row in rows)
        except sqlite3.Error:
            return None
    return {
        "total": len(matched),
        "artifact_ids": matched,
    }


def _identity_mention_state(
    identity_db: Path,
    artifact_ids: set[str],
) -> dict[str, Any] | None:
    if not identity_db.is_file():
        return None
    counts: dict[str, int] = {}
    sorted_ids = sorted(artifact_ids)
    chunk_size = 400
    with _read_only_db(identity_db) as con:
        con.row_factory = sqlite3.Row
        try:
            for start in range(0, len(sorted_ids), chunk_size):
                chunk = sorted_ids[start:start + chunk_size]
                if not chunk:
                    continue
                placeholders = ",".join("?" for _ in chunk)
                rows = con.execute(
                    f"""
                    SELECT source_ref,COUNT(*) AS mention_count
                    FROM person_mentions
                    WHERE source_kind='ingest_artifact'
                      AND source_ref IN ({placeholders})
                    GROUP BY source_ref
                    """,
                    tuple(chunk),
                ).fetchall()
                for row in rows:
                    counts[str(row["source_ref"] or "")] = int(
                        row["mention_count"] or 0
                    )
        except sqlite3.Error:
            return None
    return {
        "total": sum(counts.values()),
        "artifact_ids": set(counts),
        "counts_by_artifact": counts,
    }


def _projection_state(
    projection_db: Path,
    artifact_ids: set[str],
) -> dict[str, Any] | None:
    if not projection_db.is_file():
        return None
    if not artifact_ids:
        return {
            "evidence_ids": set(),
            "core_complete_ids": set(),
            "by_artifact": {},
        }

    evidence_ids: set[str] = set()
    by_artifact: dict[str, dict[str, str]] = {
        artifact_id: {} for artifact_id in artifact_ids
    }
    sorted_ids = sorted(artifact_ids)
    chunk_size = 400
    with _read_only_db(projection_db) as con:
        con.row_factory = sqlite3.Row
        try:
            for start in range(0, len(sorted_ids), chunk_size):
                chunk = sorted_ids[start:start + chunk_size]
                placeholders = ",".join("?" for _ in chunk)
                params = tuple(chunk)
                evidence_rows = con.execute(
                    f"""
                    SELECT artifact_id
                    FROM ingest_evidence
                    WHERE artifact_id IN ({placeholders})
                    """,
                    params,
                ).fetchall()
                projection_rows = con.execute(
                    f"""
                    SELECT artifact_id,destination,status
                    FROM ingest_projections
                    WHERE artifact_id IN ({placeholders})
                    """,
                    params,
                ).fetchall()
                evidence_ids.update(
                    str(row["artifact_id"]) for row in evidence_rows
                )
                for row in projection_rows:
                    artifact_id = str(row["artifact_id"])
                    by_artifact.setdefault(artifact_id, {})[
                        str(row["destination"])
                    ] = str(row["status"])
        except sqlite3.Error:
            return None

    core_complete_ids = {
        artifact_id
        for artifact_id, destinations in by_artifact.items()
        if artifact_id in evidence_ids
        and all(
            destinations.get(destination) == expected
            for destination, expected in CORE_PROJECTIONS.items()
        )
    }
    return {
        "evidence_ids": evidence_ids,
        "core_complete_ids": core_complete_ids,
        "by_artifact": by_artifact,
    }


def _workflow_state(
    con: sqlite3.Connection,
    artifact_ids: set[str],
) -> dict[str, Any] | None:
    if not _table_exists(con, "artifact_workflow"):
        return None
    if not artifact_ids:
        return {
            "by_artifact": {},
            "completed_ids": set(),
            "unfinished_ids": set(),
            "dead_letter_ids": set(),
        }

    by_artifact: dict[str, dict[str, Any]] = {}
    sorted_ids = sorted(artifact_ids)
    chunk_size = 400
    for start in range(0, len(sorted_ids), chunk_size):
        chunk = sorted_ids[start:start + chunk_size]
        placeholders = ",".join("?" for _ in chunk)
        rows = con.execute(
            f"""
            SELECT artifact_id,stage,work_state,pass_no,recycle_count,max_recycles
            FROM artifact_workflow
            WHERE artifact_id IN ({placeholders})
            """,
            tuple(chunk),
        ).fetchall()
        for row in rows:
            by_artifact[str(row["artifact_id"])] = {
                "stage": str(row["stage"] or ""),
                "work_state": str(row["work_state"] or ""),
                "pass_no": int(row["pass_no"] or 1),
                "recycle_count": int(row["recycle_count"] or 0),
                "max_recycles": int(row["max_recycles"] or 0),
            }

    completed_ids = {
        artifact_id
        for artifact_id, item in by_artifact.items()
        if item["work_state"] == "completed"
    }
    dead_letter_ids = {
        artifact_id
        for artifact_id, item in by_artifact.items()
        if item["work_state"] == "dead_letter"
    }
    return {
        "by_artifact": by_artifact,
        "completed_ids": completed_ids,
        "unfinished_ids": set(artifact_ids) - completed_ids,
        "dead_letter_ids": dead_letter_ids,
    }


def _native_candidate_review_state(
    master_root: Path,
    artifact_ids: set[str],
) -> dict[str, Any]:
    domains = {
        "financial": master_root / "financial-node.sqlite3",
        "medical": master_root / "medical-node.sqlite3",
        "calendar": master_root / "calendar-node.sqlite3",
        "relational": master_root / "relational-calibration.sqlite3",
    }
    pending_by_domain: dict[str, int] = {}
    pending_ids_by_domain: dict[str, set[str]] = {}
    sorted_ids = sorted(artifact_ids)
    chunk_size = 400

    for domain, db_path in domains.items():
        pending_ids: set[str] = set()
        if db_path.is_file() and sorted_ids:
            with _read_only_db(db_path) as con:
                con.row_factory = sqlite3.Row
                if _table_exists(con, "ingest_artifact_candidates"):
                    columns = {
                        str(row["name"])
                        for row in con.execute(
                            "PRAGMA table_info(ingest_artifact_candidates)"
                        ).fetchall()
                    }
                    source_clause = (
                        " AND source_state='active'"
                        if "source_state" in columns
                        else ""
                    )
                    for start in range(0, len(sorted_ids), chunk_size):
                        chunk = sorted_ids[start:start + chunk_size]
                        placeholders = ",".join("?" for _ in chunk)
                        rows = con.execute(
                            f"""
                            SELECT artifact_id
                            FROM ingest_artifact_candidates
                            WHERE artifact_id IN ({placeholders})
                              AND status='pending'
                              {source_clause}
                            """,
                            tuple(chunk),
                        ).fetchall()
                        pending_ids.update(
                            str(row["artifact_id"]) for row in rows
                        )
        pending_ids_by_domain[domain] = pending_ids
        pending_by_domain[domain] = len(pending_ids)

    return {
        "pending": sum(pending_by_domain.values()),
        "pending_by_domain": pending_by_domain,
        "pending_ids_by_domain": pending_ids_by_domain,
    }


def _external_state(
    con: sqlite3.Connection,
    job_id: str,
) -> dict[str, Any]:
    if not _table_exists(con, "delivery_attempts"):
        return {
            "attempts": 0,
            "delivered_ids": set(),
            "delivered_receipt_pairs": set(),
            "unconfigured": 0,
            "failed": 0,
            "delivered_without_receipt": 0,
            "receipt_identity_columns_available": False,
        }
    con.row_factory = sqlite3.Row
    columns = {str(row["name"]) for row in con.execute("PRAGMA table_info(delivery_attempts)")}
    # Older ingest stores may not have receipt_id yet. In that case, preserve
    # optional delivery reporting but refuse receipt-required acceptance.
    receipt_expr = "receipt_id" if "receipt_id" in columns else "NULL AS receipt_id"
    rows = con.execute(
        "SELECT artifact_id,status," + receipt_expr
        + " FROM delivery_attempts WHERE job_id=?",
        (job_id,),
    ).fetchall()
    delivered_ids = {
        str(row["artifact_id"])
        for row in rows
        if str(row["status"] or "") == "DELIVERED"
    }
    return {
        "attempts": len(rows),
        "receipt_identity_columns_available": "receipt_id" in columns,
        "delivered_ids": delivered_ids,
        "delivered_receipt_pairs": {
            (str(row["artifact_id"]), str(row["receipt_id"]))
            for row in rows if row["status"] == "DELIVERED"
            and str(row["receipt_id"] or "").strip()
        },
        "unconfigured": sum(
            1 for row in rows if str(row["status"] or "") == "BLOCKED_NOT_CONFIGURED"
        ),
        "failed": sum(
            1 for row in rows if str(row["status"] or "") in EXTERNAL_FAILURE_STATES
        ),
        "delivered_without_receipt": sum(
            1
            for row in rows
            if str(row["status"] or "") == "DELIVERED"
            and not str(row["receipt_id"] or "").strip()
        ),
    }


def _receipt_state(sandbox_db: Path, job_id: str) -> dict[str, Any] | None:
    """Read exact job-scoped receipt identities, never infer them from counts."""
    if not sandbox_db.is_file():
        return None
    try:
        with _read_only_db(sandbox_db) as con:
            columns = {row[1] for row in con.execute("PRAGMA table_info(receipts)")}
            if not {"job_id", "artifact_id"}.issubset(columns):
                return None
            receipt_expr = "receipt_id" if "receipt_id" in columns else "NULL"
            rows = con.execute(
                "SELECT artifact_id," + receipt_expr + " FROM receipts WHERE job_id=?",
                (job_id,),
            ).fetchall()
            # Exact receipt identities must remain one-to-one. A set comparison
            # alone silently collapses duplicate recorded receipts.
            raw_pairs = [(row[0], row[1]) for row in rows]
            duplicate_identity_rows = len(raw_pairs) - len(set(raw_pairs))
            return {
                "artifact_ids": {str(row[0]) for row in rows if row[0] is not None},
                "receipt_pairs": {(str(row[0]), str(row[1])) for row in rows
                                  if row[0] is not None and str(row[1] or "").strip()},
                "identity_columns_available": "receipt_id" in columns,
                "invalid_identity_rows": sum(not str(row[0] or "").strip()
                                             or not str(row[1] or "").strip() for row in rows),
                "duplicate_identity_rows": duplicate_identity_rows,
            }
    except sqlite3.Error:
        return None


_SHA256 = re.compile(r"[0-9a-f]{64}\Z")


def _corpus_inventory(inventory: dict, hashes: dict) -> dict:
    """Build expected path identities from a separately supplied locked inventory."""
    if not isinstance(inventory, dict) or not isinstance(hashes, dict):
        raise ValueError("inventory and independent hashes must be JSON objects")
    records = inventory.get("records")
    if not isinstance(records, list) or not records:
        raise ValueError("inventory requires nonempty records")
    result = {}
    for record in records:
        path = record.get("path") if isinstance(record, dict) else None
        if not isinstance(path, str) or not path.startswith("/Learning Thor/"):
            raise ValueError("inventory path is outside the Learning Thor root")
        relative = path.removeprefix("/Learning Thor/")
        if any(part in {"", ".", ".."} for part in relative.split("/")) or "\\" in relative or "\x00" in relative:
            raise ValueError("invalid inventory path")
        size = record.get("size_bytes")
        digest = hashes.get(relative)
        if relative in result or type(size) is not int or size < 0:
            raise ValueError("invalid size or duplicate inventory path")
        if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
            raise ValueError("every locked path requires an independent SHA-256")
        result[relative] = (size, digest)
    if set(result) != set(hashes):
        raise ValueError("hash manifest must cover exactly the locked inventory")
    return result


def _check_corpus(artifact_rows, expected: dict) -> dict:
    """Compare recorded ingest identity, not independent archive byte readback."""
    seen = Counter()
    mismatched = untrusted = controls = extras = 0
    for row in artifact_rows:
        package = _load_json(row["metadata_json"]).get("package")
        if not isinstance(package, dict) or package.get("trusted_package_manifest") is not True:
            untrusted += 1
            continue
        relative = package.get("project_relative_path")
        # Controls are counted separately, never counted toward locked source coverage.
        if package.get("artifact_class") == "PACKAGE_CONTROL":
            controls += 1
            continue
        if not isinstance(relative, str) or relative not in expected:
            extras += 1
            continue
        seen[relative] += 1
        if (row["size_bytes"], row["sha256"]) != expected[relative]:
            mismatched += 1
    missing = len(set(expected) - set(seen))
    duplicates = sum(max(0, count - 1) for count in seen.values())
    return {
        "expected_source_artifacts": len(expected),
        "matched_source_paths": len(seen),
        "missing_source_paths": missing,
        "duplicate_source_paths": duplicates,
        "mismatched_source_identities": mismatched,
        "unexpected_source_artifacts": extras,
        "untrusted_artifacts": untrusted,
        "package_controls_excluded_from_source_count": controls,
        "ok": not any((missing, duplicates, mismatched, extras, untrusted)),
        "archive_bytes_independently_verified": False,
        "source_hash_authority_verified": False,
    }


def inspect_latest_project(
    data_root: Path,
    *,
    project: str,
    require_learning: bool = True,
    require_receipts: bool = False,
    require_external: bool = False,
    allow_auto_stage: bool = False,
    job_id: str | None = None,
    expected_package_sha256: str | None = None,
    corpus_inventory: dict | None = None,
    independent_hashes: dict | None = None,
) -> dict[str, Any]:
    strict_corpus = any(value is not None for value in
                        (expected_package_sha256, corpus_inventory, independent_hashes))
    expected = None
    corpus = None
    if strict_corpus:
        if (project != "Learning Thor" or not isinstance(job_id, str) or not job_id.strip()
                or not isinstance(expected_package_sha256, str)
                or not _SHA256.fullmatch(expected_package_sha256)
                or corpus_inventory is None or independent_hashes is None
                or not require_learning):
            raise ValueError("strict corpus mode requires Learning Thor, exact job ID, package SHA-256, inventory, independent hashes and Learning checks")
        expected = _corpus_inventory(corpus_inventory, independent_hashes)
    ingest_db = data_root / "ingest" / "data" / "ingest.sqlite3"
    learning_db = data_root / "master" / "learning-fabric.sqlite3"
    memory_db = data_root / "master" / "memory-fabric.sqlite3"
    world_db = data_root / "master" / "world-model.sqlite3"
    identity_db = data_root / "master" / "human-identity.sqlite3"
    master_root = data_root / "master"
    projection_db = master_root / "ingest-projections.sqlite3"
    sandbox_db = data_root / "receipt-sandbox" / "receipts.sqlite3"

    failures: list[str] = []
    attention: list[str] = []
    if not ingest_db.is_file():
        return {
            "ok": False,
            "schema": "MSC-INGEST-ACCEPTANCE-2.0",
            "project": project,
            "status": "BLOCKED",
            "failures": ["ingest database is missing"],
            "attention": [],
        }

    with _read_only_db(ingest_db) as con:
        con.row_factory = sqlite3.Row
        if job_id is None:
            row = con.execute(
                "SELECT * FROM jobs WHERE source_project=? ORDER BY created_at DESC, id DESC LIMIT 1",
                (project,),
            ).fetchone()
        else:
            row = con.execute(
                "SELECT * FROM jobs WHERE source_project=? AND id=?",
                (project, job_id),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": "MSC-INGEST-ACCEPTANCE-2.0",
                "project": project,
                "status": "BLOCKED",
                "failures": ["requested ingest job not found in project" if job_id is not None else f"no ingest job found for project {project!r}"],
                "attention": [],
            }
        job = dict(row)
        summary = _load_json(job.get("summary_json"))
        job_id = str(job["id"])

        artifact_columns = {
            str(column["name"])
            for column in con.execute(
                "PRAGMA table_info(artifacts)"
            ).fetchall()
        }
        metadata_expr = (
            "metadata_json"
            if "metadata_json" in artifact_columns
            else "'{}' AS metadata_json"
        )
        identity_expr = ""
        if strict_corpus:
            if job.get("source_sha256") != expected_package_sha256:
                failures.append("ingest package SHA-256 does not match pinned package")
            if not {"sha256", "size_bytes", "metadata_json"}.issubset(artifact_columns):
                failures.append("ingest artifact identity columns unavailable")
                corpus = {"ok": False, "archive_bytes_independently_verified": False}
            else:
                identity_expr = ",sha256,size_bytes"
        artifact_rows = con.execute(
            "SELECT id,status,disposition," + metadata_expr + identity_expr
            + " FROM artifacts WHERE job_id=?",
            (job_id,),
        ).fetchall()
        if strict_corpus and identity_expr:
            corpus = _check_corpus(artifact_rows, expected)
            if not corpus["ok"]:
                failures.append("locked source artifact identities do not reconcile")
        artifact_ids = {str(item["id"]) for item in artifact_rows}
        expected_content_ids: set[str] = set()
        expected_people_ids: set[str] = set()
        for item in artifact_rows:
            metadata = _load_json(item["metadata_json"])
            analysis = (
                metadata.get("content_analysis")
                if isinstance(metadata.get("content_analysis"), dict)
                else {}
            )
            document = (
                analysis.get("document_candidate")
                if isinstance(analysis.get("document_candidate"), dict)
                else {}
            )
            if str(document.get("text") or "").strip():
                expected_content_ids.add(str(item["id"]))
            candidates = (
                analysis.get("person_candidates")
                if isinstance(analysis.get("person_candidates"), list)
                else []
            )
            if any(
                isinstance(candidate, dict)
                and str(candidate.get("raw_text") or "").strip()
                for candidate in candidates
            ):
                expected_people_ids.add(str(item["id"]))
        artifact_count = len(artifact_rows)
        approved_ids = {
            str(item["id"])
            for item in artifact_rows
            if item["status"] == "APPROVED"
        }
        approved = len(approved_ids)
        review_required = sum(
            1
            for item in artifact_rows
            if item["status"] == "STAGED"
            and item["disposition"] == "REVIEW_REQUIRED"
        )
        quarantine = sum(
            1
            for item in artifact_rows
            if item["status"] == "STAGED"
            and item["disposition"] == "QUARANTINE"
        )
        superseded = sum(
            1 for item in artifact_rows if item["status"] == "SUPERSEDED"
        )
        rejected = sum(
            1 for item in artifact_rows if item["status"] == "REJECTED"
        )
        auto_stage = sum(
            1
            for item in artifact_rows
            if item["status"] == "STAGED"
            and item["disposition"] == "AUTO_STAGE"
        )
        workflow = _workflow_state(con, artifact_ids)
        external = _external_state(con, job_id)

    learning = _learning_source_state(learning_db, job_id, artifact_ids)
    memory = _memory_state(memory_db, artifact_ids)
    memory_extracted = _memory_extracted_state(memory_db, expected_content_ids)
    world = _world_source_state(world_db, artifact_ids)
    identity_mentions = _identity_mention_state(identity_db, expected_people_ids)
    native = _projection_state(projection_db, artifact_ids)
    native_review = _native_candidate_review_state(
        master_root,
        artifact_ids,
    )
    receipt_state = _receipt_state(sandbox_db, job_id)
    receipt_count = len(receipt_state["artifact_ids"]) if receipt_state is not None else None

    if allow_auto_stage:
        if job.get("status") not in {"APPROVED", "STAGED"}:
            failures.append(
                f"job status is {job.get('status')!r}, expected APPROVED or STAGED"
            )
        if (
            job.get("status") == "STAGED"
            and job.get("disposition") != "AUTO_STAGE"
        ):
            failures.append(
                "operational auto-stage acceptance requires STAGED jobs to have "
                f"AUTO_STAGE disposition, got {job.get('disposition')!r}"
            )
    else:
        if job.get("status") != "APPROVED":
            failures.append(
                f"job status is {job.get('status')!r}, expected 'APPROVED'"
            )
        if job.get("disposition") != "APPROVED_FOR_DOWNSTREAM_IMPORT":
            failures.append(
                "job disposition is "
                f"{job.get('disposition')!r}, expected "
                "'APPROVED_FOR_DOWNSTREAM_IMPORT'"
            )
    if artifact_count <= 0:
        failures.append("job has no artifacts")
    if review_required:
        failures.append(f"{review_required} artifact(s) still require review")
    if quarantine:
        failures.append(f"{quarantine} artifact(s) remain quarantined")
    if superseded:
        failures.append(
            f"{superseded} artifact(s) inside the clean winning job are superseded"
        )
    if rejected:
        failures.append(
            f"{rejected} artifact(s) inside the clean winning job are rejected"
        )
    if allow_auto_stage:
        if approved + auto_stage != artifact_count:
            failures.append(
                "approved + deterministic AUTO_STAGE artifact count "
                f"{approved + auto_stage} does not match total {artifact_count}"
            )
    elif approved != artifact_count:
        failures.append(
            f"approved artifact count {approved} does not match total {artifact_count}"
        )

    workflow_completed_ids: set[str] = set()
    workflow_dead_letter_ids: set[str] = set()
    if workflow is None:
        failures.append(
            "ingest artifact workflow table is missing; queue-drain state cannot be verified"
        )
    else:
        workflow_completed_ids = workflow["completed_ids"]
        workflow_dead_letter_ids = workflow["dead_letter_ids"]
        missing_workflow = sorted(
            artifact_ids - set(workflow["by_artifact"])
        )
        if missing_workflow:
            failures.append(
                f"{len(missing_workflow)} artifact(s) are missing workflow state"
            )
        unfinished = sorted(workflow["unfinished_ids"])
        if unfinished:
            failures.append(
                f"{len(unfinished)} artifact(s) remain in the active ingest workflow"
            )
        if workflow_dead_letter_ids:
            failures.append(
                f"{len(workflow_dead_letter_ids)} artifact(s) are dead-lettered"
            )

    native_complete_ids: set[str] = set()
    native_evidence_ids: set[str] = set()
    if native is None:
        failures.append("native ingest projection database is missing or unreadable")
    else:
        native_complete_ids = native["core_complete_ids"]
        native_evidence_ids = native["evidence_ids"]
        missing_evidence = sorted(artifact_ids - native_evidence_ids)
        missing_core = sorted(artifact_ids - native_complete_ids)
        if missing_evidence:
            failures.append(
                f"{len(missing_evidence)} artifact(s) are missing native Evidence rows"
            )
        if missing_core:
            failures.append(
                f"{len(missing_core)} artifact(s) are missing required native Evidence/Learning/Memory projection"
            )

    learning_total = None
    learning_active = None
    if require_learning:
        if learning is None:
            failures.append("Learning Fabric database is missing or unreadable")
        else:
            learning_total = int(learning["total"])
            learning_active = int(learning["active"])
            missing_learning = sorted(artifact_ids - learning["active_ids"])
            if missing_learning:
                failures.append(
                    f"{len(missing_learning)} artifact(s) are missing active Learning provenance"
                )

    memory_total = None
    memory_active = None
    if memory is None:
        failures.append("Memory Fabric database is missing or unreadable")
    else:
        memory_total = int(memory["total"])
        memory_active = int(memory["active"])
        missing_memory = sorted(artifact_ids - memory["active_ids"])
        if missing_memory:
            failures.append(
                f"{len(missing_memory)} artifact(s) are missing active provenance Memory"
            )

    memory_extracted_total = None
    memory_extracted_active = None
    if expected_content_ids:
        if memory_extracted is None:
            failures.append(
                "Memory Fabric extracted-content inventory is missing or unreadable"
            )
        else:
            memory_extracted_total = int(memory_extracted["total"])
            memory_extracted_active = int(memory_extracted["active"])
            missing_extracted = sorted(
                expected_content_ids - memory_extracted["active_ids"]
            )
            if missing_extracted:
                failures.append(
                    f"{len(missing_extracted)} artifact(s) have extracted source text "
                    "but no active extracted-content Memory"
                )
    else:
        memory_extracted_total = 0
        memory_extracted_active = 0

    world_total = None
    if world is None:
        failures.append("World Model database is missing or unreadable")
    else:
        world_total = int(world["total"])
        missing_world = sorted(artifact_ids - world["artifact_ids"])
        if missing_world:
            failures.append(
                f"{len(missing_world)} artifact(s) are missing World source observations"
            )

    identity_mention_total = None
    identity_artifacts_with_mentions = None
    if expected_people_ids:
        if identity_mentions is None:
            failures.append(
                "Human Identity mention inventory is missing or unreadable"
            )
        else:
            identity_mention_total = int(identity_mentions["total"])
            identity_artifacts_with_mentions = len(
                identity_mentions["artifact_ids"]
            )
            missing_people = sorted(
                expected_people_ids - identity_mentions["artifact_ids"]
            )
            if missing_people:
                failures.append(
                    f"{len(missing_people)} artifact(s) contain extracted person "
                    "candidates but no Human Identity mention evidence"
                )
    else:
        identity_mention_total = 0
        identity_artifacts_with_mentions = 0

    if external["failed"]:
        failures.append(
            f"{external['failed']} configured external handoff attempt(s) failed validation or delivery"
        )
    if external["delivered_without_receipt"]:
        failures.append(
            f"{external['delivered_without_receipt']} delivered external handoff(s) have no receipt id"
        )
    if native_review["pending"]:
        attention.append(
            f"{native_review['pending']} native domain candidate(s) still require owner review"
        )
    if external["unconfigured"]:
        attention.append(
            f"{external['unconfigured']} optional external handoff(s) are not configured"
        )

    delivered_ids = external["delivered_ids"]
    if delivered_ids - artifact_ids:
        failures.append("delivered external artifacts do not belong to the selected ingest job")
    if require_external:
        missing_external = sorted(approved_ids - delivered_ids)
        if missing_external:
            failures.append(
                f"external delivery required but {len(missing_external)} approved artifact(s) are not delivered"
            )
        if external["unconfigured"]:
            failures.append(
                "external delivery required but one or more adapters are not configured"
            )

    if require_receipts:
        if not external["receipt_identity_columns_available"]:
            failures.append("external delivery receipt identity column is unavailable")
        if receipt_state is None:
            failures.append("receipt sandbox database is missing or unreadable")
        else:
            if receipt_state["artifact_ids"] != delivered_ids:
                failures.append("receipt artifact identities do not match delivered external artifacts")
            if not receipt_state["identity_columns_available"] or receipt_state["invalid_identity_rows"]:
                failures.append("receipt identity columns or values are unavailable")
            if receipt_state["duplicate_identity_rows"]:
                failures.append("receipt sandbox has duplicate artifact/receipt identity rows")
            elif receipt_state["receipt_pairs"] != external["delivered_receipt_pairs"]:
                failures.append("receipt IDs do not match recorded delivered artifact receipt IDs")

    handoff = summary.get("handoff")
    handoff = handoff if isinstance(handoff, dict) else {}

    status = "BLOCKED" if failures else ("COMPLETE_WITH_ATTENTION" if attention else "COMPLETE")
    return {
        "ok": not failures,
        "schema": "MSC-INGEST-ACCEPTANCE-2.0",
        "project": project,
        "status": status,
        "job": {
            "id": job_id,
            "source_name": job.get("source_name"),
            "status": job.get("status"),
            "disposition": job.get("disposition"),
        },
        "counts": {
            "artifacts": artifact_count,
            "approved": approved,
            "auto_stage": auto_stage,
            "review_required": review_required,
            "quarantine": quarantine,
            "rejected": rejected,
            "superseded": superseded,
            "workflow_completed": len(workflow_completed_ids),
            "workflow_dead_letter": len(workflow_dead_letter_ids),
            "native_evidence": len(native_evidence_ids),
            "native_core_complete": len(native_complete_ids),
            "native_domain_candidates_pending": int(
                native_review["pending"]
            ),
            "native_domain_candidates_pending_by_domain": dict(
                native_review["pending_by_domain"]
            ),
            "learning_sources": learning_total,
            "learning_active_sources": learning_active,
            "memory_provenance": memory_total,
            "memory_active_provenance": memory_active,
            "artifacts_with_extracted_text": len(expected_content_ids),
            "memory_extracted_content": memory_extracted_total,
            "memory_active_extracted_content": memory_extracted_active,
            "world_source_artifacts": world_total,
            "artifacts_with_person_candidates": len(expected_people_ids),
            "identity_mentions": identity_mention_total,
            "identity_artifacts_with_mentions": identity_artifacts_with_mentions,
            "external_attempts": int(external["attempts"]),
            "external_delivered": len(delivered_ids),
            "external_unconfigured": int(external["unconfigured"]),
            "external_failed": int(external["failed"]),
            "external_delivered_without_receipt": int(external["delivered_without_receipt"]),
            "external_receipt_identity_columns_available": bool(external["receipt_identity_columns_available"]),
            "receipt_sandbox": receipt_count,
            "receipt_sandbox_identity_pairs": len(receipt_state["receipt_pairs"]) if receipt_state is not None else None,
            "receipt_sandbox_duplicate_identity_rows": receipt_state["duplicate_identity_rows"] if receipt_state is not None else None,
        },
        "handoff": handoff,
        "corpus_identity": corpus,
        "strict_corpus_mode": strict_corpus,
        "full_migration_acceptance_certified": False,
        "external_adapter_policy": {
            "required_for_native_completion": False,
            "required_by_this_check": bool(require_external),
            "receipt_sandbox_required": bool(require_receipts),
        },
        "workflow_policy": {
            "allow_auto_stage": bool(allow_auto_stage),
            "active_queue_must_drain": True,
            "dead_letter_allowed": False,
        },
        "success_definition": (
            (
                "Every artifact in the selected project job is either explicitly "
                "approved or safely AUTO_STAGE, has completed its ingest workflow, "
                "and has actual native Evidence, registered Learning provenance, "
                "active provenance Memory, a World source observation, extracted "
                "source Memory wherever text was extracted, and Human Identity "
                "mention evidence wherever person candidates were extracted."
            )
            if allow_auto_stage
            else (
                "Every artifact in the selected clean project job is approved, has "
                "completed its ingest workflow, and has actual native Evidence, "
                "registered Learning provenance, active provenance Memory, a "
                "World source observation, extracted source Memory wherever text "
                "was extracted, and Human Identity mention evidence wherever "
                "person candidates were extracted."
            )
        )
        + (
            " Optional external adapters do not gate native completion; any "
            "external delivery that does occur must be receipt-driven."
        ),
        "attention": attention,
        "failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", default="/msc-data")
    parser.add_argument("--project", default="Learning Thor")
    parser.add_argument("--job-id", help="Pin exact ingest job instead of newest project job")
    parser.add_argument("--package-sha256", help="Independently pinned source package SHA-256")
    parser.add_argument("--corpus-inventory", type=Path)
    parser.add_argument("--independent-hashes", type=Path)
    parser.add_argument("--no-learning", action="store_true")
    parser.add_argument(
        "--allow-auto-stage",
        action="store_true",
        help=(
            "Accept deterministic STAGED/AUTO_STAGE artifacts when their workflow "
            "is verified complete; strict all-approved behavior remains the default."
        ),
    )
    parser.add_argument(
        "--require-external",
        action="store_true",
        help="Require every approved artifact to complete optional external handoff.",
    )
    parser.add_argument(
        "--require-receipts",
        action="store_true",
        help="Require exact receipt-sandbox artifact and receipt IDs to reconcile with delivered external attempts.",
    )
    parser.add_argument(
        "--no-receipts",
        action="store_true",
        help="Deprecated compatibility flag; receipts are not required by default.",
    )
    args = parser.parse_args()

    try:
        inventory = json.loads(args.corpus_inventory.read_text(encoding="utf-8")) if args.corpus_inventory else None
        hashes = json.loads(args.independent_hashes.read_text(encoding="utf-8")) if args.independent_hashes else None
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    try:
        result = inspect_latest_project(
            Path(args.data_root),
            project=args.project,
            require_learning=not args.no_learning,
            require_receipts=bool(args.require_receipts and not args.no_receipts),
            require_external=bool(args.require_external),
            allow_auto_stage=bool(args.allow_auto_stage),
            job_id=args.job_id,
            expected_package_sha256=args.package_sha256,
            corpus_inventory=inventory,
            independent_hashes=hashes,
        )
    except (ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
