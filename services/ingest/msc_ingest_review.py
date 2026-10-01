from __future__ import annotations

import uuid
from pathlib import PurePosixPath
from typing import Any, Optional

from msc_ingest_store import IngestStore, utc_now


_ALLOWED_ACTIONS = {"APPROVE", "REROUTE", "REJECT"}

_ROUTING_DESTINATIONS = {
    "knowledge": {"label": "Knowledge", "person_scoped": True},
    "timeline": {"label": "Timeline / events", "person_scoped": True},
    "person": {"label": "People / identity", "person_scoped": True},
    "financial": {"label": "Financial review", "person_scoped": True, "candidate": True},
    "medical": {"label": "Medical review", "person_scoped": True, "candidate": True},
    "calendar": {"label": "Calendar review", "person_scoped": True, "candidate": True},
    "relational": {"label": "Relational review", "person_scoped": True, "candidate": True},
    "calibration": {"label": "Calibration review", "person_scoped": False, "candidate": True},
    "growth": {"label": "Growth / learning", "person_scoped": True},
    "multimodal": {"label": "Media analysis", "person_scoped": True},
    "archive": {"label": "Project archive", "person_scoped": False},
    "unclassified": {"label": "Needs classification", "person_scoped": False},
}


def routing_options() -> list[dict[str, Any]]:
    return [
        {"destination": key, **value}
        for key, value in _ROUTING_DESTINATIONS.items()
    ]


def route_for_destination(
    destination: str,
    person_ref: Optional[str] = None,
) -> str:
    destination = str(destination or "").strip().lower()
    if destination not in _ROUTING_DESTINATIONS:
        raise ValueError("unsupported ingest destination")
    person_ref = normalize_person_ref(person_ref)
    if destination == "unclassified":
        return "review/unclassified"
    if destination == "calibration":
        return "calibration/candidates"
    if destination == "archive":
        return "archive/project"
    suffix = person_ref or "unassigned"
    if _ROUTING_DESTINATIONS[destination].get("candidate"):
        return f"{destination}/candidates/{suffix}"
    return f"{destination}/{suffix}"


def effective_domain_for_route(route: str, fallback: str = "unclassified") -> str:
    parts = [
        part.strip().lower()
        for part in str(route or "").replace("\\", "/").split("/")
        if part.strip()
    ]
    fallback_domain = (
        str(fallback or "unclassified").strip().lower() or "unclassified"
    )
    if not parts:
        return fallback_domain
    first = parts[0]
    if first == "review":
        return "unclassified"
    if first in {"people", "person"}:
        # Legacy person-scoped routes use people/<person>/<domain>/...
        # Preserve person scope and recover the nested destination when present.
        for part in parts[2:]:
            if part in _ROUTING_DESTINATIONS and part not in {
                "people", "person", "unclassified"
            }:
                return part
        return fallback_domain
    return first if first in _ROUTING_DESTINATIONS else fallback_domain


def artifact_type_for_domain(domain: str, fallback: str) -> str:
    domain = str(domain or "").strip().lower()
    if domain in {"financial", "medical", "calendar", "relational"}:
        return f"{domain}_candidate"
    if domain == "calibration":
        return "calibration_candidate"
    if domain == "growth":
        return "growth_data"
    if domain == "timeline":
        return "timeline_or_event_data"
    if domain == "knowledge":
        return "knowledge_artifact"
    if domain == "person":
        return "person_artifact"
    if domain == "multimodal":
        return str(fallback or "media_artifact")
    if domain == "unclassified":
        return "unknown_artifact"
    return str(fallback or "unknown_artifact")


def route_is_explicitly_unassigned(route: Optional[str]) -> bool:
    parts = [
        part.strip().lower()
        for part in str(route or "").replace("\\", "/").split("/")
        if part.strip()
    ]
    return bool(parts) and parts[-1] == "unassigned"


def route_is_person_scoped(route: Optional[str]) -> bool:
    parts = [
        part.strip().lower()
        for part in str(route or "").replace("\\", "/").split("/")
        if part.strip()
    ]
    if parts and parts[0] in {"people", "person"}:
        return True
    domain = effective_domain_for_route(str(route or ""), "unclassified")
    return bool(
        (_ROUTING_DESTINATIONS.get(domain) or {}).get("person_scoped")
    )


