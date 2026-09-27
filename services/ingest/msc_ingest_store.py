from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class IngestStore:
    """SQLite-backed ingest index.

    The store is intentionally independent from platform/person databases.
    Ingest proposes/stages routes; downstream services remain authoritative.
    """

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_lock = threading.Lock()
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        return conn

    def initialize(self) -> None:
        with self._init_lock:
            with self.connect() as c:
                c.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS jobs (
                        id TEXT PRIMARY KEY,
                        source_name TEXT NOT NULL,
                        source_path TEXT NOT NULL,
                        source_sha256 TEXT NOT NULL UNIQUE,
                        size_bytes INTEGER NOT NULL,
                        source_project TEXT,
                        status TEXT NOT NULL,
                        disposition TEXT NOT NULL,
                        summary_json TEXT NOT NULL DEFAULT '{}',
                        error TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS artifacts (
                        id TEXT PRIMARY KEY,
                        job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                        relative_path TEXT NOT NULL,
                        sha256 TEXT NOT NULL,
                        size_bytes INTEGER NOT NULL,
                        media_type TEXT NOT NULL,
                        artifact_type TEXT NOT NULL,
                        domain TEXT NOT NULL,
                        person_ref TEXT,
                        confidence REAL NOT NULL,
                        proposed_route TEXT NOT NULL,
                        disposition TEXT NOT NULL,
                        status TEXT NOT NULL,
                        staged_path TEXT,
                        reason TEXT NOT NULL,
                        metadata_json TEXT NOT NULL DEFAULT '{}',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        UNIQUE(job_id, relative_path, sha256)
                    );

                    CREATE TABLE IF NOT EXISTS audit_events (
                        seq INTEGER PRIMARY KEY AUTOINCREMENT,
                        job_id TEXT,
                        artifact_id TEXT,
                        event_type TEXT NOT NULL,
                        detail_json TEXT NOT NULL DEFAULT '{}',
                        created_at TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_jobs_status
                    ON jobs(status, updated_at DESC);

                    CREATE INDEX IF NOT EXISTS idx_artifacts_job
                    ON artifacts(job_id, created_at);

                    CREATE INDEX IF NOT EXISTS idx_artifacts_disposition
                    ON artifacts(disposition, status, created_at);

                    CREATE INDEX IF NOT EXISTS idx_artifacts_sha_status
                    ON artifacts(sha256, status, disposition, job_id);
                    """
                )

    @staticmethod
    def _row(row: Optional[sqlite3.Row]) -> Optional[dict[str, Any]]:
        if row is None:
            return None
        result = dict(row)
        for key in ("summary_json", "metadata_json", "detail_json"):
            if key in result:
                raw = result.pop(key)
                try:
                    result[key.removesuffix("_json")] = json.loads(raw or "{}")
                except json.JSONDecodeError:
                    result[key.removesuffix("_json")] = {"_raw": raw}
        return result

    def job_by_sha(self, sha256: str) -> Optional[dict[str, Any]]:
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM jobs WHERE source_sha256=?", (sha256,)
            ).fetchone()
        return self._row(row)

    def reset_job_for_retry(
        self,
        job_id: str,
        *,
        source_path: str | None = None,
        source_project: str | None = None,
        note: str = "retry after incomplete/failed processing",
    ) -> dict[str, Any]:
        """Return a failed/interrupted job to PROCESSING without erasing lineage."""
        now = utc_now()
        with self.connect() as c:
            row = c.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                raise KeyError(job_id)
            if row["status"] not in {"FAILED", "PROCESSING"}:
                raise ValueError("only FAILED or PROCESSING jobs can be reset for retry")
            if source_path is None:
                c.execute(
                    """
                    UPDATE jobs SET status='PROCESSING', disposition='PENDING',
                        summary_json='{}', error=NULL, source_project=COALESCE(?,source_project),
                        updated_at=?
                    WHERE id=?
                    """,
                    (source_project, now, job_id),
                )
            else:
                c.execute(
                    """
                    UPDATE jobs SET source_path=?, status='PROCESSING', disposition='PENDING',
                        summary_json='{}', error=NULL, source_project=COALESCE(?,source_project),
                        updated_at=?
                    WHERE id=?
                    """,
                    (source_path, source_project, now, job_id),
                )
        self.event(job_id=job_id, event_type="JOB_RETRY_STARTED", detail={"note": note})
        result = self.get_job(job_id, include_artifacts=True)
        if result is None:
            raise KeyError(job_id)
        return result

    def artifact_by_identity(self, job_id: str, relative_path: str, sha256: str) -> Optional[dict[str, Any]]:
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM artifacts WHERE job_id=? AND relative_path=? AND sha256=?",
                (job_id, relative_path, sha256),
            ).fetchone()
        return self._row(row)

    def get_artifact(self, artifact_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as c:
            row = c.execute("SELECT * FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
        return self._row(row)

    def clear_artifact_staged_path(self, artifact_id: str, *, note: str = "") -> bool:
        now = utc_now()
        with self.connect() as c:
            row = c.execute(
                "SELECT job_id, staged_path FROM artifacts WHERE id=?",
                (artifact_id,),
            ).fetchone()
            if row is None or not row["staged_path"]:
                return False
            c.execute(
                "UPDATE artifacts SET staged_path=NULL, updated_at=? WHERE id=?",
                (now, artifact_id),
            )
            job_id = str(row["job_id"])
            staged_path = str(row["staged_path"])
        self.event(
            job_id=job_id,
            artifact_id=artifact_id,
            event_type="ARTIFACT_STAGING_RELEASED",
            detail={"staged_path": staged_path, "note": str(note or "")[:1000]},
        )
        return True

    def restage_artifact(self, artifact_id: str, staged_path: str, *, note: str = "retry restage") -> dict[str, Any]:
        now = utc_now()
        with self.connect() as c:
            row = c.execute("SELECT job_id FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
            if row is None:
                raise KeyError(artifact_id)
            c.execute(
                "UPDATE artifacts SET staged_path=?,status='STAGED',updated_at=? WHERE id=?",
                (staged_path, now, artifact_id),
            )
            job_id = row["job_id"]
        self.event(
            job_id=job_id,
            artifact_id=artifact_id,
            event_type="ARTIFACT_RESTAGED",
            detail={"staged_path": staged_path, "note": note},
        )
        with self.connect() as c:
            row = c.execute("SELECT * FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
        result = self._row(row)
        if result is None:
            raise KeyError(artifact_id)
        return result

    def create_job(
        self,
        *,
        job_id: str,
        source_name: str,
        source_path: str,
        source_sha256: str,
        size_bytes: int,
        source_project: Optional[str],
    ) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO jobs (
                    id, source_name, source_path, source_sha256, size_bytes,
                    source_project, status, disposition, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'PROCESSING', 'PENDING', ?, ?)
                """,
                (
                    job_id,
                    source_name,
                    source_path,
                    source_sha256,
                    size_bytes,
                    source_project,
                    now,
                    now,
                ),
            )
        self.event(job_id=job_id, event_type="JOB_CREATED", detail={"source_name": source_name})
        return self.get_job(job_id, include_artifacts=False)

    def add_artifact(self, artifact: dict[str, Any]) -> None:
        now = utc_now()
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO artifacts (
                    id, job_id, relative_path, sha256, size_bytes, media_type,
                    artifact_type, domain, person_ref, confidence, proposed_route,
                    disposition, status, staged_path, reason, metadata_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    artifact["id"],
                    artifact["job_id"],
                    artifact["relative_path"],
                    artifact["sha256"],
                    int(artifact["size_bytes"]),
                    artifact["media_type"],
                    artifact["artifact_type"],
                    artifact["domain"],
                    artifact.get("person_ref"),
                    float(artifact["confidence"]),
                    artifact["proposed_route"],
                    artifact["disposition"],
                    artifact.get("status", "STAGED"),
                    artifact.get("staged_path"),
                    artifact["reason"],
                    json.dumps(artifact.get("metadata", {}), sort_keys=True),
                    now,
                    now,
                ),
            )

    def _supersede_unresolved_by_sha(
        self,
        sha256: str,
        *,
        winner_job_id: str,
        winner_ref: str,
        winner_artifact_id: Optional[str],
        winner_kind: str,
        reconcile_affected: bool = True,
    ) -> list[str]:
        """Retire older unresolved copies after stronger trusted provenance succeeds."""
        now = utc_now()
        superseded: list[str] = []
        affected_jobs: set[str] = set()
        suffix = f"; superseded by trusted package {winner_kind} {winner_ref}"
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT id, job_id, metadata_json
                FROM artifacts
                WHERE sha256=? AND job_id<>? AND status='STAGED'
                  AND disposition IN ('REVIEW_REQUIRED','QUARANTINE')
                """,
                (sha256, winner_job_id),
            ).fetchall()
            for row in rows:
                try:
                    metadata = json.loads(row["metadata_json"] or "{}")
                except json.JSONDecodeError:
                    metadata = {}
                package = metadata.get("package") if isinstance(metadata, dict) else None
                if isinstance(package, dict) and package.get("trusted_package_manifest"):
                    continue
                c.execute(
                    """
                    UPDATE artifacts
                    SET status='SUPERSEDED',
                        disposition='SUPERSEDED_BY_TRUSTED_PACKAGE',
                        reason=reason || ?,
                        updated_at=?
                    WHERE id=?
                    """,
                    (suffix, now, row["id"]),
                )
                superseded.append(str(row["id"]))
                affected_jobs.add(str(row["job_id"]))

        for artifact_id in superseded:
            self.event(
                artifact_id=artifact_id,
                event_type="ARTIFACT_SUPERSEDED",
                detail={
                    "winner_artifact_id": winner_artifact_id,
                    "winner_job_id": winner_job_id,
                    "winner_ref": winner_ref,
                    "winner_kind": winner_kind,
                    "sha256": sha256,
                    "reason": "trusted package supplied stronger provenance for identical bytes",
                },
            )
        if reconcile_affected:
            for job_id in affected_jobs:
                self.reconcile_job(job_id)
        return superseded

    def supersede_unresolved_by_sha(
        self,
        sha256: str,
        *,
        winner_artifact_id: str,
        winner_job_id: str,
        reconcile_affected: bool = True,
    ) -> list[str]:
        """Retire unresolved byte-identical artifacts after a trusted artifact succeeds."""
        return self._supersede_unresolved_by_sha(
            sha256,
            winner_job_id=winner_job_id,
            winner_ref=winner_artifact_id,
            winner_artifact_id=winner_artifact_id,
            winner_kind="artifact",
            reconcile_affected=reconcile_affected,
        )

    def supersede_unresolved_by_trusted_control(
        self,
        sha256: str,
        *,
        winner_job_id: str,
        control_path: str,
        reconcile_affected: bool = True,
    ) -> list[str]:
        """Retire stale standalone copies of package metadata-only control files."""
        return self._supersede_unresolved_by_sha(
            sha256,
            winner_job_id=winner_job_id,
            winner_ref=str(control_path),
            winner_artifact_id=None,
            winner_kind="control",
            reconcile_affected=reconcile_affected,
        )

    def finish_job(
        self,
        job_id: str,
        *,
        status: str,
        disposition: str,
        summary: dict[str, Any],
        error: Optional[str] = None,
    ) -> None:
        now = utc_now()
        with self.connect() as c:
            c.execute(
                """
                UPDATE jobs
                SET status=?, disposition=?, summary_json=?, error=?, updated_at=?
                WHERE id=?
                """,
                (status, disposition, json.dumps(summary, sort_keys=True), error, now, job_id),
            )
        self.event(
            job_id=job_id,
            event_type="JOB_FINISHED",
            detail={"status": status, "disposition": disposition, "error": error},
        )

    def merge_job_summary(self, job_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as c:
            row = c.execute(
                "SELECT summary_json FROM jobs WHERE id=?",
                (job_id,),
            ).fetchone()
            if row is None:
                raise KeyError(job_id)
            try:
                summary = json.loads(row["summary_json"] or "{}")
            except json.JSONDecodeError:
                summary = {}
            if not isinstance(summary, dict):
                summary = {}
            summary.update(dict(patch or {}))
            c.execute(
                "UPDATE jobs SET summary_json=?, updated_at=? WHERE id=?",
                (json.dumps(summary, sort_keys=True), now, job_id),
            )
        self.event(
            job_id=job_id,
            event_type="JOB_SUMMARY_UPDATED",
            detail={"keys": sorted(str(key) for key in (patch or {}).keys())},
        )
        result = self.get_job(job_id, include_artifacts=False)
        if result is None:
            raise KeyError(job_id)
        return result

    def reconcile_job(self, job_id: str) -> dict[str, Any]:
        """Recompute parent job state from current artifact review state.

        Ingest jobs begin as STAGED, but artifact decisions may later resolve every
        child. Keep the parent aggregate truthful so completed review work does not
        remain displayed as permanently STAGED / REVIEW_REQUIRED.
        """
        now = utc_now()
        with self.connect() as c:
            job_row = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if job_row is None:
                raise KeyError(job_id)

            current_status = str(job_row["status"] or "")
            current_disposition = str(job_row["disposition"] or "")
            if current_status in {"PROCESSING", "FAILED"}:
                result = self._row(job_row)
                if result is None:
                    raise KeyError(job_id)
                return result

            rows = c.execute(
                """
                SELECT status, disposition, COUNT(*) AS n
                FROM artifacts
                WHERE job_id=?
                GROUP BY status, disposition
                """,
                (job_id,),
            ).fetchall()

            total = sum(int(row["n"]) for row in rows)
            approved = sum(int(row["n"]) for row in rows if row["status"] == "APPROVED")
            rejected = sum(int(row["n"]) for row in rows if row["status"] == "REJECTED")
            superseded = sum(int(row["n"]) for row in rows if row["status"] == "SUPERSEDED")
            staged = sum(int(row["n"]) for row in rows if row["status"] == "STAGED")
            review_required = sum(
                int(row["n"])
                for row in rows
                if row["status"] == "STAGED" and row["disposition"] == "REVIEW_REQUIRED"
            )
            quarantine = sum(
                int(row["n"])
                for row in rows
                if row["status"] == "STAGED" and row["disposition"] == "QUARANTINE"
            )
            auto_stage = sum(
                int(row["n"])
                for row in rows
                if row["status"] == "STAGED" and row["disposition"] == "AUTO_STAGE"
            )

            if total == 0:
                status = job_row["status"]
                disposition = job_row["disposition"]
            elif quarantine:
                status = "STAGED"
                disposition = "QUARANTINE"
            elif review_required:
                status = "STAGED"
                disposition = "REVIEW_REQUIRED"
            elif staged:
                status = "STAGED"
                disposition = "AUTO_STAGE"
            elif approved:
                status = "APPROVED"
                disposition = "APPROVED_FOR_DOWNSTREAM_IMPORT"
            elif superseded and superseded + rejected == total:
                status = "SUPERSEDED"
                disposition = "SUPERSEDED_BY_TRUSTED_PACKAGE"
            else:
                status = "REJECTED"
                disposition = "REJECTED"

            try:
                summary = json.loads(job_row["summary_json"] or "{}")
            except json.JSONDecodeError:
                summary = {}
            if not isinstance(summary, dict):
                summary = {}
            summary.update(
                {
                    "artifact_count": total,
                    "staged_count": staged,
                    "approved_count": approved,
                    "rejected_count": rejected,
                    "superseded_count": superseded,
                    "review_required_count": review_required,
                    "quarantine_count": quarantine,
                    "auto_stage_count": auto_stage,
                }
            )

            c.execute(
                """
                UPDATE jobs
                SET status=?, disposition=?, summary_json=?, updated_at=?
                WHERE id=?
                """,
                (status, disposition, json.dumps(summary, sort_keys=True), now, job_id),
            )

        if status != current_status or disposition != current_disposition:
            self.event(
                job_id=job_id,
                event_type="JOB_STATE_RECONCILED",
                detail={
                    "previous_status": current_status,
                    "previous_disposition": current_disposition,
                    "status": status,
                    "disposition": disposition,
                    "artifact_count": total,
                    "staged_count": staged,
                    "approved_count": approved,
                    "rejected_count": rejected,
                    "review_required_count": review_required,
                    "quarantine_count": quarantine,
                },
            )
        result = self.get_job(job_id, include_artifacts=True)
        if result is None:
            raise KeyError(job_id)
        return result

    def reconcile_all_jobs(self) -> int:
        """Backfill stale parent job state after an upgrade or restart."""
        with self.connect() as c:
            job_ids = [str(row["id"]) for row in c.execute("SELECT id FROM jobs").fetchall()]
        for job_id in job_ids:
            self.reconcile_job(job_id)
        return len(job_ids)

    def update_job_status(self, job_id: str, status: str, *, note: str = "") -> bool:
        now = utc_now()
        with self.connect() as c:
            cur = c.execute(
                "UPDATE jobs SET status=?, updated_at=? WHERE id=?",
                (status, now, job_id),
            )
            changed = cur.rowcount > 0
        if changed:
            self.event(job_id=job_id, event_type="JOB_STATUS_CHANGED", detail={"status": status, "note": note})
        return changed

    def update_artifact_status(
        self,
        artifact_id: str,
        *,
        status: str,
        disposition: Optional[str] = None,
        note: str = "",
    ) -> bool:
        now = utc_now()
        with self.connect() as c:
            row = c.execute("SELECT job_id FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
            if not row:
                return False
            if disposition is None:
                cur = c.execute(
                    "UPDATE artifacts SET status=?, updated_at=? WHERE id=?",
                    (status, now, artifact_id),
                )
            else:
                cur = c.execute(
                    "UPDATE artifacts SET status=?, disposition=?, updated_at=? WHERE id=?",
                    (status, disposition, now, artifact_id),
                )
            changed = cur.rowcount > 0
            job_id = row["job_id"]
        if changed:
            self.event(
                job_id=job_id,
                artifact_id=artifact_id,
                event_type="ARTIFACT_STATUS_CHANGED",
                detail={"status": status, "disposition": disposition, "note": note},
            )
        return changed

    def event(
        self,
        *,
        event_type: str,
        detail: Optional[dict[str, Any]] = None,
        job_id: Optional[str] = None,
        artifact_id: Optional[str] = None,
    ) -> None:
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO audit_events(job_id, artifact_id, event_type, detail_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    artifact_id,
                    event_type,
                    json.dumps(detail or {}, sort_keys=True),
                    utc_now(),
                ),
            )

    def get_job(self, job_id: str, *, include_artifacts: bool = True) -> Optional[dict[str, Any]]:
        with self.connect() as c:
            job_row = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not job_row:
                return None
            job = self._row(job_row)
            if include_artifacts:
                rows = c.execute(
                    "SELECT * FROM artifacts WHERE job_id=? ORDER BY created_at, relative_path",
                    (job_id,),
                ).fetchall()
                job["artifacts"] = [self._row(row) for row in rows]
        return job

    def list_superseded_with_staging(self, *, limit: int = 5000) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 50000))
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM artifacts
                WHERE status='SUPERSEDED' AND staged_path IS NOT NULL
                ORDER BY updated_at, id
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._row(row) or {} for row in rows]

    def list_jobs(
        self,
        *,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
        with self.connect() as c:
            if status:
                rows = c.execute(
                    "SELECT * FROM jobs WHERE status=? ORDER BY updated_at DESC, id DESC LIMIT ? OFFSET ?",
                    (status, limit, offset),
                ).fetchall()
            else:
                rows = c.execute(
                    "SELECT * FROM jobs ORDER BY updated_at DESC, id DESC LIMIT ? OFFSET ?",
                    (limit, offset),
                ).fetchall()
        return [self._row(row) for row in rows]

    def queue_counts(self) -> dict[str, int]:
        with self.connect() as c:
            rows = c.execute(
                "SELECT status, COUNT(*) AS n FROM jobs GROUP BY status"
            ).fetchall()
            arows = c.execute(
                "SELECT disposition, COUNT(*) AS n FROM artifacts GROUP BY disposition"
            ).fetchall()
        return {
            "jobs_total": sum(int(r["n"]) for r in rows),
            **{f"jobs_{r['status'].lower()}": int(r["n"]) for r in rows},
            **{f"artifacts_{r['disposition'].lower()}": int(r["n"]) for r in arows},
        }

    def list_events(self, *, job_id: Optional[str] = None, limit: int = 200) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 1000))
        with self.connect() as c:
            if job_id:
                rows = c.execute(
                    "SELECT * FROM audit_events WHERE job_id=? ORDER BY seq DESC LIMIT ?",
                    (job_id, limit),
                ).fetchall()
            else:
                rows = c.execute(
                    "SELECT * FROM audit_events ORDER BY seq DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._row(row) for row in rows]
