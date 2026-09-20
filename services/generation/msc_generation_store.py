"""MSC writing/video generation job registry.

This is orchestration and provenance, not a bundled model. Jobs may carry
approved Learning Fabric and Human Identity context snapshots. Medical context
is excluded by default. Adult-mode jobs require explicit adult/consent metadata
for every subject and reject minors or unknown-age subjects.
"""
from __future__ import annotations

import datetime
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any


GENERATOR_KINDS = {"writing", "video"}
JOB_STATUSES = {"draft", "queued", "running", "completed", "failed", "cancelled", "review_required"}
IDENTITY_TYPES = {"fictional", "synthetic", "consenting_adult_reference"}


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def validate_subjects(subjects: list[dict[str, Any]], adult_mode: bool) -> list[dict[str, Any]]:
    if adult_mode and not subjects:
        raise ValueError("adult_mode requires explicit subject metadata")
    clean = []
    for raw in subjects or []:
        if not isinstance(raw, dict):
            raise ValueError("subjects must be objects")
        name = str(raw.get("name") or "").strip()
        identity_type = str(raw.get("identity_type") or "fictional").strip().lower()
        age = raw.get("age")
        consent = bool(raw.get("consent_asserted", False))
        if not name:
            raise ValueError("each subject requires a name")
        if identity_type not in IDENTITY_TYPES:
            raise ValueError("unsupported subject identity_type")
        if identity_type == "consenting_adult_reference" and not consent:
            raise ValueError("consenting_adult_reference requires consent_asserted=true")
        if adult_mode and (not isinstance(age, (int, float)) or int(age) < 18):
            raise ValueError("adult_mode requires every subject to have a known age of at least 18")
        refs = raw.get("reference_artifact_ids") or []
        if isinstance(refs, str):
            refs = [x.strip() for x in refs.split(",") if x.strip()]
        if not isinstance(refs, list):
            raise ValueError("reference_artifact_ids must be a list or comma-separated string")
        clean.append({
            "name": name[:200],
            "identity_type": identity_type,
            "age": int(age) if isinstance(age, (int, float)) else None,
            "consent_asserted": consent,
            "species": str(raw.get("species") or "").strip()[:120] or None,
            "character_type": str(raw.get("character_type") or "").strip()[:120] or None,
            "reference_artifact_ids": [str(x).strip() for x in refs if str(x).strip()][:100],
        })
    return clean


