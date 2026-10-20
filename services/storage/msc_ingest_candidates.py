"""Shared review-gated ingest candidate registry for native MSC node stores."""
from __future__ import annotations

import datetime
import json
import uuid
from typing import Any, Callable


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def ensure_ingest_candidate_schema(connect: Callable[[], Any]) -> None:
    with connect() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS ingest_artifact_candidates (
                candidate_id TEXT PRIMARY KEY,
                artifact_id TEXT NOT NULL UNIQUE,
                job_id TEXT,
                source_name TEXT,
                source_project TEXT,
                relative_path TEXT NOT NULL,
                artifact_sha256 TEXT NOT NULL,
                person_id TEXT,
                confidence REAL NOT NULL,
                payload_json TEXT NOT NULL,
                status TEXT NOT NULL,
                reviewed_by TEXT,
                review_note TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_ingest_candidate_status
                ON ingest_artifact_candidates(status,updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_ingest_candidate_person
                ON ingest_artifact_candidates(person_id,status,updated_at DESC);
            """
        )
        columns = {
            str(row["name"])
            for row in c.execute(
                "PRAGMA table_info(ingest_artifact_candidates)"
            ).fetchall()
        }
        if "source_state" not in columns:
            c.execute(
                """
                ALTER TABLE ingest_artifact_candidates
                ADD COLUMN source_state TEXT NOT NULL DEFAULT 'active'
                """
            )
        if "source_state_note" not in columns:
            c.execute(
                """
                ALTER TABLE ingest_artifact_candidates
                ADD COLUMN source_state_note TEXT NOT NULL DEFAULT ''
                """
            )
        if "source_state_updated_at" not in columns:
            c.execute(
                """
                ALTER TABLE ingest_artifact_candidates
                ADD COLUMN source_state_updated_at TEXT
                """
            )
        c.execute(
            """
            UPDATE ingest_artifact_candidates
            SET source_state_updated_at=COALESCE(source_state_updated_at,updated_at)
            WHERE source_state_updated_at IS NULL
            """
        )
        c.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_ingest_candidate_source_state
            ON ingest_artifact_candidates(source_state,status,updated_at DESC)
            """
        )


def _row(row: Any) -> dict[str, Any]:
    item = dict(row)
    try:
        item["payload"] = json.loads(item.pop("payload_json"))
    except Exception:
        item["payload"] = {}
        item.pop("payload_json", None)
    return item


def register_ingest_candidate(
    connect: Callable[[], Any],
    *,
    prefix: str,
    artifact_id: str,
    job_id: str | None,
    source_name: str | None,
    source_project: str | None,
    relative_path: str,
    artifact_sha256: str,
    person_id: str | None,
    confidence: float,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    artifact_id = str(artifact_id or "").strip()
    relative_path = str(relative_path or "").strip()
    artifact_sha256 = str(artifact_sha256 or "").strip().lower()
    person_id = str(person_id or "").strip() or None
    confidence = max(0.0, min(1.0, float(confidence)))
    if not artifact_id or not relative_path or not artifact_sha256:
        raise ValueError(
            "artifact_id, relative_path, and artifact_sha256 are required"
        )
    ts = utc_now()
    payload_json = json.dumps(
        payload or {},
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    with connect() as c:
        existing = c.execute(
            """
            SELECT * FROM ingest_artifact_candidates
            WHERE artifact_id=?
            """,
            (artifact_id,),
        ).fetchone()
        if existing is not None:
            existing_status = str(existing["status"] or "").strip().lower()
            source_state = str(existing["source_state"] or "active").strip().lower()
            if existing_status == "pending":
                c.execute(
                    """
                    UPDATE ingest_artifact_candidates
                    SET job_id=?,source_name=?,source_project=?,relative_path=?,
                        artifact_sha256=?,person_id=?,confidence=?,payload_json=?,
                        source_state='active',source_state_note='',
                        source_state_updated_at=?,updated_at=?
                    WHERE artifact_id=?
                    """,
                    (
                        str(job_id or "")[:300] or None,
                        str(source_name or "")[:500] or None,
                        str(source_project or "")[:500] or None,
                        relative_path[:2000],
                        artifact_sha256[:128],
                        person_id[:300] if person_id else None,
                        confidence,
                        payload_json,
                        ts,
                        ts,
                        artifact_id,
                    ),
                )
                existing = c.execute(
                    """
                    SELECT * FROM ingest_artifact_candidates
                    WHERE artifact_id=?
                    """,
                    (artifact_id,),
                ).fetchone()
            elif source_state != "active":
                # Preserve the owner's reviewed status/payload. Reactivating a
                # route must never erase or rewrite an owner decision.
                c.execute(
                    """
                    UPDATE ingest_artifact_candidates
                    SET source_state='active',source_state_note='',
                        source_state_updated_at=?,updated_at=?
                    WHERE artifact_id=?
                    """,
                    (ts, ts, artifact_id),
                )
                existing = c.execute(
                    """
                    SELECT * FROM ingest_artifact_candidates
                    WHERE artifact_id=?
                    """,
                    (artifact_id,),
                ).fetchone()
            return _row(existing)


        candidate_id = (
            str(prefix or "candidate").strip().lower().replace("_", "-")
            + "-"
            + uuid.uuid4().hex
        )
        c.execute(
            """
            INSERT INTO ingest_artifact_candidates(
                candidate_id,artifact_id,job_id,source_name,source_project,
                relative_path,artifact_sha256,person_id,confidence,payload_json,
                status,reviewed_by,review_note,created_at,updated_at,
                source_state,source_state_note,source_state_updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,'pending',NULL,NULL,?,?,'active','',?)
            """,
            (
                candidate_id,
                artifact_id,
                str(job_id or "")[:300] or None,
                str(source_name or "")[:500] or None,
                str(source_project or "")[:500] or None,
                relative_path[:2000],
                artifact_sha256[:128],
                person_id[:300] if person_id else None,
                confidence,
                payload_json,
                ts,
                ts,
                ts,
            ),
        )
        row = c.execute(
            """
            SELECT * FROM ingest_artifact_candidates
            WHERE candidate_id=?
            """,
            (candidate_id,),
        ).fetchone()
    return _row(row)


def list_ingest_candidates(
    connect: Callable[[], Any],
    *,
    status: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit), 1000))
    with connect() as c:
        if status:
            rows = c.execute(
                """
                SELECT * FROM ingest_artifact_candidates
                WHERE status=? AND source_state='active'
                ORDER BY updated_at DESC,candidate_id DESC
                LIMIT ?
                """,
                (str(status).strip().lower(), limit),
            ).fetchall()
        else:
            rows = c.execute(
                """
                SELECT * FROM ingest_artifact_candidates
                ORDER BY updated_at DESC,candidate_id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [_row(row) for row in rows]


def list_ingest_candidates_for_job(
    connect: Callable[[], Any],
    job_id: str,
    *,
    status: str | None = None,
    limit: int = 5000,
) -> list[dict[str, Any]]:
    job_id = str(job_id or "").strip()
    if not job_id:
        return []
    limit = max(1, min(int(limit), 10000))
    with connect() as c:
        if status:
            rows = c.execute(
                """
                SELECT * FROM ingest_artifact_candidates
                WHERE job_id=? AND status=? AND source_state='active'
                ORDER BY updated_at ASC,candidate_id ASC
                LIMIT ?
                """,
                (job_id, str(status).strip().lower(), limit),
            ).fetchall()
        else:
            rows = c.execute(
                """
                SELECT * FROM ingest_artifact_candidates
                WHERE job_id=? AND source_state='active'
                ORDER BY updated_at ASC,candidate_id ASC
                LIMIT ?
                """,
                (job_id, limit),
            ).fetchall()
    return [_row(row) for row in rows]


def ingest_candidate_counts(connect: Callable[[], Any]) -> dict[str, int]:
    with connect() as c:
        rows = c.execute(
            """
            SELECT status,COUNT(*) AS n
            FROM ingest_artifact_candidates
            WHERE source_state='active'
            GROUP BY status
            """
        ).fetchall()
        retired = int(
            c.execute(
                """
                SELECT COUNT(*) FROM ingest_artifact_candidates
                WHERE source_state!='active'
                """
            ).fetchone()[0]
        )
        total = int(
            c.execute(
                "SELECT COUNT(*) FROM ingest_artifact_candidates"
            ).fetchone()[0]
        )
    counts = {str(row["status"]): int(row["n"]) for row in rows}
    return {
        "total": total,
        "active": sum(counts.values()),
        "retired": retired,
        "pending": counts.get("pending", 0),
        "approved": counts.get("approved", 0),
        "rejected": counts.get("rejected", 0),
        "outdated": counts.get("outdated", 0),
    }


def ingest_candidate_counts_for_artifacts(
    connect: Callable[[], Any],
    artifact_ids: list[str] | tuple[str, ...] | set[str],
) -> dict[str, int]:
    ids = sorted({
        str(value or "").strip()
        for value in (artifact_ids or [])
        if str(value or "").strip()
    })
    if not ids:
        return {
            "total": 0,
            "active": 0,
            "retired": 0,
            "pending": 0,
            "approved": 0,
            "rejected": 0,
            "outdated": 0,
        }

    counts: dict[str, int] = {}
    total = 0
    retired = 0
    chunk_size = 400
    with connect() as c:
        for start in range(0, len(ids), chunk_size):
            chunk = ids[start:start + chunk_size]
            placeholders = ",".join("?" for _ in chunk)
            rows = c.execute(
                f"""
                SELECT status,source_state,COUNT(*) AS n
                FROM ingest_artifact_candidates
                WHERE artifact_id IN ({placeholders})
                GROUP BY status,source_state
                """,
                tuple(chunk),
            ).fetchall()
            for row in rows:
                n = int(row["n"])
                total += n
                if str(row["source_state"] or "active") != "active":
                    retired += n
                    continue
                status = str(row["status"] or "")
                counts[status] = counts.get(status, 0) + n

    active = sum(counts.values())
    return {
        "total": total,
        "active": active,
        "retired": retired,
        "pending": counts.get("pending", 0),
        "approved": counts.get("approved", 0),
        "rejected": counts.get("rejected", 0),
        "outdated": counts.get("outdated", 0),
    }


def retire_ingest_candidate(
    connect: Callable[[], Any],
    artifact_id: str,
    source_state: str,
    *,
    reviewer: str = "ingest",
    note: str = "",
) -> dict[str, Any] | None:
    artifact_id = str(artifact_id or "").strip()
    source_state = str(source_state or "").strip().lower()
    if source_state not in {"rerouted", "rejected", "superseded"}:
        raise ValueError("unsupported ingest candidate source state")
    if not artifact_id:
        raise ValueError("artifact_id is required")
    ts = utc_now()
    with connect() as c:
        row = c.execute(
            """
            SELECT * FROM ingest_artifact_candidates
            WHERE artifact_id=?
            """,
            (artifact_id,),
        ).fetchone()
        if row is None:
            return None
        c.execute(
            """
            UPDATE ingest_artifact_candidates
            SET source_state=?,source_state_note=?,source_state_updated_at=?,
                updated_at=?
            WHERE artifact_id=?
            """,
            (
                source_state,
                str(note or "")[:4000],
                ts,
                ts,
                artifact_id,
            ),
        )
        updated = c.execute(
            """
            SELECT * FROM ingest_artifact_candidates
            WHERE artifact_id=?
            """,
            (artifact_id,),
        ).fetchone()
    item = _row(updated)
    item["source_state_actor"] = str(reviewer or "ingest")[:200]
    return item


def set_ingest_candidate_status(
    connect: Callable[[], Any],
    artifact_id: str,
    status: str,
    *,
    reviewer: str = "ingest",
    note: str = "",
) -> dict[str, Any] | None:
    artifact_id = str(artifact_id or "").strip()
    status = str(status or "").strip().lower()
    if status not in {"pending", "approved", "rejected", "outdated"}:
        raise ValueError("unsupported ingest candidate status")
    if not artifact_id:
        raise ValueError("artifact_id is required")
    ts = utc_now()
    with connect() as c:
        row = c.execute(
            """
            SELECT * FROM ingest_artifact_candidates
            WHERE artifact_id=?
            """,
            (artifact_id,),
        ).fetchone()
        if row is None:
            return None
        c.execute(
            """
            UPDATE ingest_artifact_candidates
            SET status=?,reviewed_by=?,review_note=?,updated_at=?
            WHERE artifact_id=?
            """,
            (
                status,
                str(reviewer or "ingest")[:200],
                str(note or "")[:4000],
                ts,
                artifact_id,
            ),
        )
        updated = c.execute(
            """
            SELECT * FROM ingest_artifact_candidates
            WHERE artifact_id=?
            """,
            (artifact_id,),
        ).fetchone()
    return _row(updated)


def review_ingest_candidate(
    connect: Callable[[], Any],
    candidate_id: str,
    action: str,
    *,
    reviewer: str,
    note: str = "",
) -> dict[str, Any]:
    candidate_id = str(candidate_id or "").strip()
    action = str(action or "").strip().lower()
    reviewer = str(reviewer or "").strip()
    if action not in {"approved", "rejected", "outdated"}:
        raise ValueError("unsupported ingest candidate review action")
    if not candidate_id or not reviewer:
        raise ValueError("candidate_id and reviewer are required")
    ts = utc_now()
    with connect() as c:
        row = c.execute(
            """
            SELECT * FROM ingest_artifact_candidates
            WHERE candidate_id=?
            """,
            (candidate_id,),
        ).fetchone()
        if row is None:
            raise KeyError(candidate_id)
        if str(row["source_state"] or "active") != "active":
            raise ValueError("ingest candidate source is not active")
        if str(row["status"]) != "pending":
            return _row(row)
        c.execute(
            """
            UPDATE ingest_artifact_candidates
            SET status=?,reviewed_by=?,review_note=?,updated_at=?
            WHERE candidate_id=?
            """,
            (
                action,
                reviewer[:200],
                str(note or "")[:4000],
                ts,
                candidate_id,
            ),
        )
        updated = c.execute(
            """
            SELECT * FROM ingest_artifact_candidates
            WHERE candidate_id=?
            """,
            (candidate_id,),
        ).fetchone()
    return _row(updated)
