"""Privacy-first longitudinal Medical Node store for MSC.

This module stores sourced health records and timeline events. It does not make
diagnoses or silently convert inference into medical fact. Corrections append a
new event and preserve the original record, source and audit history.
"""
from __future__ import annotations

import datetime
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from services.storage.msc_sqlite import durable_connect
from services.storage.msc_ingest_candidates import (
    ensure_ingest_candidate_schema,
    ingest_candidate_counts,
    list_ingest_candidates,
    register_ingest_candidate as register_native_ingest_candidate,
    retire_ingest_candidate as retire_native_ingest_candidate,
    review_ingest_candidate as review_native_ingest_candidate,
    set_ingest_candidate_status as set_native_ingest_candidate_status,
)


EVENT_TYPES = {
    "visit", "diagnosis", "procedure", "medication", "allergy", "lab",
    "imaging_report", "appointment", "symptom", "wellness", "sleep",
    "activity", "nutrition", "note",
}
EVENT_STATUSES = {"active", "historical", "corrected", "disputed", "cancelled"}
SOURCE_KINDS = {"self_report", "provider_record", "lab_report", "imaging_report", "device", "document", "caregiver_report", "manual"}
MEDICAL_PERMISSIONS = {"view", "add", "comment", "validate", "correct", "schedule", "upload", "share", "administer"}


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class MedicalStore:
    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()
        ensure_ingest_candidate_schema(self.connect)

    def connect(self) -> sqlite3.Connection:
        return durable_connect(self.db_path)

    def _init(self) -> None:
        with self.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS medical_events (
                    event_id TEXT PRIMARY KEY,
                    person_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    data_json TEXT NOT NULL,
                    event_at TEXT,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT,
                    provider TEXT,
                    confidence REAL NOT NULL,
                    status TEXT NOT NULL,
                    supersedes_id TEXT,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(supersedes_id) REFERENCES medical_events(event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_medical_person_time
                    ON medical_events(person_id, event_at DESC, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_medical_type
                    ON medical_events(person_id, event_type, created_at DESC);

                CREATE TABLE IF NOT EXISTS medical_attachments (
                    attachment_id TEXT PRIMARY KEY,
                    event_id TEXT NOT NULL,
                    artifact_ref TEXT NOT NULL,
                    media_type TEXT,
                    content_sha256 TEXT,
                    source_ref TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(event_id) REFERENCES medical_events(event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_medical_attachment_event
                    ON medical_attachments(event_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS medical_access_grants (
                    grant_id TEXT PRIMARY KEY,
                    subject_person_id TEXT NOT NULL,
                    grantee_person_id TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    permissions_json TEXT NOT NULL,
                    provenance TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_medical_grant_subject
                    ON medical_access_grants(subject_person_id, grantee_person_id);

                CREATE TABLE IF NOT EXISTS medical_audit (
                    audit_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    person_id TEXT,
                    entity_ref TEXT,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_medical_audit_person
                    ON medical_audit(person_id, created_at DESC);
                """
            )

    @staticmethod
    def _decode(raw: str) -> Any:
        try:
            return json.loads(raw)
        except Exception:
            return raw

    def _audit(self, c: sqlite3.Connection, event_type: str, actor: str,
               person_id: str | None, entity_ref: str | None, payload: dict[str, Any]) -> None:
        c.execute(
            """
            INSERT INTO medical_audit(audit_id,event_type,actor,person_id,entity_ref,payload_json,created_at)
            VALUES(?,?,?,?,?,?,?)
            """,
            (
                f"med-audit-{uuid.uuid4().hex}", event_type, actor[:200], person_id,
                entity_ref, json.dumps(payload, ensure_ascii=False, sort_keys=True), now(),
            ),
        )

    def _event_row(self, c: sqlite3.Connection, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        item["data"] = self._decode(item.pop("data_json"))
        attachments = [dict(x) for x in c.execute(
            "SELECT * FROM medical_attachments WHERE event_id=? ORDER BY created_at DESC",
            (item["event_id"],),
        ).fetchall()]
        item["attachments"] = attachments
        return item

    def add_event(
        self,
        *,
        person_id: str,
        event_type: str,
        title: str,
        data: dict[str, Any] | None,
        source_kind: str,
        created_by: str,
        event_at: str | None = None,
        source_ref: str | None = None,
        provider: str | None = None,
        confidence: float = 1.0,
        status: str = "active",
        supersedes_id: str | None = None,
    ) -> dict[str, Any]:
        person_id = str(person_id or "").strip()
        event_type = str(event_type or "").strip().lower()
        title = str(title or "").strip()
        source_kind = str(source_kind or "").strip().lower()
        created_by = str(created_by or "").strip()
        status = str(status or "").strip().lower()
        confidence = float(confidence)
        if not person_id or not title or not created_by:
            raise ValueError("person_id, title, and created_by are required")
        if event_type not in EVENT_TYPES:
            raise ValueError("unsupported medical event_type")
        if source_kind not in SOURCE_KINDS:
            raise ValueError("unsupported source_kind")
        if status not in EVENT_STATUSES:
            raise ValueError("unsupported medical event status")
        if confidence < 0 or confidence > 1:
            raise ValueError("confidence must be between 0 and 1")
        payload = data if isinstance(data, dict) else {}
        ts = now()
        with self.connect() as c:
            if supersedes_id and c.execute(
                "SELECT 1 FROM medical_events WHERE event_id=? AND person_id=?",
                (supersedes_id, person_id),
            ).fetchone() is None:
                raise ValueError("supersedes_id must reference an event for the same person")
            event_id = f"med-event-{uuid.uuid4().hex}"
            c.execute(
                """
                INSERT INTO medical_events(
                    event_id,person_id,event_type,title,data_json,event_at,source_kind,
                    source_ref,provider,confidence,status,supersedes_id,created_by,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    event_id, person_id, event_type, title[:300],
                    json.dumps(payload, ensure_ascii=False, sort_keys=True),
                    event_at, source_kind, source_ref, provider, confidence,
                    status, supersedes_id, created_by[:200], ts, ts,
                ),
            )
            self._audit(c, "medical.event.created", created_by, person_id, event_id, {
                "event_type": event_type, "source_kind": source_kind,
                "source_ref": source_ref, "supersedes_id": supersedes_id,
            })
            row = c.execute("SELECT * FROM medical_events WHERE event_id=?", (event_id,)).fetchone()
            return self._event_row(c, row) or {}

    def correct_event(self, event_id: str, *, corrected_title: str, corrected_data: dict[str, Any] | None,
                      actor: str, note: str = "") -> dict[str, Any]:
        actor = str(actor or "").strip()
        if not actor:
            raise ValueError("actor is required")
        with self.connect() as c:
            row = c.execute("SELECT * FROM medical_events WHERE event_id=?", (event_id,)).fetchone()
            if row is None:
                raise KeyError(event_id)
            original = dict(row)
            if original["status"] in {"corrected", "cancelled"}:
                raise ValueError("medical event is already terminal")
            ts = now()
            c.execute(
                "UPDATE medical_events SET status='corrected',updated_at=? WHERE event_id=?",
                (ts, event_id),
            )
            self._audit(c, "medical.event.corrected", actor, original["person_id"], event_id, {"note": str(note or "")[:4000]})

        correction = self.add_event(
            person_id=original["person_id"],
            event_type=original["event_type"],
            title=corrected_title or original["title"],
            data=corrected_data if isinstance(corrected_data, dict) else self._decode(original["data_json"]),
            event_at=original["event_at"],
            source_kind=original["source_kind"],
            source_ref=original["source_ref"],
            provider=original["provider"],
            confidence=original["confidence"],
            status="active",
            supersedes_id=event_id,
            created_by=actor,
        )
        return {"original": self.get_event(event_id), "correction": correction}

    def add_attachment(self, event_id: str, *, artifact_ref: str, media_type: str | None,
                       content_sha256: str | None, source_ref: str | None,
                       actor: str) -> dict[str, Any]:
        artifact_ref = str(artifact_ref or "").strip()
        actor = str(actor or "").strip()
        if not artifact_ref or not actor:
            raise ValueError("artifact_ref and actor are required")
        with self.connect() as c:
            event = c.execute("SELECT * FROM medical_events WHERE event_id=?", (event_id,)).fetchone()
            if event is None:
                raise KeyError(event_id)
            attachment_id = f"med-att-{uuid.uuid4().hex}"
            ts = now()
            c.execute(
                """
                INSERT INTO medical_attachments(
                    attachment_id,event_id,artifact_ref,media_type,content_sha256,source_ref,created_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (attachment_id, event_id, artifact_ref, media_type, content_sha256, source_ref, ts),
            )
            self._audit(c, "medical.attachment.linked", actor, event["person_id"], attachment_id, {
                "event_id": event_id, "artifact_ref": artifact_ref,
            })
            return dict(c.execute(
                "SELECT * FROM medical_attachments WHERE attachment_id=?", (attachment_id,)
            ).fetchone())

    def grant_access(self, *, subject_person_id: str, grantee_person_id: str, scope: str,
                     permissions: list[str], provenance: str, actor: str) -> dict[str, Any]:
        subject_person_id = str(subject_person_id or "").strip()
        grantee_person_id = str(grantee_person_id or "").strip()
        scope = str(scope or "medical").strip().lower()
        provenance = str(provenance or "").strip()
        actor = str(actor or "").strip()
        rights = sorted(set(str(x).strip().lower() for x in permissions if str(x).strip()))
        unknown = [x for x in rights if x not in MEDICAL_PERMISSIONS]
        if not subject_person_id or not grantee_person_id or not provenance or not actor:
            raise ValueError("subject, grantee, provenance, and actor are required")
        if not rights:
            raise ValueError("at least one permission is required")
        if unknown:
            raise ValueError("unsupported medical permission: " + ", ".join(unknown))
        ts = now()
        with self.connect() as c:
            grant_id = f"med-grant-{uuid.uuid4().hex}"
            c.execute(
                """
                INSERT INTO medical_access_grants(
                    grant_id,subject_person_id,grantee_person_id,scope,permissions_json,
                    provenance,status,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?)
                """,
                (
                    grant_id, subject_person_id, grantee_person_id, scope,
                    json.dumps(rights), provenance[:400], "active", ts, ts,
                ),
            )
            self._audit(c, "medical.access.granted", actor, subject_person_id, grant_id, {
                "grantee_person_id": grantee_person_id, "scope": scope, "permissions": rights,
            })
            row = dict(c.execute("SELECT * FROM medical_access_grants WHERE grant_id=?", (grant_id,)).fetchone())
        row["permissions"] = json.loads(row.pop("permissions_json"))
        return row

    def get_event(self, event_id: str) -> dict[str, Any]:
        with self.connect() as c:
            row = c.execute("SELECT * FROM medical_events WHERE event_id=?", (event_id,)).fetchone()
            if row is None:
                raise KeyError(event_id)
            return self._event_row(c, row) or {}

    def timeline(self, person_id: str, limit: int = 200) -> dict[str, Any]:
        limit = max(1, min(int(limit), 1000))
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM medical_events
                WHERE person_id=?
                ORDER BY COALESCE(event_at,created_at) DESC, created_at DESC
                LIMIT ?
                """,
                (person_id, limit),
            ).fetchall()
            events = [self._event_row(c, row) for row in rows]
            grants = []
            for row in c.execute(
                """
                SELECT * FROM medical_access_grants
                WHERE subject_person_id=? AND status='active'
                ORDER BY created_at DESC
                """,
                (person_id,),
            ).fetchall():
                item = dict(row)
                item["permissions"] = json.loads(item.pop("permissions_json"))
                grants.append(item)
            audit = []
            for row in c.execute(
                "SELECT * FROM medical_audit WHERE person_id=? ORDER BY created_at DESC LIMIT 100",
                (person_id,),
            ).fetchall():
                item = dict(row)
                item["payload"] = self._decode(item.pop("payload_json"))
                audit.append(item)
        return {
            "ok": True,
            "schema": "MSC-MEDICAL-TIMELINE-1.0",
            "person_id": person_id,
            "events": events,
            "access_grants": grants,
            "audit": audit,
            "count": len(events),
        }

    def register_ingest_candidate(
        self,
        *,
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
        return register_native_ingest_candidate(
            self.connect,
            prefix="med-ingest",
            artifact_id=artifact_id,
            job_id=job_id,
            source_name=source_name,
            source_project=source_project,
            relative_path=relative_path,
            artifact_sha256=artifact_sha256,
            person_id=person_id,
            confidence=confidence,
            payload=payload,
        )

    def review_ingest_candidate(
        self,
        candidate_id: str,
        action: str,
        *,
        reviewer: str,
        note: str = "",
    ) -> dict[str, Any]:
        return review_native_ingest_candidate(
            self.connect,
            candidate_id,
            action,
            reviewer=reviewer,
            note=note,
        )

    def retire_ingest_candidate(
        self,
        artifact_id: str,
        source_state: str,
        *,
        reviewer: str = "ingest",
        note: str = "",
    ) -> dict[str, Any] | None:
        return retire_native_ingest_candidate(
            self.connect,
            artifact_id,
            source_state,
            reviewer=reviewer,
            note=note,
        )

    def set_ingest_candidate_status(
        self,
        artifact_id: str,
        status: str,
        *,
        reviewer: str = "ingest",
        note: str = "",
    ) -> dict[str, Any] | None:
        return set_native_ingest_candidate_status(
            self.connect,
            artifact_id,
            status,
            reviewer=reviewer,
            note=note,
        )

    def state(self) -> dict[str, Any]:
        with self.connect() as c:
            summary = {
                "events": int(c.execute("SELECT COUNT(*) FROM medical_events").fetchone()[0]),
                "active_events": int(c.execute("SELECT COUNT(*) FROM medical_events WHERE status='active'").fetchone()[0]),
                "people": int(c.execute("SELECT COUNT(DISTINCT person_id) FROM medical_events").fetchone()[0]),
                "attachments": int(c.execute("SELECT COUNT(*) FROM medical_attachments").fetchone()[0]),
                "access_grants": int(c.execute("SELECT COUNT(*) FROM medical_access_grants WHERE status='active'").fetchone()[0]),
                "audit_events": int(c.execute("SELECT COUNT(*) FROM medical_audit").fetchone()[0]),
                "pending_ingest_candidates": ingest_candidate_counts(
                    self.connect
                )["pending"],
            }
            by_type = {row["event_type"]: int(row["n"]) for row in c.execute(
                "SELECT event_type,COUNT(*) n FROM medical_events GROUP BY event_type ORDER BY event_type"
            ).fetchall()}
        return {
            "ok": True,
            "schema": "MSC-MEDICAL-NODE-1.0",
            "summary": summary,
            "by_type": by_type,
            "ingest_candidates": list_ingest_candidates(
                self.connect,
                status="pending",
                limit=100,
            ),
            "event_types": sorted(EVENT_TYPES),
            "source_kinds": sorted(SOURCE_KINDS),
            "permissions": sorted(MEDICAL_PERMISSIONS),
            "policy": {
                "diagnostic_engine": False,
                "source_provenance_required": True,
                "corrections_append_new_event": True,
                "original_record_preserved": True,
                "attachments_are_references": True,
                "audit_log_enabled": True,
                "cross_person_access_explicit": True,
                "ingest_candidates_owner_review_required": True,
                "ingest_candidate_approval_creates_medical_event": False,
            },
        }
