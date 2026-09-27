#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any


SCHEMA = "MSC-INGEST-ACCEPTANCE-1.0"


def connect_ro(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def scalar(con: sqlite3.Connection, sql: str, args: tuple[Any, ...] = ()) -> int:
    row = con.execute(sql, args).fetchone()
    return int(row[0] if row is not None else 0)


def grouped_counts(
    con: sqlite3.Connection,
    sql: str,
    args: tuple[Any, ...] = (),
) -> dict[str, int]:
    return {
        str(row[0]): int(row[1])
        for row in con.execute(sql, args).fetchall()
    }


def latest_project_job(ingest_db: Path, project: str) -> dict[str, Any] | None:
    with connect_ro(ingest_db) as con:
        row = con.execute(
            """
            SELECT *
            FROM jobs
            WHERE source_project=?
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (project,),
        ).fetchone()
        return dict(row) if row is not None else None


def artifact_ids_for_job(
    con: sqlite3.Connection,
    job_id: str,
) -> list[str]:
    return [
        str(row[0])
        for row in con.execute(
            "SELECT id FROM artifacts WHERE job_id=? ORDER BY id",
            (job_id,),
        ).fetchall()
    ]


def _in_clause(values: list[str]) -> tuple[str, tuple[str, ...]]:
    if not values:
        return "(NULL)", ()
    return "(" + ",".join("?" for _ in values) + ")", tuple(values)


def inspect(
    data_root: Path,
    *,
    project: str = "Learning Thor",
) -> dict[str, Any]:
    root = data_root.resolve()
    ingest_db = root / "ingest" / "data" / "ingest.sqlite3"
    learning_db = root / "master" / "learning-fabric.sqlite3"
    receipt_db = root / "receipt-sandbox" / "receipts.sqlite3"

    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: Any) -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    check("ingest_db_exists", ingest_db.is_file(), str(ingest_db))
    check("learning_db_exists", learning_db.is_file(), str(learning_db))
    check("receipt_db_exists", receipt_db.is_file(), str(receipt_db))
    if not ingest_db.is_file():
        return {
            "ok": False,
            "schema": SCHEMA,
            "project": project,
            "data_root": str(root),
            "checks": checks,
            "failures": [row for row in checks if not row["ok"]],
        }

    job = latest_project_job(ingest_db, project)
    check("project_job_exists", job is not None, project)
    if job is None:
        return {
            "ok": False,
            "schema": SCHEMA,
            "project": project,
            "data_root": str(root),
            "checks": checks,
            "failures": [row for row in checks if not row["ok"]],
        }

    job_id = str(job["id"])
    with connect_ro(ingest_db) as con:
        artifact_ids = artifact_ids_for_job(con, job_id)
        artifact_total = len(artifact_ids)
        status_counts = grouped_counts(
            con,
            "SELECT status, COUNT(*) FROM artifacts WHERE job_id=? GROUP BY status",
            (job_id,),
        )
        disposition_counts = grouped_counts(
            con,
            "SELECT disposition, COUNT(*) FROM artifacts WHERE job_id=? GROUP BY disposition",
            (job_id,),
        )
        domain_counts = grouped_counts(
            con,
            "SELECT domain, COUNT(*) FROM artifacts WHERE job_id=? GROUP BY domain",
            (job_id,),
        )

        review_required = scalar(
            con,
            """
            SELECT COUNT(*) FROM artifacts
            WHERE job_id=? AND disposition='REVIEW_REQUIRED'
            """,
            (job_id,),
        )
        quarantined = scalar(
            con,
            """
            SELECT COUNT(*) FROM artifacts
            WHERE job_id=? AND disposition='QUARANTINE'
            """,
            (job_id,),
        )
        approved = scalar(
            con,
            "SELECT COUNT(*) FROM artifacts WHERE job_id=? AND status='APPROVED'",
            (job_id,),
        )
        staged = scalar(
            con,
            "SELECT COUNT(*) FROM artifacts WHERE job_id=? AND status='STAGED'",
            (job_id,),
        )

        delivery_status_counts = grouped_counts(
            con,
            """
            SELECT status, COUNT(*)
            FROM delivery_attempts
            WHERE job_id=?
            GROUP BY status
            """,
            (job_id,),
        )
        delivered_artifacts = scalar(
            con,
            """
            SELECT COUNT(DISTINCT artifact_id)
            FROM delivery_attempts
            WHERE job_id=? AND status='DELIVERED'
            """,
            (job_id,),
        )
        failed_delivery_attempts = scalar(
            con,
            """
            SELECT COUNT(*)
            FROM delivery_attempts
            WHERE job_id=? AND status IN (
                'FAILED',
                'VALIDATION_FAILED',
                'BLOCKED_NOT_CONFIGURED'
            )
            """,
            (job_id,),
        )

    check(
        "job_status_approved",
        str(job.get("status") or "") == "APPROVED",
        {
            "status": job.get("status"),
            "disposition": job.get("disposition"),
        },
    )
    check("artifacts_present", artifact_total > 0, artifact_total)
    check("no_review_required", review_required == 0, review_required)
    check("no_quarantine", quarantined == 0, quarantined)
    check("no_staged_residue", staged == 0, staged)
    check(
        "all_artifacts_approved",
        approved == artifact_total and artifact_total > 0,
        {"approved": approved, "total": artifact_total},
    )
    check(
        "all_approved_artifacts_delivered",
        delivered_artifacts == approved and approved > 0,
        {"delivered": delivered_artifacts, "approved": approved},
    )
    check(
        "no_failed_or_blocked_delivery_attempts",
        failed_delivery_attempts == 0,
        {
            "failed_or_blocked": failed_delivery_attempts,
            "by_status": delivery_status_counts,
        },
    )

    learning_active = 0
    learning_total = 0
    learning_missing: list[str] = []
    if learning_db.is_file() and artifact_ids:
        clause, args = _in_clause(artifact_ids)
        with connect_ro(learning_db) as con:
            rows = con.execute(
                f"""
                SELECT source_ref, status
                FROM sources
                WHERE source_kind='ingest_artifact'
                  AND source_ref IN {clause}
                """,
                args,
            ).fetchall()
        found = {str(row["source_ref"]): str(row["status"]) for row in rows}
        learning_total = len(found)
        learning_active = sum(1 for value in found.values() if value == "registered")
        learning_missing = [artifact_id for artifact_id in artifact_ids if artifact_id not in found]
    check(
        "learning_provenance_complete",
        learning_total == artifact_total and not learning_missing,
        {
            "registered_sources": learning_total,
            "artifact_total": artifact_total,
            "missing_examples": learning_missing[:20],
        },
    )
    check(
        "learning_sources_active",
        learning_active == artifact_total and artifact_total > 0,
        {"active_sources": learning_active, "artifact_total": artifact_total},
    )

    receipt_count = 0
    receipt_artifacts = 0
    if receipt_db.is_file():
        with connect_ro(receipt_db) as con:
            receipt_count = scalar(
                con,
                "SELECT COUNT(*) FROM receipts WHERE job_id=?",
                (job_id,),
            )
            receipt_artifacts = scalar(
                con,
                "SELECT COUNT(DISTINCT artifact_id) FROM receipts WHERE job_id=?",
                (job_id,),
            )
    check(
        "receipt_count_matches_delivery",
        receipt_artifacts == delivered_artifacts and delivered_artifacts > 0,
        {
            "receipt_rows": receipt_count,
            "receipt_artifacts": receipt_artifacts,
            "delivered_artifacts": delivered_artifacts,
        },
    )

    failures = [row for row in checks if not row["ok"]]
    return {
        "ok": not failures,
        "schema": SCHEMA,
        "project": project,
        "data_root": str(root),
        "job": {
            "id": job_id,
            "source_name": job.get("source_name"),
            "source_project": job.get("source_project"),
            "status": job.get("status"),
            "disposition": job.get("disposition"),
            "created_at": job.get("created_at"),
            "updated_at": job.get("updated_at"),
        },
        "artifacts": {
            "total": artifact_total,
            "status_counts": status_counts,
            "disposition_counts": disposition_counts,
            "domain_counts": domain_counts,
        },
        "delivery": {
            "delivered_artifacts": delivered_artifacts,
            "attempt_status_counts": delivery_status_counts,
        },
        "learning": {
            "registered_sources": learning_total,
            "active_sources": learning_active,
            "missing_examples": learning_missing[:20],
        },
        "receipts": {
            "rows": receipt_count,
            "distinct_artifacts": receipt_artifacts,
        },
        "checks": checks,
        "failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Read-only post-ingest acceptance audit across ingest, Learning Fabric, "
            "and receipt-sandbox state."
        )
    )
    parser.add_argument(
        "--data-root",
        default=os.environ.get("MSC_DATA_ROOT", "/mnt/user/appdata/msc"),
    )
    parser.add_argument("--project", default="Learning Thor")
    args = parser.parse_args()

    try:
        report = inspect(Path(args.data_root), project=args.project)
    except Exception as exc:
        print(
            json.dumps(
                {
                    "ok": False,
                    "schema": SCHEMA,
                    "error": exc.__class__.__name__,
                    "detail": str(exc),
                },
                indent=2,
                sort_keys=True,
            ),
            file=sys.stderr,
        )
        return 2

    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