class GenerationStore:
    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def connect(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.db_path)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        return c

    def _init(self) -> None:
        with self.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS generation_jobs (
                    job_id TEXT PRIMARY KEY,
                    generator_kind TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    adult_mode INTEGER NOT NULL,
                    subjects_json TEXT NOT NULL,
                    person_ids_json TEXT NOT NULL,
                    style_json TEXT NOT NULL,
                    context_json TEXT NOT NULL,
                    provider TEXT,
                    status TEXT NOT NULL,
                    output_refs_json TEXT NOT NULL,
                    error TEXT,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_generation_kind_status
                    ON generation_jobs(generator_kind,status,created_at DESC);
                CREATE TABLE IF NOT EXISTS generation_audit (
                    audit_id TEXT PRIMARY KEY,
                    job_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(job_id) REFERENCES generation_jobs(job_id)
                );
                """
            )

    @staticmethod
    def _decode(raw: str) -> Any:
        try:
            return json.loads(raw)
        except Exception:
            return raw

    def _row(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        item["adult_mode"] = bool(item["adult_mode"])
        for key in ("subjects_json", "person_ids_json", "style_json", "context_json", "output_refs_json"):
            item[key[:-5]] = self._decode(item.pop(key))
        return item

    def _audit(self, c: sqlite3.Connection, job_id: str, action: str, actor: str, payload: dict[str, Any]) -> None:
        c.execute(
            """
            INSERT INTO generation_audit(audit_id,job_id,action,actor,payload_json,created_at)
            VALUES(?,?,?,?,?,?)
            """,
            (f"gen-audit-{uuid.uuid4().hex}", job_id, action, actor[:200],
             json.dumps(payload, ensure_ascii=False, sort_keys=True), now()),
        )

    def create_job(
        self,
        *,
        generator_kind: str,
        prompt: str,
        adult_mode: bool,
        subjects: list[dict[str, Any]],
        person_ids: list[str] | None,
        style: dict[str, Any] | None,
        context: dict[str, Any] | None,
        created_by: str,
        provider: str | None = None,
    ) -> dict[str, Any]:
        generator_kind = str(generator_kind or "").strip().lower()
        prompt = str(prompt or "").strip()
        created_by = str(created_by or "").strip()
        if generator_kind not in GENERATOR_KINDS:
            raise ValueError("unsupported generator_kind")
        if not prompt:
            raise ValueError("prompt is required")
        if not created_by:
            raise ValueError("created_by is required")
        clean_subjects = validate_subjects(subjects or [], bool(adult_mode))
        clean_people = sorted(set(str(x).strip() for x in (person_ids or []) if str(x).strip()))
        style = style if isinstance(style, dict) else {}
        context = context if isinstance(context, dict) else {}
        if context.get("medical_included"):
            raise ValueError("Medical context cannot be embedded in generation jobs in this slice")
        job_id = f"gen-{uuid.uuid4().hex}"
        ts = now()
        status = "draft" if provider else "review_required"
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO generation_jobs(
                    job_id,generator_kind,prompt,adult_mode,subjects_json,person_ids_json,
                    style_json,context_json,provider,status,output_refs_json,error,
                    created_by,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    job_id, generator_kind, prompt, 1 if adult_mode else 0,
                    json.dumps(clean_subjects, ensure_ascii=False, sort_keys=True),
                    json.dumps(clean_people, ensure_ascii=False),
                    json.dumps(style, ensure_ascii=False, sort_keys=True),
                    json.dumps(context, ensure_ascii=False, sort_keys=True),
                    provider, status, "[]", None, created_by[:200], ts, ts,
                ),
            )
            self._audit(c, job_id, "generation.job.created", created_by, {
                "generator_kind": generator_kind,
                "adult_mode": bool(adult_mode),
                "provider_configured": bool(provider),
                "person_ids": clean_people,
            })
            row = c.execute("SELECT * FROM generation_jobs WHERE job_id=?", (job_id,)).fetchone()
            return self._row(row) or {}

    def set_status(self, job_id: str, status: str, actor: str,
                   output_refs: list[str] | None = None, error: str | None = None) -> dict[str, Any]:
        status = str(status or "").strip().lower()
        actor = str(actor or "").strip()
        if status not in JOB_STATUSES:
            raise ValueError("unsupported generation status")
        if not actor:
            raise ValueError("actor is required")
        with self.connect() as c:
            current = c.execute("SELECT * FROM generation_jobs WHERE job_id=?", (job_id,)).fetchone()
            if current is None:
                raise KeyError(job_id)
            if status in {"queued", "running"} and not current["provider"]:
                raise ValueError("generation provider is not configured")
            refs = output_refs if output_refs is not None else self._decode(current["output_refs_json"])
            if status == "completed" and not refs:
                raise ValueError("completed generation jobs require at least one output reference")
            ts = now()
            c.execute(
                "UPDATE generation_jobs SET status=?,output_refs_json=?,error=?,updated_at=? WHERE job_id=?",
                (status, json.dumps(refs or []), error, ts, job_id),
            )
            self._audit(c, job_id, "generation.job.status", actor, {
                "status": status, "output_refs": refs or [], "error": error,
            })
            row = c.execute("SELECT * FROM generation_jobs WHERE job_id=?", (job_id,)).fetchone()
            return self._row(row) or {}

    def get_job(self, job_id: str) -> dict[str, Any]:
        with self.connect() as c:
            row = c.execute("SELECT * FROM generation_jobs WHERE job_id=?", (job_id,)).fetchone()
            if row is None:
                raise KeyError(job_id)
            job = self._row(row) or {}
            audit = []
            for event in c.execute(
                "SELECT * FROM generation_audit WHERE job_id=? ORDER BY created_at DESC",
                (job_id,),
            ).fetchall():
                item = dict(event)
                item["payload"] = self._decode(item.pop("payload_json"))
                audit.append(item)
        job["audit"] = audit
        return job

    def state(self, limit: int = 100) -> dict[str, Any]:
        limit = max(1, min(int(limit), 500))
        with self.connect() as c:
            jobs = [self._row(r) for r in c.execute(
                "SELECT * FROM generation_jobs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()]
            summary = {
                "jobs": int(c.execute("SELECT COUNT(*) FROM generation_jobs").fetchone()[0]),
                "writing": int(c.execute("SELECT COUNT(*) FROM generation_jobs WHERE generator_kind='writing'").fetchone()[0]),
                "video": int(c.execute("SELECT COUNT(*) FROM generation_jobs WHERE generator_kind='video'").fetchone()[0]),
                "review_required": int(c.execute("SELECT COUNT(*) FROM generation_jobs WHERE status='review_required'").fetchone()[0]),
                "completed": int(c.execute("SELECT COUNT(*) FROM generation_jobs WHERE status='completed'").fetchone()[0]),
            }
        return {
            "ok": True,
            "schema": "MSC-GENERATION-JOBS-1.0",
            "summary": summary,
            "jobs": jobs,
            "policy": {
                "provider_bundled": False,
                "adult_mode_supported": True,
                "adult_subject_age_required": True,
                "consenting_adult_reference_requires_consent": True,
                "minor_adult_content_allowed": False,
                "medical_context_default": "excluded",
                "approved_learning_context_only": True,
            },
        }