def decision_person_is_authoritative(
    decision: Optional[dict[str, Any]],
) -> bool:
    if not decision:
        return False
    route = decision.get("route")
    return (
        route_is_explicitly_unassigned(route)
        or not route_is_person_scoped(route)
        or bool(str(decision.get("person_ref") or "").strip())
    )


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

    def __init__(self, store: IngestStore, *, reconcile_existing: bool = True):
        self.store = store
        self.reconcile_existing = bool(reconcile_existing)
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
        if self.reconcile_existing:
            self.store.reconcile_all_jobs()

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

    @staticmethod
    def _primary_person(people: list[dict[str, Any]]) -> Optional[str]:
        subjects = sorted({
            str(item.get("person_ref") or "").strip()
            for item in people
            if str(item.get("relationship_role") or "").lower() == "subject"
            and str(item.get("person_ref") or "").strip()
        })
        return subjects[0] if len(subjects) == 1 else None

    def get_artifact(self, artifact_id: str) -> Optional[dict[str, Any]]:
        with self.store.connect() as c:
            row = c.execute("SELECT * FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
            if row is None:
                return None
            artifact = self.store._row(row)
            latest = self._latest_decision(c, artifact_id)
        people = self.store.artifact_people(artifact_id)
        artifact["latest_decision"] = latest
        artifact["people"] = people
        artifact["people_revisions"] = self.store.artifact_people_revisions(artifact_id, limit=25)
        artifact["related_person_refs"] = sorted({
            str(item.get("person_ref") or "").strip()
            for item in people
            if str(item.get("person_ref") or "").strip()
        })
        artifact["classification_domain"] = artifact.get("domain")
        artifact["classification_artifact_type"] = artifact.get("artifact_type")
        artifact["classification_person_ref"] = artifact.get("person_ref")
        artifact["effective_route"] = (
            latest.get("route") if latest and latest.get("route") else artifact["proposed_route"]
        )
        if latest and not route_is_person_scoped(latest.get("route")):
            artifact["effective_person_ref"] = None
        elif decision_person_is_authoritative(latest):
            artifact["effective_person_ref"] = latest.get("person_ref")
        else:
            artifact["effective_person_ref"] = (
                (latest.get("person_ref") if latest else None)
                or artifact.get("person_ref")
                or self._primary_person(people)
            )
        artifact["effective_domain"] = effective_domain_for_route(
            artifact["effective_route"],
            str(artifact.get("domain") or "unclassified"),
        )
        metadata = (
            artifact.get("metadata")
            if isinstance(artifact.get("metadata"), dict)
            else {}
        )
        owner_review = (
            metadata.get("owner_review")
            if isinstance(metadata.get("owner_review"), dict)
            else {}
        )
        type_override = str(
            owner_review.get("artifact_type_override") or ""
        ).strip()
        artifact["effective_artifact_type"] = (
            type_override
            or artifact_type_for_domain(
                artifact["effective_domain"],
                str(artifact.get("artifact_type") or "unknown_artifact"),
            )
        )
        artifact["artifact_type_override"] = type_override or None
        artifact["workflow"] = self.store.workflow_for_artifact(
            artifact_id
        )
        artifact["authoritative_write_performed"] = False
        return artifact

    def enrich_job(self, job: dict[str, Any]) -> dict[str, Any]:
        enriched = dict(job or {})
        artifacts = []
        for raw in job.get("artifacts") or []:
            if not isinstance(raw, dict):
                continue
            artifact_id = str(raw.get("id") or "").strip()
            item = self.get_artifact(artifact_id) if artifact_id else None
            artifacts.append(item or dict(raw))
        enriched["artifacts"] = artifacts
        return enriched

    def decide_destination(
        self,
        artifact_id: str,
        *,
        destination: str,
        person_ref: Optional[str] = None,
        actor: str = "operator",
        note: str = "",
    ) -> dict[str, Any]:
        return self.decide(
            artifact_id,
            action="REROUTE",
            route=route_for_destination(destination, person_ref),
            person_ref=person_ref,
            actor=actor,
            note=note,
        )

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
            current_people = self.store.artifact_people(artifact_id)
            if latest and not route_is_person_scoped(latest.get("route")):
                current_person = None
            elif decision_person_is_authoritative(latest):
                current_person = latest.get("person_ref")
            else:
                current_person = (
                    (latest.get("person_ref") if latest else None)
                    or artifact.get("person_ref")
                    or self._primary_person(current_people)
                )

            if artifact["status"] == "REJECTED":
                raise ValueError("rejected artifacts are terminal; re-ingest to reconsider")
            if artifact["status"] == "SUPERSEDED":
                raise ValueError(
                    "superseded artifacts are terminal; review the trusted replacement artifact instead"
                )
            if action == "REROUTE":
                effective_route = normalize_route(route or "")
                effective_person = (
                    None
                    if not route_is_person_scoped(effective_route)
                    else requested_person
                    if person_ref is not None
                    else current_person
                )
                new_status = "STAGED"
                new_disposition = "REVIEW_REQUIRED"
            elif action == "APPROVE":
                effective_route = normalize_route(route or current_route)
                if person_ref is not None:
                    effective_person = (
                        requested_person
                        if route_is_person_scoped(effective_route)
                        else None
                    )
                elif route is not None and not route_is_person_scoped(
                    effective_route
                ):
                    # An explicit approve+reroute to a non-person destination
                    # intentionally clears person scope. A plain approval of the
                    # classifier's existing route must preserve its current
                    # person context instead of erasing provenance metadata.
                    effective_person = None
                else:
                    effective_person = current_person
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
        self.store.reconcile_job(artifact["job_id"])
        self.store.queue_projection_job(
            artifact["job_id"],
            reason="owner ingest review decision",
        )
        return {
            **detail,
            "artifact_id": artifact_id,
            "job_id": artifact["job_id"],
            "status": new_status,
            "disposition": new_disposition,
            "created_at": now,
        }

    def _promotion_envelope_from_row(
        self,
        c: Any,
        row: Any,
    ) -> Optional[dict[str, Any]]:
        raw = dict(row)
        latest = self._latest_decision(c, raw["id"])
        if not latest or latest.get("action") != "APPROVE":
            return None
        people = self.store.artifact_people(raw["id"])
        metadata = self.store._row(row).get("metadata", {})
        related = sorted({
            str(item.get("person_ref") or "").strip()
            for item in people
            if str(item.get("person_ref") or "").strip()
        })
        metadata = dict(metadata) if isinstance(metadata, dict) else {}
        metadata["related_person_refs"] = related
        metadata["artifact_people"] = people
        if latest and not route_is_person_scoped(latest.get("route")):
            effective_person = None
        elif decision_person_is_authoritative(latest):
            effective_person = latest.get("person_ref")
        else:
            effective_person = (
                latest.get("person_ref")
                or raw.get("person_ref")
                or self._primary_person(people)
            )
        effective_domain = effective_domain_for_route(
            latest.get("route"),
            str(raw.get("domain") or "unclassified"),
        )
        effective_artifact_type = artifact_type_for_domain(
            effective_domain,
            str(raw.get("artifact_type") or "unknown_artifact"),
        )
        return {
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
                "domain": effective_domain,
                "artifact_type": effective_artifact_type,
                "classification_domain": raw["domain"],
                "classification_artifact_type": raw["artifact_type"],
                "classification_person_ref": raw["person_ref"],
                "classification_route": raw["proposed_route"],
                "confidence": raw["confidence"],
                "people": people,
                "metadata": metadata,
            },
            "approval": {
                "decision_id": latest["decision_id"],
                "actor": latest["actor"],
                "approved_at": latest["created_at"],
                "effective_route": latest["route"],
                "effective_person_ref": effective_person,
            },
            "authoritative_write_performed": False,
        }

    def promotion_for_artifact(
        self,
        artifact_id: str,
    ) -> Optional[dict[str, Any]]:
        artifact_id = str(artifact_id or "").strip()
        if not artifact_id:
            return None
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT
                    a.*,
                    j.source_name,
                    j.source_sha256,
                    j.source_project
                FROM artifacts a
                JOIN jobs j ON j.id = a.job_id
                WHERE a.id=? AND a.status='APPROVED'
                """,
                (artifact_id,),
            ).fetchone()
            if row is None:
                return None
            return self._promotion_envelope_from_row(c, row)

    def ready_for_promotion(
        self,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Return immutable handoff envelopes; this method performs no import."""
        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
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
                  AND (
                      SELECT d.action
                      FROM artifact_decisions d
                      WHERE d.artifact_id=a.id
                      ORDER BY d.seq DESC
                      LIMIT 1
                  )='APPROVE'
                ORDER BY a.updated_at, a.id
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
            envelopes = [
                envelope
                for row in rows
                if (envelope := self._promotion_envelope_from_row(c, row))
                is not None
            ]
        return envelopes
