from __future__ import annotations

import uuid
from pathlib import PurePosixPath
from typing import Any, Optional

from msc_ingest_store import IngestStore, utc_now


_ALLOWED_ACTIONS = {"APPROVE", "REROUTE", "REJECT"}


def normalize_route(value: str) -> str:
    raw = str(value or "").strip().replace("\\", "/")
    if not raw:
        raise ValueError("route is required")
    path = PurePosixPath(raw)
    if path.is_absolute():
        raise ValueError("absolute routes are not allowed")
    parts = [part for part in path.parts if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise ValueError("unsafe route")
    if any("\x00" in part for part in parts):
        raise ValueError("NUL byte in route")
    return "/".join(parts)


def normalize_person_ref(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    person_ref = str(value).strip()
    if not person_ref:
        return None
    if len(person_ref) > 128:
        raise ValueError("person_ref is too long")
    if any(ch in person_ref for ch in ("/", "\\", "\x00")):
        raise ValueError("unsafe person_ref")
    return person_ref


class IngestReview:
    """Append-only human review ledger for staged ingest artifacts.

    Classification output remains immutable. Review decisions supply an effective
    route/person override and readiness state without opening a downstream DB.
    """

    def __init__(self, store: IngestStore):
        self.store = store
        self.initialize()

    def initialize(self) -> None:
        with self.store.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS artifact_decisions (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    decision_id TEXT NOT NULL UNIQUE,
                    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                    artifact_id TEXT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
                    action TEXT NOT NULL,
                    route TEXT,
                    person_ref TEXT,
                    actor TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_artifact_decisions_artifact
                ON artifact_decisions(artifact_id, seq DESC);

                CREATE INDEX IF NOT EXISTS idx_artifact_decisions_job
                ON artifact_decisions(job_id, seq DESC);
                """
            )

    @staticmethod
    def _row(row: Any) -> Optional[dict[str, Any]]:
        return dict(row) if row is not None else None

    def _latest_decision(self, c: Any, artifact_id: str) -> Optional[dict[str, Any]]:
        row = c.execute(
            """
            SELECT * FROM artifact_decisions
            WHERE artifact_id=?
            ORDER BY seq DESC
            LIMIT 1
            """,
            (artifact_id,),
        ).fetchone()
        return self._row(row)

    def get_artifact(self, artifact_id: str) -> Optional[dict[str, Any]]:
        with self.store.connect() as c:
            row = c.execute("SELECT * FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
            if row is None:
                return None
            artifact = self.store._row(row)
            latest = self._latest_decision(c, artifact_id)
        artifact["latest_decision"] = latest
        artifact["effective_route"] = (
            latest.get("route") if latest and latest.get("route") else artifact["proposed_route"]
        )
        artifact["effective_person_ref"] = (
            latest.get("person_ref") if latest else artifact.get("person_ref")
        )
        artifact["authoritative_write_performed"] = False
        return artifact

    def review_queue(
        self,
        *,
        limit: int = 1000,
        status: str = "STAGED",
        dispositions: tuple[str, ...] = ("REVIEW_REQUIRED", "QUARANTINE"),
    ) -> list[dict[str, Any]]:
        """Return actionable review rows across jobs without reading artifact bytes."""
        limit = max(1, min(int(limit), 5000))
        wanted_status = str(status or "STAGED").strip().upper()
        wanted_dispositions = tuple(
            str(value).strip().upper() for value in dispositions if str(value).strip()
        )
        if not wanted_dispositions:
            return []
        placeholders = ",".join("?" for _ in wanted_dispositions)
        sql = f"""
            SELECT
                a.*,
                j.source_name,
                j.source_project,
                d.decision_id AS decision_id,
                d.action AS decision_action,
                d.route AS decision_route,
                d.person_ref AS decision_person_ref,
                d.created_at AS decision_at
            FROM artifacts a
            JOIN jobs j ON j.id = a.job_id
            LEFT JOIN artifact_decisions d
              ON d.seq = (
                SELECT MAX(d2.seq)
                FROM artifact_decisions d2
                WHERE d2.artifact_id = a.id
              )
            WHERE a.status=? AND a.disposition IN ({placeholders})
            ORDER BY a.updated_at DESC, a.id
            LIMIT ?
        """
        params = (wanted_status, *wanted_dispositions, limit)
        with self.store.connect() as c:
            rows = c.execute(sql, params).fetchall()

        result: list[dict[str, Any]] = []
        for row in rows:
            item = self.store._row(row)
            latest_exists = item.get("decision_action") is not None
            item["effective_route"] = (
                item.get("decision_route") or item.get("proposed_route")
            )
            item["effective_person_ref"] = (
                item.get("decision_person_ref") if latest_exists else item.get("person_ref")
            )
            item["authoritative_write_performed"] = False
            result.append(item)
        return result

    def list_decisions(self, artifact_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM artifact_decisions
                WHERE artifact_id=?
                ORDER BY seq DESC
                LIMIT ?
                """,
                (artifact_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def decide(
        self,
        artifact_id: str,
        *,
        action: str,
        route: Optional[str] = None,
        person_ref: Optional[str] = None,
        actor: str = "operator",
        note: str = "",
    ) -> dict[str, Any]:
        action = str(action or "").strip().upper()
        if action not in _ALLOWED_ACTIONS:
            raise ValueError(f"unsupported action: {action}")

        actor = str(actor or "operator").strip()[:128] or "operator"
        note = str(note or "")[:4000]
        requested_person = normalize_person_ref(person_ref)
        now = utc_now()
        decision_id = "dec_" + uuid.uuid4().hex

        with self.store.connect() as c:
            artifact_row = c.execute(
                "SELECT * FROM artifacts WHERE id=?", (artifact_id,)
            ).fetchone()
            if artifact_row is None:
                raise KeyError("artifact_not_found")

            artifact = self.store._row(artifact_row)
            latest = self._latest_decision(c, artifact_id)

            current_route = (
                latest.get("route")
                if latest and latest.get("route")
                else artifact["proposed_route"]
            )
            current_person = (
                latest.get("person_ref") if latest else artifact.get("person_ref")
            )

            if artifact["status"] == "REJECTED":
                raise ValueError("rejected artifacts are terminal; re-ingest to reconsider")
            if artifact["status"] == "APPROVED" and action == "REROUTE":
                raise ValueError("approved artifacts cannot be rerouted; reject or re-ingest")

            if action == "REROUTE":
                effective_route = normalize_route(route or "")
                effective_person = (
                    requested_person if person_ref is not None else current_person
                )
                new_status = "STAGED"
                new_disposition = "REVIEW_REQUIRED"
            elif action == "APPROVE":
                effective_route = normalize_route(route or current_route)
                effective_person = (
                    requested_person if person_ref is not None else current_person
                )
                new_status = "APPROVED"
                new_disposition = "APPROVED_FOR_DOWNSTREAM_IMPORT"
            else:
                effective_route = normalize_route(current_route)
                effective_person = current_person
                new_status = "REJECTED"
                new_disposition = "REJECTED"

            c.execute(
                """
                INSERT INTO artifact_decisions(
                    decision_id, job_id, artifact_id, action, route,
                    person_ref, actor, note, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    decision_id,
                    artifact["job_id"],
                    artifact_id,
                    action,
                    effective_route,
                    effective_person,
                    actor,
                    note,
                    now,
                ),
            )
            c.execute(
                """
                UPDATE artifacts
                SET status=?, disposition=?, updated_at=?
                WHERE id=?
                """,
                (new_status, new_disposition, now, artifact_id),
            )
            c.execute(
                "UPDATE jobs SET updated_at=? WHERE id=?",
                (now, artifact["job_id"]),
            )

        detail = {
            "decision_id": decision_id,
            "action": action,
            "effective_route": effective_route,
            "effective_person_ref": effective_person,
            "actor": actor,
            "note": note,
            "authoritative_write_performed": False,
        }
        self.store.event(
            job_id=artifact["job_id"],
            artifact_id=artifact_id,
            event_type="ARTIFACT_REVIEW_DECISION",
            detail=detail,
        )
        return {
            **detail,
            "artifact_id": artifact_id,
            "job_id": artifact["job_id"],
            "status": new_status,
            "disposition": new_disposition,
            "created_at": now,
        }

    def ready_for_promotion(self, *, limit: int = 100) -> list[dict[str, Any]]:
        """Return immutable handoff envelopes; this method performs no import."""
        limit = max(1, min(int(limit), 500))
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT
                    a.*,
                    j.source_name,
                    j.source_sha256,
                    j.source_project
                FROM artifacts a
                JOIN jobs j ON j.id = a.job_id
                WHERE a.status='APPROVED'
                ORDER BY a.updated_at, a.id
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

            envelopes: list[dict[str, Any]] = []
            for row in rows:
                raw = dict(row)
                latest = self._latest_decision(c, raw["id"])
                if not latest or latest.get("action") != "APPROVE":
                    continue
                envelopes.append(
                    {
                        "schema": "MSC-INGEST-PROMOTION-ENVELOPE-1.0",
                        "mode": "HANDOFF_ONLY",
                        "job_id": raw["job_id"],
                        "artifact_id": raw["id"],
                        "source": {
                            "name": raw["source_name"],
                            "sha256": raw["source_sha256"],
                            "project": raw["source_project"],
                        },
                        "artifact": {
                            "relative_path": raw["relative_path"],
                            "sha256": raw["sha256"],
                            "size_bytes": raw["size_bytes"],
                            "staged_path": raw["staged_path"],
                            "domain": raw["domain"],
                            "artifact_type": raw["artifact_type"],
                            "classification_person_ref": raw["person_ref"],
                            "classification_route": raw["proposed_route"],
                            "confidence": raw["confidence"],
                        },
                        "approval": {
                            "decision_id": latest["decision_id"],
                            "actor": latest["actor"],
                            "approved_at": latest["created_at"],
                            "effective_route": latest["route"],
                            "effective_person_ref": latest["person_ref"],
                        },
                        "authoritative_write_performed": False,
                    }
                )
        return envelopes
