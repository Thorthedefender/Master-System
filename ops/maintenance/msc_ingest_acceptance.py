#!/usr/bin/env python3
"""Read-only cross-store acceptance check for a clean MSC ingest run."""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any


def _load_json(raw: str | None) -> dict[str, Any]:
    try:
        value = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def _learning_source_counts(
    learning_db: Path,
    job_id: str,
) -> tuple[int, int] | None:
    if not learning_db.is_file():
        return None
    total = 0
    active = 0
    with sqlite3.connect(learning_db) as con:
        con.row_factory = sqlite3.Row
        try:
            rows = con.execute(
                """
                SELECT status, metadata_json
                FROM sources
                WHERE source_kind='ingest_artifact'
                """
            ).fetchall()
        except sqlite3.Error:
            return None
    for row in rows:
        metadata = _load_json(row["metadata_json"])
        if str(metadata.get("job_id") or "") != job_id:
            continue
        total += 1
        if str(row["status"] or "") == "registered":
            active += 1
    return total, active


def inspect_latest_project(
    data_root: Path,
    *,
    project: str,
    require_learning: bool = True,
    require_receipts: bool = True,
) -> dict[str, Any]:
    ingest_db = data_root / "ingest" / "data" / "ingest.sqlite3"
    learning_db = data_root / "master" / "learning-fabric.sqlite3"
    sandbox_db = data_root / "receipt-sandbox" / "receipts.sqlite3"

    failures: list[str] = []
    if not ingest_db.is_file():
        return {
            "ok": False,
            "project": project,
            "failures": ["ingest database is missing"],
        }

    with sqlite3.connect(ingest_db) as con:
        con.row_factory = sqlite3.Row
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
        if row is None:
            return {
                "ok": False,
                "project": project,
                "failures": [f"no ingest job found for project {project!r}"],
            }
        job = dict(row)
        summary = _load_json(job.get("summary_json"))
        job_id = str(job["id"])

        artifact_rows = con.execute(
            "SELECT status,disposition FROM artifacts WHERE job_id=?",
            (job_id,),
        ).fetchall()
        artifact_count = len(artifact_rows)
        approved = sum(1 for item in artifact_rows if item["status"] == "APPROVED")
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

        delivered = 0
        delivery_failures = 0
        try:
            delivered = int(
                con.execute(
                    """
                    SELECT COUNT(DISTINCT artifact_id)
                    FROM delivery_attempts
                    WHERE job_id=? AND status='DELIVERED'
                    """,
                    (job_id,),
                ).fetchone()[0]
            )
            delivery_failures = int(
                con.execute(
                    """
                    SELECT COUNT(*)
                    FROM delivery_attempts
                    WHERE job_id=?
                      AND status IN ('FAILED','BLOCKED_NOT_CONFIGURED','VALIDATION_FAILED')
                    """,
                    (job_id,),
                ).fetchone()[0]
            )
        except sqlite3.Error:
            failures.append("delivery ledger is missing or unreadable")

    receipt_count: int | None = None
    if sandbox_db.is_file():
        with sqlite3.connect(sandbox_db) as con:
            try:
                receipt_count = int(
                    con.execute(
                        "SELECT COUNT(DISTINCT artifact_id) FROM receipts WHERE job_id=?",
                        (job_id,),
                    ).fetchone()[0]
                )
            except sqlite3.Error:
                receipt_count = None

    learning_counts = _learning_source_counts(learning_db, job_id)
    learning_count = learning_counts[0] if learning_counts is not None else None
    learning_active = learning_counts[1] if learning_counts is not None else None
    handoff = summary.get("handoff")
    handoff = handoff if isinstance(handoff, dict) else {}

    if job.get("status") != "APPROVED":
        failures.append(f"job status is {job.get('status')!r}, expected 'APPROVED'")
    if job.get("disposition") != "APPROVED_FOR_DOWNSTREAM_IMPORT":
        failures.append(
            "job disposition is "
            f"{job.get('disposition')!r}, expected 'APPROVED_FOR_DOWNSTREAM_IMPORT'"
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
    if approved != artifact_count:
        failures.append(
            f"approved artifact count {approved} does not match total {artifact_count}"
        )
    if delivery_failures:
        failures.append(f"{delivery_failures} failed/blocked delivery attempt(s)")
    if delivered != approved:
        failures.append(
            f"delivered artifact count {delivered} does not match approved {approved}"
        )
    if handoff.get("status") != "DELIVERED":
        failures.append(
            f"job handoff status is {handoff.get('status')!r}, expected 'DELIVERED'"
        )

    if require_receipts:
        if receipt_count is None:
            failures.append("receipt sandbox database is missing or unreadable")
        elif receipt_count != delivered:
            failures.append(
                f"receipt count {receipt_count} does not match delivered {delivered}"
            )

    if require_learning:
        if learning_count is None or learning_active is None:
            failures.append("Learning Fabric database is missing or unreadable")
        else:
            if learning_count != artifact_count:
                failures.append(
                    f"Learning provenance count {learning_count} does not match artifacts {artifact_count}"
                )
            if learning_active != artifact_count:
                failures.append(
                    f"active Learning provenance count {learning_active} does not match artifacts {artifact_count}"
                )

    return {
        "ok": not failures,
        "schema": "MSC-INGEST-ACCEPTANCE-1.0",
        "project": project,
        "job": {
            "id": job_id,
            "source_name": job.get("source_name"),
            "status": job.get("status"),
            "disposition": job.get("disposition"),
        },
        "counts": {
            "artifacts": artifact_count,
            "approved": approved,
            "review_required": review_required,
            "quarantine": quarantine,
            "superseded": superseded,
            "delivered": delivered,
            "delivery_failures": delivery_failures,
            "receipts": receipt_count,
            "learning_sources": learning_count,
            "learning_active_sources": learning_active,
        },
        "handoff": handoff,
        "failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", default="/msc-data")
    parser.add_argument("--project", default="Learning Thor")
    parser.add_argument("--no-learning", action="store_true")
    parser.add_argument("--no-receipts", action="store_true")
    args = parser.parse_args()

    result = inspect_latest_project(
        Path(args.data_root),
        project=args.project,
        require_learning=not args.no_learning,
        require_receipts=not args.no_receipts,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
