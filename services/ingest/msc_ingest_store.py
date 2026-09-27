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

                    CREATE TABLE IF NOT EXISTS artifact_people (
                        artifact_id TEXT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
                        person_ref TEXT NOT NULL,
                        relationship_role TEXT NOT NULL,
                        confidence REAL NOT NULL,
                        source TEXT NOT NULL,
                        actor TEXT NOT NULL,
                        note TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY(artifact_id, person_ref, relationship_role)
                    );

                    CREATE INDEX IF NOT EXISTS idx_artifact_people_person
                    ON artifact_people(person_ref, artifact_id);

                    CREATE TABLE IF NOT EXISTS artifact_people_revisions (
                        seq INTEGER PRIMARY KEY AUTOINCREMENT,
                        revision_id TEXT NOT NULL UNIQUE,
                        artifact_id TEXT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
                        people_json TEXT NOT NULL,
                        actor TEXT NOT NULL,
                        note TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_artifact_people_revisions_artifact
                    ON artifact_people_revisions(artifact_id, seq DESC);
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

    @staticmethod
    def _normalize_people(people: list[dict[str, Any]]) -> list[dict[str, Any]]:
        allowed_roles = {
            "subject", "participant", "sender", "recipient", "mentioned",
            "depicted", "author", "related", "uploader",
        }
        normalized: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for raw in people:
            if not isinstance(raw, dict):
                raise ValueError("each artifact person relationship must be an object")
            person_ref = str(raw.get("person_ref") or "").strip()
            role = str(raw.get("relationship_role") or raw.get("role") or "related").strip().lower()
            if not person_ref or len(person_ref) > 128 or any(ch in person_ref for ch in ("/", "\\", "\x00")):
                raise ValueError("invalid person_ref")
            if role not in allowed_roles:
                raise ValueError(f"unsupported artifact person role: {role}")
            confidence = float(raw.get("confidence", 1.0))
            if confidence < 0 or confidence > 1:
                raise ValueError("artifact person confidence must be between 0 and 1")
            source = str(raw.get("source") or "owner_review").strip()[:128] or "owner_review"
            key = (person_ref, role)
            if key in seen:
                continue
            seen.add(key)
            normalized.append({
                "person_ref": person_ref,
                "relationship_role": role,
                "confidence": confidence,
                "source": source,
            })
        normalized.sort(key=lambda item: (item["person_ref"].lower(), item["relationship_role"]))
        return normalized

    def artifact_people(self, artifact_id: str) -> list[dict[str, Any]]:
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT person_ref,relationship_role,confidence,source,actor,note,
                       created_at,updated_at
                FROM artifact_people
                WHERE artifact_id=?
                ORDER BY person_ref COLLATE NOCASE, relationship_role
                """,
                (artifact_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def artifact_people_revisions(self, artifact_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT revision_id,artifact_id,people_json,actor,note,created_at
                FROM artifact_people_revisions
                WHERE artifact_id=?
                ORDER BY seq DESC LIMIT ?
                """,
                (artifact_id, limit),
            ).fetchall()
        output = []
        for row in rows:
            item = dict(row)
            item["people"] = json.loads(item.pop("people_json") or "[]")
            output.append(item)
        return output

    def replace_artifact_people(
        self,
        artifact_id: str,
        people: list[dict[str, Any]],
        *,
        actor: str = "operator",
        note: str = "",
    ) -> list[dict[str, Any]]:
        normalized = self._normalize_people(people)
        actor = str(actor or "operator").strip()[:128] or "operator"
        note = str(note or "")[:4000]
        now = utc_now()
        with self.connect() as c:
            artifact = c.execute(
                "SELECT job_id,status FROM artifacts WHERE id=?",
                (artifact_id,),
            ).fetchone()
            if artifact is None:
                raise KeyError(artifact_id)
            if str(artifact["status"] or "") == "SUPERSEDED":
                raise ValueError("superseded artifacts are immutable; edit the replacement artifact")
            c.execute("DELETE FROM artifact_people WHERE artifact_id=?", (artifact_id,))
            for item in normalized:
                c.execute(
                    """
                    INSERT INTO artifact_people(
                        artifact_id,person_ref,relationship_role,confidence,
                        source,actor,note,created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        artifact_id,
                        item["person_ref"],
                        item["relationship_role"],
                        item["confidence"],
                        item["source"],
                        actor,
                        note,
                        now,
                        now,
                    ),
                )
            revision_id = "people_" + __import__("uuid").uuid4().hex
            c.execute(
                """
                INSERT INTO artifact_people_revisions(
                    revision_id,artifact_id,people_json,actor,note,created_at
                ) VALUES(?,?,?,?,?,?)
                """,
                (
                    revision_id,
                    artifact_id,
                    json.dumps(normalized, sort_keys=True),
                    actor,
                    note,
                    now,
                ),
            )
            c.execute(
                "UPDATE artifacts SET updated_at=? WHERE id=?",
                (now, artifact_id),
            )
            c.execute(
                "UPDATE jobs SET updated_at=? WHERE id=?",
                (now, artifact["job_id"]),
            )
            job_id = str(artifact["job_id"])
        self.event(
            job_id=job_id,
            artifact_id=artifact_id,
            event_type="ARTIFACT_PEOPLE_UPDATED",
            detail={
                "revision_id": revision_id,
                "people": normalized,
                "actor": actor,
                "note": note,
            },
        )
        self.reconcile_job(job_id)
        return self.artifact_people(artifact_id)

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
            initial_people: list[tuple[str, str, float, str]] = []
            if artifact.get("person_ref"):
                initial_people.append((
                    str(artifact["person_ref"]),
                    "subject",
                    float(artifact.get("confidence", 0.5)),
                    "classifier",
                ))
            metadata = artifact.get("metadata") if isinstance(artifact.get("metadata"), dict) else {}
            package = metadata.get("package") if isinstance(metadata.get("package"), dict) else {}
            related = metadata.get("related_person_refs")
            if not isinstance(related, list):
                related = package.get("related_person_refs") if isinstance(package.get("related_person_refs"), list) else []
            trusted = bool(package.get("trusted_package_manifest"))
            for value in related:
                person_ref = str(value or "").strip()
                if person_ref:
                    initial_people.append((
                        person_ref,
                        "participant",
                        0.99 if trusted else float(artifact.get("confidence", 0.5)),
                        "trusted_package_manifest" if trusted else "classifier_metadata",
                    ))
            seen: set[tuple[str, str]] = set()
            for person_ref, role, confidence, source in initial_people:
                key = (person_ref, role)
                if key in seen:
                    continue
                seen.add(key)
                c.execute(
                    """
                    INSERT OR IGNORE INTO artifact_people(
                        artifact_id,person_ref,relationship_role,confidence,
                        source,actor,note,created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        artifact["id"], person_ref, role, confidence, source,
                        "ingest", "initial ingest relationship", now, now,
                    ),
                )

    def replace_artifact_metadata(
        self,
        artifact_id: str,
        metadata: dict[str, Any],
        *,
        note: str = "",
    ) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as c:
            row = c.execute(
                "SELECT job_id FROM artifacts WHERE id=?",
                (artifact_id,),
            ).fetchone()
            if row is None:
                raise KeyError(artifact_id)
            c.execute(
                "UPDATE artifacts SET metadata_json=?, updated_at=? WHERE id=?",
                (json.dumps(metadata or {}, sort_keys=True), now, artifact_id),
            )
            job_id = str(row["job_id"])
            updated = c.execute(
                "SELECT * FROM artifacts WHERE id=?",
                (artifact_id,),
            ).fetchone()
        self.event(
            job_id=job_id,
            artifact_id=artifact_id,
            event_type="ARTIFACT_METADATA_UPDATED",
            detail={"note": note},
        )
        result = self._row(updated)
        if result is None:
            raise KeyError(artifact_id)
        return result

    def supersede_unresolved_by_sha(
        self,
        sha256: str,
        *,
        winner_artifact_id: str,
        winner_job_id: str,
    ) -> list[str]:
        """Retire older unresolved copies when trusted package provenance arrives.

        This is deliberately narrow: only STAGED REVIEW_REQUIRED/QUARANTINE
        artifacts with identical bytes in other jobs are superseded. Approved,
        rejected, or already package-resolved artifacts are never rewritten.
        """
        now = utc_now()
        superseded: list[str] = []
        affected_jobs: set[str] = set()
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
                        reason=reason || '; superseded by trusted package artifact ' || ?,
                        updated_at=?
                    WHERE id=?
                    """,
                    (winner_artifact_id, now, row["id"]),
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
                    "sha256": sha256,
                    "reason": "trusted package supplied stronger provenance for identical bytes",
                },
            )
        for job_id in affected_jobs:
            self.reconcile_job(job_id)
        return superseded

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

    def patch_job_summary(
        self,
        job_id: str,
        patch: dict[str, Any],
        *,
        event_type: str | None = None,
    ) -> dict[str, Any]:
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
        if event_type:
            self.event(
                job_id=job_id,
                event_type=event_type,
                detail={"summary_patch": patch},
            )
        result = self.get_job(job_id, include_artifacts=True)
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

    def job_inventory(
        self,
        *,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
        with self.connect() as c:
            if status:
                total = int(
                    c.execute(
                        "SELECT COUNT(*) FROM jobs WHERE status=?",
                        (status,),
                    ).fetchone()[0]
                )
                rows = c.execute(
                    """
                    SELECT * FROM jobs
                    WHERE status=?
                    ORDER BY updated_at DESC, id DESC
                    LIMIT ? OFFSET ?
                    """,
                    (status, limit, offset),
                ).fetchall()
            else:
                total = int(c.execute("SELECT COUNT(*) FROM jobs").fetchone()[0])
                rows = c.execute(
                    """
                    SELECT * FROM jobs
                    ORDER BY updated_at DESC, id DESC
                    LIMIT ? OFFSET ?
                    """,
                    (limit, offset),
                ).fetchall()
        jobs = [self._row(row) for row in rows]
        next_offset = offset + len(jobs)
        return {
            "total": total,
            "offset": offset,
            "limit": limit,
            "jobs": jobs,
            "next_offset": next_offset if next_offset < total else None,
            "complete": next_offset >= total,
        }

    def list_jobs(
        self,
        *,
        status: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        return self.job_inventory(
            status=status,
            limit=limit,
            offset=0,
        )["jobs"]

    def artifact_inventory(
        self,
        *,
        limit: int = 5000,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Return a lightweight, pageable inventory for cross-service reconciliation."""
        limit = max(1, min(int(limit), 10000))
        offset = max(0, int(offset))
        with self.connect() as c:
            total = int(c.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0])
            rows = c.execute(
                """
                SELECT id
                FROM artifacts
                ORDER BY id
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        artifact_ids = [
            str(row["id"])
            for row in rows
            if str(row["id"] or "").strip()
        ]
        next_offset = offset + len(artifact_ids)
        return {
            "total": total,
            "offset": offset,
            "limit": limit,
            "artifact_ids": artifact_ids,
            "next_offset": next_offset if next_offset < total else None,
            "complete": next_offset >= total,
        }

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
