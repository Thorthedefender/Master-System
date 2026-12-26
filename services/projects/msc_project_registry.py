"""Master-owned first-class project registry for MSC.

Projects are durable coordination objects, not aliases for source strings.
They link migrations, canonical people, native component bindings, relations,
and runtime lineage without moving ownership of the underlying domain data.
"""
from __future__ import annotations

import datetime
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from services.storage.msc_sqlite import durable_connect
from services.projects.msc_project_namespace import install as install_namespace
from services.storage.msc_ingest_candidates import (
    ensure_ingest_candidate_schema,
    ingest_candidate_counts,
    list_ingest_candidates,
    list_ingest_candidates_for_job,
    register_ingest_candidate as register_native_ingest_candidate,
    review_ingest_candidate as review_native_ingest_candidate,
    retire_ingest_candidate as retire_native_ingest_candidate,
)


SCHEMA = "MSC-PROJECT-REGISTRY-1.0"


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def _decode(value: str | None, default: Any) -> Any:
    if value is None:
        return default
    try:
        return json.loads(value)
    except Exception:
        return default


def _stable_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(value or "").strip().lower()).strip("-")[:160]


class ProjectRegistry:
    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def connect(self) -> sqlite3.Connection:
        return durable_connect(self.db_path)

    def _init(self) -> None:
        with self.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    stable_key TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    project_kind TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_project_label TEXT,
                    source_migration_plan_id TEXT,
                    primary_relation_id TEXT,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_projects_status
                    ON projects(status,updated_at DESC);

                CREATE TABLE IF NOT EXISTS project_person_bindings (
                    project_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    person_id TEXT NOT NULL,
                    source_labels_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(project_id,role),
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                        ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_project_people_person
                    ON project_person_bindings(person_id,project_id);

                CREATE TABLE IF NOT EXISTS project_artifact_facets (
                    project_id TEXT NOT NULL,
                    artifact_id TEXT NOT NULL,
                    facet TEXT NOT NULL,
                    status TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(project_id,artifact_id,facet),
                    FOREIGN KEY(project_id,artifact_id)
                        REFERENCES project_artifact_links(project_id,artifact_id)
                        ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_project_artifact_facets
                    ON project_artifact_facets(project_id,facet,status);

                CREATE TABLE IF NOT EXISTS project_component_bindings (
                    project_id TEXT NOT NULL,
                    component_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    binding_kind TEXT NOT NULL,
                    implementation_json TEXT NOT NULL,
                    source_status TEXT NOT NULL,
                    owner_review_required INTEGER NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(project_id,component_id),
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS project_artifact_links (
                    project_id TEXT NOT NULL,
                    artifact_id TEXT NOT NULL,
                    job_id TEXT,
                    relative_path TEXT NOT NULL,
                    artifact_sha256 TEXT NOT NULL,
                    artifact_class TEXT,
                    era TEXT,
                    source_tier TEXT,
                    domain TEXT,
                    artifact_type TEXT,
                    proposed_route TEXT,
                    source_state TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(project_id,artifact_id),
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                        ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_project_artifacts_class
                    ON project_artifact_links(
                        project_id,artifact_class,era,updated_at DESC
                    );
                CREATE INDEX IF NOT EXISTS idx_project_artifacts_job
                    ON project_artifact_links(job_id,project_id);

                CREATE TABLE IF NOT EXISTS project_runtime_runs (
                    project_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    runtime_kind TEXT NOT NULL,
                    relation_id TEXT,
                    status TEXT,
                    local_date TEXT,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(project_id,run_id),
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS project_state_records (
                    state_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    state_kind TEXT NOT NULL,
                    source_artifact_id TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_schema TEXT NOT NULL,
                    effective_date TEXT,
                    status TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(project_id,state_kind,source_artifact_id,source_sha256),
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                        ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_project_state_project
                    ON project_state_records(project_id,state_kind,created_at DESC);

                CREATE TABLE IF NOT EXISTS project_boot_profiles (
                    profile_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    source_artifact_id TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    source_schema TEXT NOT NULL,
                    status TEXT NOT NULL,
                    runtime_inputs_json TEXT NOT NULL,
                    component_readiness_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(project_id,source_artifact_id,source_sha256),
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                        ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_project_boot_profiles
                    ON project_boot_profiles(project_id,status,updated_at DESC);

                CREATE TABLE IF NOT EXISTS project_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    detail_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                        ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_project_events_project
                    ON project_events(project_id,event_id DESC);
                """
            )
            install_namespace(c)
        ensure_ingest_candidate_schema(self.connect)

    def _event(
        self,
        c: sqlite3.Connection,
        project_id: str,
        event_type: str,
        actor: str,
        detail: dict[str, Any] | None = None,
    ) -> None:
        c.execute(
            """
            INSERT INTO project_events(
                project_id,event_type,actor,detail_json,created_at
            ) VALUES(?,?,?,?,?)
            """,
            (
                project_id,
                str(event_type or "")[:120],
                str(actor or "system")[:200],
                _json(detail or {}),
                now(),
            ),
        )

    @staticmethod
    def _project_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        return item

    def register_project(
        self,
        *,
        project_id: str,
        title: str,
        project_kind: str,
        source_project_label: str | None = None,
        source_migration_plan_id: str | None = None,
        primary_relation_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        project_id = str(project_id or "").strip()
        title = str(title or "").strip()
        kind = str(project_kind or "").strip().lower()
        if not project_id or not title or not kind:
            raise ValueError("project_id, title, and project_kind are required")
        key = _stable_key(project_id or title)
        if not key:
            raise ValueError("project stable key is empty")
        ts = now()
        with self.connect() as c:
            existing = c.execute(
                "SELECT * FROM projects WHERE project_id=?",
                (project_id,),
            ).fetchone()
            if existing is None:
                c.execute(
                    """
                    INSERT INTO projects(
                        project_id,stable_key,title,project_kind,status,
                        source_project_label,source_migration_plan_id,
                        primary_relation_id,metadata_json,created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        project_id,
                        key,
                        title[:300],
                        kind[:120],
                        "active",
                        str(source_project_label or "")[:300] or None,
                        str(source_migration_plan_id or "")[:300] or None,
                        str(primary_relation_id or "")[:300] or None,
                        _json(metadata or {}),
                        ts,
                        ts,
                    ),
                )
                self._event(
                    c,
                    project_id,
                    "PROJECT_REGISTERED",
                    actor,
                    {
                        "project_kind": kind,
                        "source_project_label": source_project_label,
                        "source_migration_plan_id": source_migration_plan_id,
                        "primary_relation_id": primary_relation_id,
                    },
                )
            else:
                c.execute(
                    """
                    UPDATE projects
                    SET title=?,project_kind=?,status='active',
                        source_project_label=?,
                        source_migration_plan_id=COALESCE(?,source_migration_plan_id),
                        primary_relation_id=COALESCE(?,primary_relation_id),
                        metadata_json=?,updated_at=?
                    WHERE project_id=?
                    """,
                    (
                        title[:300],
                        kind[:120],
                        str(source_project_label or "")[:300] or None,
                        str(source_migration_plan_id or "")[:300] or None,
                        str(primary_relation_id or "")[:300] or None,
                        _json(metadata or {}),
                        ts,
                        project_id,
                    ),
                )
                self._event(
                    c,
                    project_id,
                    "PROJECT_REFRESHED",
                    actor,
                    {
                        "source_migration_plan_id": source_migration_plan_id,
                        "primary_relation_id": primary_relation_id,
                    },
                )
        return self.get_project(project_id)

    def bind_person(
        self,
        project_id: str,
        *,
        role: str,
        person_id: str,
        source_labels: list[str] | tuple[str, ...] = (),
        metadata: dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        self.get_project(project_id)
        role = str(role or "").strip().lower()
        person_id = str(person_id or "").strip()
        if not role or not person_id:
            raise ValueError("role and person_id are required")
        labels = sorted({
            str(value or "").strip()
            for value in source_labels
            if str(value or "").strip()
        })
        ts = now()
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO project_person_bindings(
                    project_id,role,person_id,source_labels_json,metadata_json,
                    created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(project_id,role) DO UPDATE SET
                    person_id=excluded.person_id,
                    source_labels_json=excluded.source_labels_json,
                    metadata_json=excluded.metadata_json,
                    updated_at=excluded.updated_at
                """,
                (
                    project_id,
                    role[:120],
                    person_id[:300],
                    _json(labels),
                    _json(metadata or {}),
                    ts,
                    ts,
                ),
            )
            self._event(
                c,
                project_id,
                "PROJECT_PERSON_BOUND",
                actor,
                {
                    "role": role,
                    "person_id": person_id,
                    "source_labels": labels,
                    "global_identity_alias_created": False,
                },
            )
        return self.get_project(project_id)

    def set_artifact_facet(
        self,
        project_id: str,
        artifact_id: str,
        *,
        facet: str,
        status: str = "active",
        metadata: dict[str, Any] | None = None,
        actor: str = "ingest",
    ) -> dict[str, Any]:
        project_id = str(project_id or "").strip()
        artifact_id = str(artifact_id or "").strip()
        facet = str(facet or "").strip().lower()
        status = str(status or "active").strip().lower()
        if not project_id or not artifact_id or not facet:
            raise ValueError("project_id, artifact_id, and facet are required")
        ts = now()
        with self.connect() as c:
            if c.execute(
                """
                SELECT 1 FROM project_artifact_links
                WHERE project_id=? AND artifact_id=?
                """,
                (project_id, artifact_id),
            ).fetchone() is None:
                raise KeyError(artifact_id)
            existing = c.execute(
                """
                SELECT * FROM project_artifact_facets
                WHERE project_id=? AND artifact_id=? AND facet=?
                """,
                (project_id, artifact_id, facet),
            ).fetchone()
            c.execute(
                """
                INSERT INTO project_artifact_facets(
                    project_id,artifact_id,facet,status,metadata_json,
                    created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(project_id,artifact_id,facet) DO UPDATE SET
                    status=excluded.status,
                    metadata_json=excluded.metadata_json,
                    updated_at=excluded.updated_at
                """,
                (
                    project_id,
                    artifact_id,
                    facet[:160],
                    status[:80],
                    _json(metadata or {}),
                    ts if existing is None else str(existing["created_at"]),
                    ts,
                ),
            )
            if existing is None:
                self._event(
                    c,
                    project_id,
                    "PROJECT_ARTIFACT_FACET_ADDED",
                    actor,
                    {
                        "artifact_id": artifact_id,
                        "facet": facet,
                        "status": status,
                    },
                )
            row = c.execute(
                """
                SELECT * FROM project_artifact_facets
                WHERE project_id=? AND artifact_id=? AND facet=?
                """,
                (project_id, artifact_id, facet),
            ).fetchone()
        item = dict(row)
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["deduplicated"] = existing is not None
        return item

    def bind_component(
        self,
        project_id: str,
        *,
        component_id: str,
        title: str,
        binding_kind: str,
        implementation: list[str] | tuple[str, ...],
        source_status: str,
        owner_review_required: bool,
        metadata: dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        self.get_project(project_id)
        component_id = str(component_id or "").strip()
        if not component_id:
            raise ValueError("component_id is required")
        implementations = [
            str(value or "").strip()
            for value in implementation
            if str(value or "").strip()
        ]
        ts = now()
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO project_component_bindings(
                    project_id,component_id,title,binding_kind,
                    implementation_json,source_status,owner_review_required,
                    metadata_json,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(project_id,component_id) DO UPDATE SET
                    title=excluded.title,
                    binding_kind=excluded.binding_kind,
                    implementation_json=excluded.implementation_json,
                    source_status=excluded.source_status,
                    owner_review_required=excluded.owner_review_required,
                    metadata_json=excluded.metadata_json,
                    updated_at=excluded.updated_at
                """,
                (
                    project_id,
                    component_id[:180],
                    str(title or component_id)[:300],
                    str(binding_kind or "native")[:120],
                    _json(implementations),
                    str(source_status or "unknown")[:80],
                    1 if owner_review_required else 0,
                    _json(metadata or {}),
                    ts,
                    ts,
                ),
            )
            self._event(
                c,
                project_id,
                "PROJECT_COMPONENT_BOUND",
                actor,
                {
                    "component_id": component_id,
                    "binding_kind": binding_kind,
                    "source_status": source_status,
                    "owner_review_required": bool(owner_review_required),
                },
            )
        return self.get_project(project_id)

    def link_artifact(
        self,
        project_id: str,
        *,
        artifact_id: str,
        job_id: str | None,
        relative_path: str,
        artifact_sha256: str,
        artifact_class: str | None = None,
        era: str | None = None,
        source_tier: str | None = None,
        domain: str | None = None,
        artifact_type: str | None = None,
        proposed_route: str | None = None,
        source_state: str = "active",
        metadata: dict[str, Any] | None = None,
        actor: str = "ingest",
    ) -> dict[str, Any]:
        self.get_project(project_id)
        artifact_id = str(artifact_id or "").strip()
        relative_path = str(relative_path or "").strip()
        sha256 = str(artifact_sha256 or "").strip().lower()
        state = str(source_state or "active").strip().lower()
        if not artifact_id or not relative_path or len(sha256) != 64:
            raise ValueError(
                "project artifact requires artifact_id, relative_path, and SHA-256"
            )
        if state not in {"active", "rejected", "superseded", "archived"}:
            raise ValueError("unsupported project artifact source_state")
        ts = now()
        with self.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM project_artifact_links
                WHERE project_id=? AND artifact_id=?
                """,
                (project_id, artifact_id),
            ).fetchone()
            c.execute(
                """
                INSERT INTO project_artifact_links(
                    project_id,artifact_id,job_id,relative_path,artifact_sha256,
                    artifact_class,era,source_tier,domain,artifact_type,
                    proposed_route,source_state,metadata_json,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(project_id,artifact_id) DO UPDATE SET
                    job_id=excluded.job_id,
                    relative_path=excluded.relative_path,
                    artifact_sha256=excluded.artifact_sha256,
                    artifact_class=excluded.artifact_class,
                    era=excluded.era,
                    source_tier=excluded.source_tier,
                    domain=excluded.domain,
                    artifact_type=excluded.artifact_type,
                    proposed_route=excluded.proposed_route,
                    source_state=excluded.source_state,
                    metadata_json=excluded.metadata_json,
                    updated_at=excluded.updated_at
                """,
                (
                    project_id,
                    artifact_id[:300],
                    str(job_id or "")[:300] or None,
                    relative_path[:1600],
                    sha256[:64],
                    str(artifact_class or "")[:180] or None,
                    str(era or "")[:180] or None,
                    str(source_tier or "")[:180] or None,
                    str(domain or "")[:120] or None,
                    str(artifact_type or "")[:180] or None,
                    str(proposed_route or "")[:1600] or None,
                    state,
                    _json(metadata or {}),
                    ts if existing is None else str(existing["created_at"]),
                    ts,
                ),
            )
            if existing is None:
                self._event(
                    c,
                    project_id,
                    "PROJECT_ARTIFACT_LINKED",
                    actor,
                    {
                        "artifact_id": artifact_id,
                        "job_id": job_id,
                        "relative_path": relative_path,
                        "artifact_class": artifact_class,
                        "era": era,
                        "source_state": state,
                        "raw_bytes_copied": False,
                    },
                )
            row = c.execute(
                """
                SELECT * FROM project_artifact_links
                WHERE project_id=? AND artifact_id=?
                """,
                (project_id, artifact_id),
            ).fetchone()
        item = dict(row)
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["deduplicated"] = existing is not None
        return item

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
            prefix="project",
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

    def list_ingest_candidates(
        self,
        *,
        status: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        return list_ingest_candidates(
            self.connect,
            status=status,
            limit=limit,
        )

    def list_ingest_candidates_for_job(
        self,
        job_id: str,
        *,
        status: str | None = None,
        limit: int = 5000,
    ) -> list[dict[str, Any]]:
        return list_ingest_candidates_for_job(
            self.connect,
            job_id,
            status=status,
            limit=limit,
        )

    def materialize_historical_state(
        self,
        project_id: str,
        *,
        state_kind: str,
        source_artifact_id: str,
        source_sha256: str,
        source_schema: str,
        effective_date: str | None,
        payload: dict[str, Any],
        metadata: dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        self.get_project(project_id)
        state_kind = str(state_kind or "").strip().lower()
        artifact_id = str(source_artifact_id or "").strip()
        source_sha256 = str(source_sha256 or "").strip().lower()
        source_schema = str(source_schema or "").strip()
        if not state_kind or not artifact_id or len(source_sha256) != 64 or not source_schema:
            raise ValueError(
                "state_kind, source artifact identity, SHA-256, and schema are required"
            )
        if not isinstance(payload, dict):
            raise ValueError("historical project state payload must be an object")
        ts = now()
        with self.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM project_state_records
                WHERE project_id=? AND state_kind=?
                  AND source_artifact_id=? AND source_sha256=?
                """,
                (project_id, state_kind, artifact_id, source_sha256),
            ).fetchone()
            if existing is None:
                state_id = "project-state-" + __import__("uuid").uuid4().hex
                c.execute(
                    """
                    INSERT INTO project_state_records(
                        state_id,project_id,state_kind,source_artifact_id,
                        source_sha256,source_schema,effective_date,status,
                        payload_json,metadata_json,created_at
                    ) VALUES(?,?,?,?,?,?,?,'frozen_historical_reference',?,?,?)
                    """,
                    (
                        state_id,
                        project_id,
                        state_kind[:180],
                        artifact_id[:300],
                        source_sha256[:64],
                        source_schema[:180],
                        str(effective_date or "")[:120] or None,
                        _json(payload),
                        _json(metadata or {}),
                        ts,
                    ),
                )
                self._event(
                    c,
                    project_id,
                    "PROJECT_HISTORICAL_STATE_MATERIALIZED",
                    actor,
                    {
                        "state_id": state_id,
                        "state_kind": state_kind,
                        "source_artifact_id": artifact_id,
                        "source_schema": source_schema,
                        "effective_date": effective_date,
                        "status": "frozen_historical_reference",
                        "promoted_to_live_runtime": False,
                    },
                )
                row = c.execute(
                    "SELECT * FROM project_state_records WHERE state_id=?",
                    (state_id,),
                ).fetchone()
                deduplicated = False
            else:
                row = existing
                deduplicated = True
        item = dict(row)
        item["payload"] = _decode(item.pop("payload_json"), {})
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["deduplicated"] = deduplicated
        return item

    def record_boot_profile(
        self,
        project_id: str,
        *,
        source_artifact_id: str,
        source_sha256: str,
        source_schema: str,
        status: str,
        runtime_inputs: dict[str, Any],
        component_readiness: list[dict[str, Any]],
        metadata: dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        self.get_project(project_id)
        artifact_id = str(source_artifact_id or "").strip()
        source_sha256 = str(source_sha256 or "").strip().lower()
        source_schema = str(source_schema or "").strip()
        status = str(status or "").strip().lower()
        if (
            not artifact_id
            or len(source_sha256) != 64
            or not source_schema
            or status not in {"ready", "incomplete", "blocked"}
        ):
            raise ValueError(
                "boot profile requires source identity, schema, and valid status"
            )
        if not isinstance(runtime_inputs, dict):
            raise ValueError("runtime_inputs must be an object")
        if not isinstance(component_readiness, list):
            raise ValueError("component_readiness must be a list")

        ts = now()
        with self.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM project_boot_profiles
                WHERE project_id=? AND source_artifact_id=? AND source_sha256=?
                """,
                (project_id, artifact_id, source_sha256),
            ).fetchone()
            if existing is None:
                profile_id = "project-boot-" + __import__("uuid").uuid4().hex
                created_at = ts
            else:
                profile_id = str(existing["profile_id"])
                created_at = str(existing["created_at"])
            c.execute(
                """
                INSERT INTO project_boot_profiles(
                    profile_id,project_id,source_artifact_id,source_sha256,
                    source_schema,status,runtime_inputs_json,
                    component_readiness_json,metadata_json,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(project_id,source_artifact_id,source_sha256)
                DO UPDATE SET
                    source_schema=excluded.source_schema,
                    status=excluded.status,
                    runtime_inputs_json=excluded.runtime_inputs_json,
                    component_readiness_json=excluded.component_readiness_json,
                    metadata_json=excluded.metadata_json,
                    updated_at=excluded.updated_at
                """,
                (
                    profile_id,
                    project_id,
                    artifact_id[:300],
                    source_sha256[:64],
                    source_schema[:180],
                    status,
                    _json(runtime_inputs),
                    _json(component_readiness),
                    _json(metadata or {}),
                    created_at,
                    ts,
                ),
            )
            self._event(
                c,
                project_id,
                "PROJECT_BOOT_PROFILE_RECORDED",
                actor,
                {
                    "profile_id": profile_id,
                    "source_artifact_id": artifact_id,
                    "source_schema": source_schema,
                    "status": status,
                    "ready_components": sum(
                        1
                        for item in component_readiness
                        if isinstance(item, dict) and bool(item.get("ready"))
                    ),
                    "components": len(component_readiness),
                },
            )
            row = c.execute(
                "SELECT * FROM project_boot_profiles WHERE profile_id=?",
                (profile_id,),
            ).fetchone()
        item = dict(row)
        item["runtime_inputs"] = _decode(
            item.pop("runtime_inputs_json"),
            {},
        )
        item["component_readiness"] = _decode(
            item.pop("component_readiness_json"),
            [],
        )
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["deduplicated"] = existing is not None
        return item

    def record_runtime_run(
        self,
        project_id: str,
        *,
        run_id: str,
        runtime_kind: str,
        relation_id: str | None = None,
        status: str | None = None,
        local_date: str | None = None,
        metadata: dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        self.get_project(project_id)
        run_id = str(run_id or "").strip()
        if not run_id:
            raise ValueError("run_id is required")
        ts = now()
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO project_runtime_runs(
                    project_id,run_id,runtime_kind,relation_id,status,
                    local_date,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(project_id,run_id) DO UPDATE SET
                    status=excluded.status,
                    local_date=excluded.local_date,
                    metadata_json=excluded.metadata_json
                """,
                (
                    project_id,
                    run_id[:300],
                    str(runtime_kind or "runtime")[:120],
                    str(relation_id or "")[:300] or None,
                    str(status or "")[:80] or None,
                    str(local_date or "")[:80] or None,
                    _json(metadata or {}),
                    ts,
                ),
            )
            self._event(
                c,
                project_id,
                "PROJECT_RUNTIME_RUN_RECORDED",
                actor,
                {
                    "run_id": run_id,
                    "runtime_kind": runtime_kind,
                    "relation_id": relation_id,
                    "status": status,
                    "local_date": local_date,
                },
            )
        return self.get_project(project_id)

    def get_project(self, project_id: str) -> dict[str, Any]:
        project_id = str(project_id or "").strip()
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM projects WHERE project_id=?",
                (project_id,),
            ).fetchone()
            if row is None:
                raise KeyError(project_id)
            people = c.execute(
                """
                SELECT * FROM project_person_bindings
                WHERE project_id=? ORDER BY role
                """,
                (project_id,),
            ).fetchall()
            artifacts = c.execute(
                """
                SELECT * FROM project_artifact_links
                WHERE project_id=?
                ORDER BY relative_path,artifact_id
                LIMIT 10000
                """,
                (project_id,),
            ).fetchall()
            facets = c.execute(
                """
                SELECT * FROM project_artifact_facets
                WHERE project_id=?
                ORDER BY facet,artifact_id
                LIMIT 20000
                """,
                (project_id,),
            ).fetchall()
            components = c.execute(
                """
                SELECT * FROM project_component_bindings
                WHERE project_id=? ORDER BY component_id
                """,
                (project_id,),
            ).fetchall()
            states = c.execute(
                """
                SELECT * FROM project_state_records
                WHERE project_id=?
                ORDER BY COALESCE(effective_date,'' ) DESC,created_at DESC
                LIMIT 500
                """,
                (project_id,),
            ).fetchall()
            boot_profiles = c.execute(
                """
                SELECT * FROM project_boot_profiles
                WHERE project_id=?
                ORDER BY updated_at DESC,created_at DESC
                LIMIT 100
                """,
                (project_id,),
            ).fetchall()
            runs = c.execute(
                """
                SELECT * FROM project_runtime_runs
                WHERE project_id=? ORDER BY created_at DESC
                LIMIT 200
                """,
                (project_id,),
            ).fetchall()
            events = c.execute(
                """
                SELECT * FROM project_events
                WHERE project_id=? ORDER BY event_id DESC
                LIMIT 200
                """,
                (project_id,),
            ).fetchall()
        project = self._project_row(row) or {}
        project["people"] = [
            {
                **dict(item),
                "source_labels": _decode(item["source_labels_json"], []),
                "metadata": _decode(item["metadata_json"], {}),
            }
            for item in people
        ]
        for item in project["people"]:
            item.pop("source_labels_json", None)
            item.pop("metadata_json", None)
        project["artifacts"] = [
            {
                **dict(item),
                "metadata": _decode(item["metadata_json"], {}),
            }
            for item in artifacts
        ]
        for item in project["artifacts"]:
            item.pop("metadata_json", None)
        project["artifact_facets"] = [
            {
                **dict(item),
                "metadata": _decode(item["metadata_json"], {}),
            }
            for item in facets
        ]
        for item in project["artifact_facets"]:
            item.pop("metadata_json", None)
        project["components"] = [
            {
                **dict(item),
                "implementation": _decode(item["implementation_json"], []),
                "metadata": _decode(item["metadata_json"], {}),
                "owner_review_required": bool(item["owner_review_required"]),
            }
            for item in components
        ]
        for item in project["components"]:
            item.pop("implementation_json", None)
            item.pop("metadata_json", None)
        project["historical_states"] = [
            {
                **dict(item),
                "payload": _decode(item["payload_json"], {}),
                "metadata": _decode(item["metadata_json"], {}),
            }
            for item in states
        ]
        for item in project["historical_states"]:
            item.pop("payload_json", None)
            item.pop("metadata_json", None)
        project["boot_profiles"] = [
            {
                **dict(item),
                "runtime_inputs": _decode(item["runtime_inputs_json"], {}),
                "component_readiness": _decode(
                    item["component_readiness_json"],
                    [],
                ),
                "metadata": _decode(item["metadata_json"], {}),
            }
            for item in boot_profiles
        ]
        for item in project["boot_profiles"]:
            item.pop("runtime_inputs_json", None)
            item.pop("component_readiness_json", None)
            item.pop("metadata_json", None)
        project["runtime_runs"] = [
            {
                **dict(item),
                "metadata": _decode(item["metadata_json"], {}),
            }
            for item in runs
        ]
        for item in project["runtime_runs"]:
            item.pop("metadata_json", None)
        project["events"] = [
            {
                **dict(item),
                "detail": _decode(item["detail_json"], {}),
            }
            for item in events
        ]
        for item in project["events"]:
            item.pop("detail_json", None)
        project["summary"] = {
            "people": len(project["people"]),
            "artifacts": len(project["artifacts"]),
            "active_artifacts": sum(
                1
                for item in project["artifacts"]
                if item.get("source_state") == "active"
            ),
            "artifact_facets": len(project["artifact_facets"]),
            "artifacts_by_facet": {
                facet: sum(
                    1
                    for item in project["artifact_facets"]
                    if item.get("facet") == facet
                )
                for facet in sorted({
                    str(item.get("facet") or "")
                    for item in project["artifact_facets"]
                    if str(item.get("facet") or "")
                })
            },
            "components": len(project["components"]),
            "historical_states": len(project["historical_states"]),
            "boot_profiles": len(project["boot_profiles"]),
            "ready_boot_profiles": sum(
                1
                for item in project["boot_profiles"]
                if item.get("status") == "ready"
            ),
            "runtime_runs": len(project["runtime_runs"]),
            "events": len(project["events"]),
        }
        return project

    def state(self, *, limit: int = 200) -> dict[str, Any]:
        limit = max(1, min(int(limit), 1000))
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM projects
                ORDER BY updated_at DESC,project_id
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            counts = {
                str(row["status"]): int(row["n"])
                for row in c.execute(
                    """
                    SELECT status,COUNT(*) AS n
                    FROM projects GROUP BY status
                    """
                ).fetchall()
            }
        projects = [self._project_row(row) or {} for row in rows]
        with self.connect() as c:
            artifact_count = int(
                c.execute(
                    "SELECT COUNT(*) FROM project_artifact_links"
                ).fetchone()[0]
            )
        candidate_counts = ingest_candidate_counts(self.connect)
        return {
            "ok": True,
            "schema": SCHEMA,
            "summary": {
                "projects": sum(counts.values()),
                "active": counts.get("active", 0),
                "archived": counts.get("archived", 0),
                "artifact_links": artifact_count,
                "pending_ingest_candidates": candidate_counts.get("pending", 0),
            },
            "projects": projects,
            "ingest_candidates": self.list_ingest_candidates(
                status="pending",
                limit=200,
            ),
        }
