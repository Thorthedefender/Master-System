"""Owner-gated, reversible migration planning for MSC.

The first supported executable migration type is a normalized Human Identity
seed bundle. Plans are hash-locked before approval. Apply is explicit; rollback
uses compensating status changes so imported provenance is never silently
deleted.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from services.storage.msc_sqlite import durable_connect
from services.migrations.msc_learning_thor_project import build_learning_thor_project


SCHEMA = "MSC-MIGRATION-PLANNER-1.0"
IDENTITY_BUNDLE_SCHEMA = "MSC-IDENTITY-SEED-1.0"
LEARNING_THOR_BUNDLE_SCHEMA = "MSC-LEARNING-THOR-MIGRATION-1.0"
LT_PACKAGE_PREFIX = "MSC-LT-INGEST-"
PLAN_STATES = {"draft", "approved", "running", "applied", "rolled_back", "cancelled", "failed"}
EVIDENCE_CLASSES = {
    "observed", "inferred", "self_confirmed", "self_corrected",
    "first_person_self_attested", "third_party_reported", "documented_sourced",
    "historical", "conflicting_unresolved",
}
RELATIONSHIP_ROLES = {
    "self", "parent", "guardian", "caregiver", "household_member",
    "medical_contributor", "viewer",
}


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def bundle_sha256(bundle: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(bundle).encode("utf-8")).hexdigest()


def validate_identity_bundle(bundle: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(bundle, dict):
        raise ValueError("bundle must be a JSON object")
    if bundle.get("schema") != IDENTITY_BUNDLE_SCHEMA:
        raise ValueError(f"bundle schema must be {IDENTITY_BUNDLE_SCHEMA}")
    people = bundle.get("people")
    if not isinstance(people, list) or not people:
        raise ValueError("bundle.people must contain at least one person")

    normalized_people = []
    seen_ids: set[str] = set()
    assertion_count = 0
    for index, person in enumerate(people):
        if not isinstance(person, dict):
            raise ValueError(f"people[{index}] must be an object")
        display_name = str(person.get("display_name") or "").strip()
        if not display_name:
            raise ValueError(f"people[{index}].display_name is required")
        role = str(person.get("relationship_role") or "household_member").strip().lower()
        if role not in RELATIONSHIP_ROLES:
            raise ValueError(f"people[{index}] has unsupported relationship_role")
        person_id_raw = person.get("person_id")
        person_id = str(person_id_raw).strip() if person_id_raw is not None else None
        if person_id:
            if len(person_id) > 120:
                raise ValueError(f"people[{index}].person_id is too long")
            if person_id in seen_ids:
                raise ValueError(f"duplicate person_id in bundle: {person_id}")
            seen_ids.add(person_id)

        assertions_raw = person.get("assertions") or []
        if not isinstance(assertions_raw, list):
            raise ValueError(f"people[{index}].assertions must be an array")
        assertions = []
        for aindex, assertion in enumerate(assertions_raw):
            if not isinstance(assertion, dict):
                raise ValueError(f"people[{index}].assertions[{aindex}] must be an object")
            subject_key = str(assertion.get("subject_key") or "").strip()
            evidence = str(assertion.get("evidence_class") or "").strip().lower()
            source_actor = str(assertion.get("source_actor") or "migration").strip()
            if not subject_key:
                raise ValueError(f"people[{index}].assertions[{aindex}].subject_key is required")
            if evidence not in EVIDENCE_CLASSES:
                raise ValueError(f"people[{index}].assertions[{aindex}] has unsupported evidence_class")
            if not source_actor:
                raise ValueError(f"people[{index}].assertions[{aindex}].source_actor is required")
            confidence = float(assertion.get("confidence", 0.7))
            if confidence < 0 or confidence > 1:
                raise ValueError(f"people[{index}].assertions[{aindex}].confidence must be 0..1")
            assertions.append({
                "subject_key": subject_key,
                "value": assertion.get("value"),
                "evidence_class": evidence,
                "source_actor": source_actor,
                "source_ref": assertion.get("source_ref"),
                "confidence": confidence,
                "review_state": assertion.get("review_state"),
            })
            assertion_count += 1

        normalized_people.append({
            "person_id": person_id,
            "display_name": display_name,
            "relationship_role": role,
            "assertions": assertions,
        })

    normalized = {
        "schema": IDENTITY_BUNDLE_SCHEMA,
        "source": str(bundle.get("source") or "manual_normalized_bundle").strip(),
        "people": normalized_people,
        "metadata": bundle.get("metadata") if isinstance(bundle.get("metadata"), dict) else {},
    }
    return {
        "bundle": normalized,
        "summary": {
            "people": len(normalized_people),
            "assertions": assertion_count,
            "explicit_person_ids": sum(1 for x in normalized_people if x["person_id"]),
            "generated_person_ids": sum(1 for x in normalized_people if not x["person_id"]),
        },
    }


def validate_learning_thor_bundle(bundle: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize a Learning Thor migration inventory bundle."""
    if not isinstance(bundle, dict):
        raise ValueError("bundle must be a JSON object")
    if bundle.get("schema") != LEARNING_THOR_BUNDLE_SCHEMA:
        raise ValueError(f"bundle schema must be {LEARNING_THOR_BUNDLE_SCHEMA}")

    source = bundle.get("source")
    if not isinstance(source, dict):
        raise ValueError("bundle.source must be an object")
    source_id = str(source.get("source_id") or "").strip()
    relative_path = str(source.get("relative_path") or "").strip()
    if not source_id or not relative_path:
        raise ValueError("Learning Thor bundle source_id and relative_path are required")

    package = bundle.get("package")
    if not isinstance(package, dict):
        raise ValueError("bundle.package must be an object")
    package_version = str(package.get("version") or "").strip()
    if not package_version.startswith(LT_PACKAGE_PREFIX):
        raise ValueError("unsupported Learning Thor package version")

    raw = bundle.get("artifacts")
    if not isinstance(raw, list) or not raw:
        raise ValueError("bundle.artifacts must contain at least one artifact")
    artifacts: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    class_counts: dict[str, int] = {}
    domain_counts: dict[str, int] = {}
    total_bytes = 0
    for index, artifact in enumerate(raw):
        if not isinstance(artifact, dict):
            raise ValueError(f"artifacts[{index}] must be an object")
        path = str(artifact.get("relative_path") or "").replace("\\", "/").strip("/")
        if not path or ".." in Path(path).parts:
            raise ValueError(f"artifacts[{index}] has invalid relative_path")
        if path in seen_paths:
            raise ValueError(f"duplicate Learning Thor artifact path: {path}")
        seen_paths.add(path)

        digest = str(artifact.get("sha256") or "").strip().lower()
        if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            raise ValueError(f"artifacts[{index}] has invalid sha256")
        size_bytes = int(artifact.get("size_bytes") or 0)
        if size_bytes < 0:
            raise ValueError(f"artifacts[{index}] has invalid size_bytes")
        artifact_class = str(artifact.get("artifact_class") or "").strip().upper()
        domain = str(artifact.get("domain") or "").strip().lower()
        destination = str(artifact.get("destination") or "").strip()
        if not artifact_class or not domain or not destination:
            raise ValueError(
                f"artifacts[{index}] requires artifact_class, domain and destination"
            )
        people = sorted({
            str(value).strip()
            for value in (artifact.get("related_person_refs") or [])
            if str(value).strip()
        })
        refs = sorted({
            str(value).replace("\\", "/").strip("/")
            for value in (artifact.get("canonical_reference_paths") or [])
            if str(value).strip()
        })
        item = {
            "relative_path": path,
            "sha256": digest,
            "size_bytes": size_bytes,
            "artifact_class": artifact_class,
            "source_tier": str(artifact.get("source_tier") or ""),
            "event_date_from_path": str(
                artifact.get("event_date_from_path") or ""
            ),
            "era": str(artifact.get("era") or ""),
            "domain": domain,
            "artifact_type": str(artifact.get("artifact_type") or ""),
            "destination": destination,
            "person_ref": artifact.get("person_ref"),
            "related_person_refs": people,
            "evidence_credit": str(artifact.get("evidence_credit") or ""),
            "canonical_reference_paths": refs,
        }
        artifacts.append(item)
        total_bytes += size_bytes
        class_counts[artifact_class] = class_counts.get(artifact_class, 0) + 1
        domain_counts[domain] = domain_counts.get(domain, 0) + 1

    expected = int(package.get("raw_project_file_count") or 0)
    if expected and expected != len(artifacts):
        raise ValueError(
            f"Learning Thor artifact count mismatch: {len(artifacts)} != {expected}"
        )

    raw_phases = bundle.get("phases") or []
    if not isinstance(raw_phases, list) or not raw_phases:
        raise ValueError("Learning Thor bundle requires migration phases")
    phases: list[dict[str, Any]] = []
    phase_names: set[str] = set()
    for index, phase in enumerate(raw_phases):
        if not isinstance(phase, dict):
            raise ValueError(f"phases[{index}] must be an object")
        name = str(phase.get("phase") or "").strip()
        if not name or name in phase_names:
            raise ValueError(f"phases[{index}] has missing or duplicate phase")
        phase_names.add(name)
        phases.append({
            "phase": name,
            "label": str(phase.get("label") or name),
            "requires": [
                str(value).strip()
                for value in (phase.get("requires") or [])
                if str(value).strip()
            ],
            "gate": str(phase.get("gate") or ""),
        })
    for phase in phases:
        missing = [name for name in phase["requires"] if name not in phase_names]
        if missing:
            raise ValueError(
                f"phase {phase['phase']} references unknown dependencies: "
                + ", ".join(missing)
            )

    normalized = {
        "schema": LEARNING_THOR_BUNDLE_SCHEMA,
        "source": {
            "source_id": source_id,
            "relative_path": relative_path,
            "sha256": source.get("sha256"),
            "hash_status": str(source.get("hash_status") or ""),
            "size_bytes": int(source.get("size_bytes") or 0),
        },
        "package": {
            "kind": str(package.get("kind") or "learning-thor-full-ingest"),
            "version": package_version,
            "manifest_member": str(package.get("manifest_member") or ""),
            "summary_member": str(package.get("summary_member") or ""),
            "readme_member": package.get("readme_member"),
            "raw_project_file_count": len(artifacts),
            "raw_screenshot_count": int(package.get("raw_screenshot_count") or 0),
            "historical_raw_screenshot_pixels_present": bool(
                package.get("historical_raw_screenshot_pixels_present")
            ),
        },
        "artifacts": artifacts,
        "project": build_learning_thor_project(artifacts),
        "phases": phases,
        "policy": bundle.get("policy") if isinstance(bundle.get("policy"), dict) else {},
    }
    project_summary = normalized["project"]["summary"]
    return {
        "bundle": normalized,
        "summary": {
            "artifacts": len(artifacts),
            "bytes_declared": total_bytes,
            "phases": len(phases),
            "project_components": int(project_summary.get("components") or 0),
            "project_required_components": int(
                project_summary.get("required_components") or 0
            ),
            "project_required_source_covered": int(
                project_summary.get("required_source_covered") or 0
            ),
            "project_bootstrap_ready": bool(
                project_summary.get("project_bootstrap_ready")
            ),
            "project_gaps": len(normalized["project"].get("gaps") or []),
            "by_artifact_class": dict(sorted(class_counts.items())),
            "by_domain": dict(sorted(domain_counts.items())),
        },
    }


class MigrationStore:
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
                CREATE TABLE IF NOT EXISTS plans (
                    plan_id TEXT PRIMARY KEY,
                    migration_type TEXT NOT NULL,
                    bundle_schema TEXT NOT NULL,
                    bundle_sha256 TEXT NOT NULL,
                    bundle_json TEXT NOT NULL,
                    summary_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    approved_by TEXT,
                    applied_by TEXT,
                    rollback_by TEXT,
                    failure TEXT,
                    created_at TEXT NOT NULL,
                    approved_at TEXT,
                    applied_at TEXT,
                    rolled_back_at TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_migration_plans_status
                    ON plans(status, created_at DESC);

                CREATE TABLE IF NOT EXISTS targets (
                    target_id TEXT PRIMARY KEY,
                    plan_id TEXT NOT NULL,
                    target_kind TEXT NOT NULL,
                    target_ref TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(plan_id) REFERENCES plans(plan_id)
                );
                CREATE INDEX IF NOT EXISTS idx_migration_targets_plan
                    ON targets(plan_id, created_at ASC);

                CREATE TABLE IF NOT EXISTS audit (
                    audit_id TEXT PRIMARY KEY,
                    plan_id TEXT,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    detail_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(plan_id) REFERENCES plans(plan_id)
                );
                CREATE INDEX IF NOT EXISTS idx_migration_audit_plan
                    ON audit(plan_id, created_at DESC);
                """
            )

    @staticmethod
    def _decode(raw: str) -> Any:
        return json.loads(raw)

    def _plan_row(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        item["bundle"] = self._decode(item.pop("bundle_json"))
        item["summary"] = self._decode(item.pop("summary_json"))
        return item

    def _audit(self, c: sqlite3.Connection, plan_id: str | None, event_type: str,
               actor: str, detail: dict[str, Any] | None = None) -> None:
        c.execute(
            "INSERT INTO audit(audit_id,plan_id,event_type,actor,detail_json,created_at) VALUES(?,?,?,?,?,?)",
            (
                f"migration-audit-{uuid.uuid4().hex}", plan_id, event_type, actor[:200],
                json.dumps(detail or {}, ensure_ascii=False, sort_keys=True), now(),
            ),
        )

    def create_identity_plan(self, bundle: dict[str, Any], created_by: str) -> dict[str, Any]:
        created_by = str(created_by or "").strip()
        if not created_by:
            raise ValueError("created_by is required")
        validated = validate_identity_bundle(bundle)
        normalized = validated["bundle"]
        digest = bundle_sha256(normalized)
        ts = now()
        plan_id = f"migration-{uuid.uuid4().hex}"
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO plans(
                    plan_id,migration_type,bundle_schema,bundle_sha256,bundle_json,summary_json,
                    status,created_by,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    plan_id, "identity_seed", IDENTITY_BUNDLE_SCHEMA, digest,
                    canonical_json(normalized), canonical_json(validated["summary"]),
                    "draft", created_by[:200], ts, ts,
                ),
            )
            self._audit(c, plan_id, "PLAN_CREATED", created_by, {
                "bundle_sha256": digest, "summary": validated["summary"],
            })
            row = c.execute("SELECT * FROM plans WHERE plan_id=?", (plan_id,)).fetchone()
        return self._plan_row(row) or {}


    def create_learning_thor_plan(
        self,
        bundle: dict[str, Any],
        created_by: str,
    ) -> dict[str, Any]:
        created_by = str(created_by or "").strip()
        if not created_by:
            raise ValueError("created_by is required")
        validated = validate_learning_thor_bundle(bundle)
        normalized = validated["bundle"]
        digest = bundle_sha256(normalized)
        ts = now()
        plan_id = f"migration-{uuid.uuid4().hex}"
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO plans(
                    plan_id,migration_type,bundle_schema,bundle_sha256,bundle_json,summary_json,
                    status,created_by,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    plan_id,
                    "learning_thor",
                    LEARNING_THOR_BUNDLE_SCHEMA,
                    digest,
                    canonical_json(normalized),
                    canonical_json(validated["summary"]),
                    "draft",
                    created_by[:200],
                    ts,
                    ts,
                ),
            )
            self._audit(
                c,
                plan_id,
                "PLAN_CREATED",
                created_by,
                {
                    "bundle_sha256": digest,
                    "summary": validated["summary"],
                    "package_version": normalized["package"]["version"],
                    "source_id": normalized["source"]["source_id"],
                },
            )
            row = c.execute(
                "SELECT * FROM plans WHERE plan_id=?",
                (plan_id,),
            ).fetchone()
        return self._plan_row(row) or {}

    def get_plan(self, plan_id: str) -> dict[str, Any]:
        with self.connect() as c:
            row = c.execute("SELECT * FROM plans WHERE plan_id=?", (plan_id,)).fetchone()
            if row is None:
                raise KeyError(plan_id)
            plan = self._plan_row(row) or {}
            targets = []
            for target in c.execute(
                "SELECT * FROM targets WHERE plan_id=? ORDER BY created_at ASC,target_id ASC",
                (plan_id,),
            ).fetchall():
                item = dict(target)
                item["metadata"] = json.loads(item.pop("metadata_json"))
                targets.append(item)
            audit = []
            for event in c.execute(
                "SELECT * FROM audit WHERE plan_id=? ORDER BY created_at DESC,audit_id DESC",
                (plan_id,),
            ).fetchall():
                item = dict(event)
                item["detail"] = json.loads(item.pop("detail_json"))
                audit.append(item)
        plan["targets"] = targets
        plan["audit"] = audit
        return plan

    def list_plans(self, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        with self.connect() as c:
            rows = c.execute(
                "SELECT * FROM plans ORDER BY created_at DESC,plan_id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._plan_row(row) or {} for row in rows]

    def approve(self, plan_id: str, actor: str, expected_sha256: str) -> dict[str, Any]:
        actor = str(actor or "").strip()
        expected_sha256 = str(expected_sha256 or "").strip().lower()
        if not actor:
            raise ValueError("actor is required")
        with self.connect() as c:
            row = c.execute("SELECT * FROM plans WHERE plan_id=?", (plan_id,)).fetchone()
            if row is None:
                raise KeyError(plan_id)
            if row["status"] != "draft":
                raise ValueError("only draft plans can be approved")
            if expected_sha256 != row["bundle_sha256"]:
                raise ValueError("approval hash does not match the plan bundle")
            ts = now()
            c.execute(
                "UPDATE plans SET status='approved',approved_by=?,approved_at=?,updated_at=? WHERE plan_id=?",
                (actor[:200], ts, ts, plan_id),
            )
            self._audit(c, plan_id, "PLAN_APPROVED", actor, {"bundle_sha256": expected_sha256})
        return self.get_plan(plan_id)

    def cancel(self, plan_id: str, actor: str, note: str = "") -> dict[str, Any]:
        actor = str(actor or "").strip()
        if not actor:
            raise ValueError("actor is required")
        with self.connect() as c:
            row = c.execute("SELECT status FROM plans WHERE plan_id=?", (plan_id,)).fetchone()
            if row is None:
                raise KeyError(plan_id)
            if row["status"] not in {"draft", "approved"}:
                raise ValueError("only draft or approved plans can be cancelled")
            ts = now()
            c.execute("UPDATE plans SET status='cancelled',updated_at=? WHERE plan_id=?", (ts, plan_id))
            self._audit(c, plan_id, "PLAN_CANCELLED", actor, {"note": str(note or "")[:4000]})
        return self.get_plan(plan_id)

    def mark_learning_thor_started(
        self,
        plan_id: str,
        actor: str,
        execution: dict[str, Any],
    ) -> dict[str, Any]:
        actor = str(actor or "").strip()
        if not actor:
            raise ValueError("actor is required")
        plan = self.get_plan(plan_id)
        if plan["migration_type"] != "learning_thor":
            raise ValueError("plan is not a Learning Thor migration")
        if plan["status"] == "running":
            return plan
        if plan["status"] not in {"approved", "failed"}:
            raise ValueError("Learning Thor plan must be approved before execution or retry")
        if bundle_sha256(plan["bundle"]) != plan["bundle_sha256"]:
            raise ValueError("stored bundle hash changed after approval")

        job = execution.get("job") if isinstance(execution.get("job"), dict) else {}
        job_id = str(job.get("id") or execution.get("job_id") or "").strip()
        if not job_id:
            raise ValueError("Learning Thor ingest execution returned no job id")
        with self.connect() as c:
            ts = now()
            c.execute(
                "UPDATE plans SET status='running',applied_by=?,applied_at=?,updated_at=?,failure=NULL WHERE plan_id=?",
                (actor[:200], ts, ts, plan_id),
            )
            self._record_target(
                c,
                plan_id,
                "ingest_job",
                job_id,
                {
                    "source_name": job.get("source_name"),
                    "source_project": job.get("source_project") or "Learning Thor",
                    "ingest_status": job.get("status"),
                    "deduplicated": bool(execution.get("deduplicated")),
                },
            )
            self._audit(
                c,
                plan_id,
                "LEARNING_THOR_INGEST_STARTED",
                actor,
                {
                    "job_id": job_id,
                    "source_name": job.get("source_name"),
                    "ingest_status": job.get("status"),
                    "deduplicated": bool(execution.get("deduplicated")),
                },
            )
        return self.get_plan(plan_id)

    def mark_learning_thor_failed(
        self,
        plan_id: str,
        actor: str,
        error: str,
    ) -> dict[str, Any]:
        actor = str(actor or "").strip()
        if not actor:
            raise ValueError("actor is required")
        plan = self.get_plan(plan_id)
        if plan["migration_type"] != "learning_thor":
            raise ValueError("plan is not a Learning Thor migration")
        if plan["status"] not in {"approved", "running", "failed"}:
            raise ValueError("Learning Thor plan is not executing")
        with self.connect() as c:
            ts = now()
            c.execute(
                "UPDATE plans SET status='failed',failure=?,updated_at=? WHERE plan_id=?",
                (str(error or "Learning Thor migration failed")[:4000], ts, plan_id),
            )
            self._audit(
                c,
                plan_id,
                "LEARNING_THOR_INGEST_FAILED",
                actor,
                {"error": str(error or "")[:4000]},
            )
        return self.get_plan(plan_id)

    def record_learning_thor_reconciliation(
        self,
        plan_id: str,
        actor: str,
        report: dict[str, Any],
        *,
        complete: bool = False,
    ) -> dict[str, Any]:
        actor = str(actor or "").strip()
        if not actor:
            raise ValueError("actor is required")
        plan = self.get_plan(plan_id)
        if plan["migration_type"] != "learning_thor":
            raise ValueError("plan is not a Learning Thor migration")
        if plan["status"] not in {"running", "failed", "applied"}:
            raise ValueError("Learning Thor plan has not started")
        if plan["status"] == "applied" and not complete:
            return plan

        summary = report.get("summary") if isinstance(report.get("summary"), dict) else {}
        detail = {
            "job_id": report.get("job_id"),
            "status": report.get("status"),
            "complete": bool(complete),
            "blockers": list(report.get("blockers") or [])[:100],
            "attention": list(report.get("attention") or [])[:100],
            "summary": summary,
        }
        with self.connect() as c:
            ts = now()
            if complete:
                c.execute(
                    "UPDATE plans SET status='applied',failure=NULL,updated_at=? WHERE plan_id=?",
                    (ts, plan_id),
                )
            elif plan["status"] == "failed":
                c.execute(
                    "UPDATE plans SET status='running',failure=NULL,updated_at=? WHERE plan_id=?",
                    (ts, plan_id),
                )
            else:
                c.execute(
                    "UPDATE plans SET updated_at=? WHERE plan_id=?",
                    (ts, plan_id),
                )
            self._audit(
                c,
                plan_id,
                "LEARNING_THOR_RECONCILED_COMPLETE"
                if complete
                else "LEARNING_THOR_RECONCILED",
                actor,
                detail,
            )
        return self.get_plan(plan_id)

    def learning_thor_project_binding_for_job(
        self,
        job_id: str,
    ) -> dict[str, Any] | None:
        job_id = str(job_id or "").strip()
        if not job_id:
            return None
        with self.connect() as c:
            row = c.execute(
                """
                SELECT p.plan_id,p.status,t.metadata_json
                FROM targets t
                JOIN plans p ON p.plan_id=t.plan_id
                WHERE t.target_kind='ingest_job'
                  AND t.target_ref=?
                  AND p.migration_type='learning_thor'
                ORDER BY t.created_at DESC
                LIMIT 1
                """,
                (job_id,),
            ).fetchone()
            if row is None:
                return None
            relation = c.execute(
                """
                SELECT target_ref,metadata_json
                FROM targets
                WHERE plan_id=? AND target_kind='relational_project'
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (row["plan_id"],),
            ).fetchone()
        if relation is None:
            return {
                "plan_id": str(row["plan_id"]),
                "plan_status": str(row["status"]),
                "job_id": job_id,
                "relation_id": None,
                "actor_person_id": None,
                "counterpart_person_id": None,
                "bound": False,
            }
        metadata = json.loads(relation["metadata_json"] or "{}")
        return {
            "plan_id": str(row["plan_id"]),
            "plan_status": str(row["status"]),
            "job_id": job_id,
            "relation_id": str(relation["target_ref"]),
            "actor_person_id": metadata.get("actor_person_id"),
            "counterpart_person_id": metadata.get("counterpart_person_id"),
            "source_label_bindings": (
                metadata.get("source_label_bindings")
                if isinstance(metadata.get("source_label_bindings"), dict)
                else {}
            ),
            "bound": True,
            "source_aliases_mutated": False,
        }

    def record_learning_thor_runtime_bootstrap(
        self,
        plan_id: str,
        actor: str,
        runtime: dict[str, Any],
    ) -> dict[str, Any]:
        actor = str(actor or "").strip()
        if not actor:
            raise ValueError("actor is required")
        plan = self.get_plan(plan_id)
        if plan["migration_type"] != "learning_thor":
            raise ValueError("plan is not a Learning Thor migration")
        if plan["status"] not in {"running", "applied"}:
            raise ValueError("Learning Thor runtime requires a started plan")

        run = runtime.get("run") if isinstance(runtime.get("run"), dict) else {}
        run_id = str(
            run.get("run_id")
            or runtime.get("run_id")
            or ""
        ).strip()
        relation_id = str(
            run.get("relation_id")
            or runtime.get("relation_id")
            or ""
        ).strip()
        if not run_id or not relation_id:
            raise ValueError("runtime bootstrap returned no run/relation id")

        with self.connect() as c:
            existing = c.execute(
                """
                SELECT 1 FROM targets
                WHERE plan_id=? AND target_kind='relational_runtime_run'
                  AND target_ref=?
                LIMIT 1
                """,
                (plan_id, run_id),
            ).fetchone()
            if existing is None:
                self._record_target(
                    c,
                    plan_id,
                    "relational_runtime_run",
                    run_id,
                    {
                        "relation_id": relation_id,
                        "status": run.get("status") or runtime.get("status"),
                        "local_date": run.get("local_date"),
                        "mode": run.get("mode"),
                        "boot_receipt_id": (
                            run.get("boot_receipt_id")
                            or runtime.get("boot_receipt_id")
                        ),
                        "writeback_receipt_id": (
                            run.get("writeback_receipt_id")
                            or runtime.get("writeback_receipt_id")
                        ),
                    },
                )
            self._audit(
                c,
                plan_id,
                "LEARNING_THOR_RUNTIME_BOOTSTRAPPED",
                actor,
                {
                    "run_id": run_id,
                    "relation_id": relation_id,
                    "status": run.get("status") or runtime.get("status"),
                    "local_date": run.get("local_date"),
                    "mode": run.get("mode"),
                    "boot_receipt_id": (
                        run.get("boot_receipt_id")
                        or runtime.get("boot_receipt_id")
                    ),
                    "writeback_receipt_id": (
                        run.get("writeback_receipt_id")
                        or runtime.get("writeback_receipt_id")
                    ),
                },
            )
        return self.get_plan(plan_id)

    def record_learning_thor_project_binding(
        self,
        plan_id: str,
        actor: str,
        bootstrap: dict[str, Any],
    ) -> dict[str, Any]:
        actor = str(actor or "").strip()
        if not actor:
            raise ValueError("actor is required")
        plan = self.get_plan(plan_id)
        if plan["migration_type"] != "learning_thor":
            raise ValueError("plan is not a Learning Thor migration")
        if plan["status"] not in {"running", "applied"}:
            raise ValueError("Learning Thor project binding requires a started plan")

        relation = (
            bootstrap.get("relation")
            if isinstance(bootstrap.get("relation"), dict)
            else {}
        )
        relation_id = str(relation.get("relation_id") or "").strip()
        actor_person = (
            bootstrap.get("actor")
            if isinstance(bootstrap.get("actor"), dict)
            else {}
        )
        counterpart = (
            bootstrap.get("counterpart")
            if isinstance(bootstrap.get("counterpart"), dict)
            else {}
        )
        actor_person_id = str(actor_person.get("person_id") or "").strip()
        counterpart_person_id = str(counterpart.get("person_id") or "").strip()
        if not relation_id or not actor_person_id or not counterpart_person_id:
            raise ValueError(
                "Learning Thor project binding requires relation, actor, and counterpart"
            )

        with self.connect() as c:
            existing = c.execute(
                """
                SELECT target_ref FROM targets
                WHERE plan_id=? AND target_kind='relational_project'
                ORDER BY created_at ASC LIMIT 1
                """,
                (plan_id,),
            ).fetchone()
            if existing is not None and str(existing["target_ref"]) != relation_id:
                raise ValueError(
                    "Learning Thor plan is already bound to a different relation"
                )

            if existing is None:
                self._record_target(
                    c,
                    plan_id,
                    "relational_project",
                    relation_id,
                    {
                        "project_id": bootstrap.get("project_id") or "learning-thor",
                        "label": relation.get("label") or "Learning Thor",
                        "actor_person_id": actor_person_id,
                        "counterpart_person_id": counterpart_person_id,
                        "source_label_bindings": (
                            bootstrap.get("source_label_bindings")
                            if isinstance(
                                bootstrap.get("source_label_bindings"),
                                dict,
                            )
                            else {}
                        ),
                        "owner_explicit": True,
                    },
                )

            for kind, ref, metadata in (
                (
                    "project_actor_person",
                    actor_person_id,
                    {
                        "display_name": actor_person.get("display_name"),
                        "role": "actor",
                    },
                ),
                (
                    "project_counterpart_person",
                    counterpart_person_id,
                    {
                        "display_name": counterpart.get("display_name"),
                        "role": "counterpart",
                    },
                ),
            ):
                found = c.execute(
                    """
                    SELECT 1 FROM targets
                    WHERE plan_id=? AND target_kind=? AND target_ref=?
                    LIMIT 1
                    """,
                    (plan_id, kind, ref),
                ).fetchone()
                if found is None:
                    self._record_target(c, plan_id, kind, ref, metadata)

            for component in bootstrap.get("components") or []:
                if not isinstance(component, dict):
                    continue
                component_id = str(component.get("component_id") or "").strip()
                if not component_id:
                    continue
                found = c.execute(
                    """
                    SELECT 1 FROM targets
                    WHERE plan_id=? AND target_kind='project_component_binding'
                      AND target_ref=?
                    LIMIT 1
                    """,
                    (plan_id, component_id),
                ).fetchone()
                if found is not None:
                    continue
                self._record_target(
                    c,
                    plan_id,
                    "project_component_binding",
                    component_id,
                    {
                        "title": component.get("title"),
                        "implementation": component.get("implementation") or [],
                        "binding_kind": component.get("binding_kind"),
                        "runtime_binding": component.get("runtime_binding"),
                        "source_status": component.get("source_status"),
                        "source_artifact_count": component.get(
                            "source_artifact_count"
                        ),
                        "owner_review_required": bool(
                            component.get("owner_review_required")
                        ),
                    },
                )

            self._audit(
                c,
                plan_id,
                "LEARNING_THOR_PROJECT_BOUND",
                actor,
                {
                    "relation_id": relation_id,
                    "actor_person_id": actor_person_id,
                    "counterpart_person_id": counterpart_person_id,
                    "project_scoped_source_labels": sorted(
                        (
                            bootstrap.get("source_label_bindings")
                            if isinstance(
                                bootstrap.get("source_label_bindings"),
                                dict,
                            )
                            else {}
                        ).keys()
                    ),
                    "component_bindings": len(
                        [
                            item
                            for item in (bootstrap.get("components") or [])
                            if isinstance(item, dict)
                            and str(item.get("component_id") or "").strip()
                        ]
                    ),
                    "project_gaps": len(bootstrap.get("project_gaps") or []),
                    "historical_state_imported": False,
                    "wall_values_imported": False,
                    "runtime_executed": False,
                },
            )
        return self.get_plan(plan_id)

    def _record_target(self, c: sqlite3.Connection, plan_id: str, kind: str,
                       ref: str, metadata: dict[str, Any] | None = None) -> None:
        c.execute(
            "INSERT INTO targets(target_id,plan_id,target_kind,target_ref,metadata_json,created_at) VALUES(?,?,?,?,?,?)",
            (
                f"migration-target-{uuid.uuid4().hex}", plan_id, kind, ref,
                json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True), now(),
            ),
        )

    def apply_identity_plan(self, plan_id: str, identity_store: Any, actor: str) -> dict[str, Any]:
        actor = str(actor or "").strip()
        if not actor:
            raise ValueError("actor is required")
        plan = self.get_plan(plan_id)
        if plan["status"] == "applied":
            return plan
        if plan["status"] != "approved":
            raise ValueError("plan must be approved before apply")
        if bundle_sha256(plan["bundle"]) != plan["bundle_sha256"]:
            raise ValueError("stored bundle hash changed after approval")

        # Preflight: explicit person IDs may not collide with authoritative state.
        existing_ids = {p["person_id"] for p in identity_store.list_people()}
        collisions = [
            p["person_id"] for p in plan["bundle"]["people"]
            if p.get("person_id") and p["person_id"] in existing_ids
        ]
        if collisions:
            raise ValueError("identity person_id collision: " + ", ".join(collisions))

        created_people: list[str] = []
        created_assertions: list[str] = []
        try:
            for pindex, person in enumerate(plan["bundle"]["people"]):
                created = identity_store.create_person(
                    person["display_name"],
                    person["relationship_role"],
                    person_id=person.get("person_id"),
                )
                person_id = created["person"]["person_id"]
                created_people.append(person_id)
                with self.connect() as c:
                    self._record_target(c, plan_id, "identity_person", person_id, {
                        "bundle_index": pindex, "display_name": person["display_name"],
                    })
                for aindex, assertion in enumerate(person.get("assertions") or []):
                    added = identity_store.add_assertion(
                        person_id,
                        assertion["subject_key"],
                        assertion.get("value"),
                        assertion["evidence_class"],
                        assertion["source_actor"],
                        source_ref=assertion.get("source_ref") or f"migration:{plan_id}:{pindex}:{aindex}",
                        confidence=float(assertion.get("confidence", 0.7)),
                        review_state=assertion.get("review_state"),
                    )
                    created_assertions.append(added["assertion_id"])
                    with self.connect() as c:
                        self._record_target(c, plan_id, "identity_assertion", added["assertion_id"], {
                            "person_id": person_id, "bundle_index": pindex,
                            "assertion_index": aindex, "subject_key": assertion["subject_key"],
                        })
            with self.connect() as c:
                ts = now()
                c.execute(
                    "UPDATE plans SET status='applied',applied_by=?,applied_at=?,updated_at=?,failure=NULL WHERE plan_id=?",
                    (actor[:200], ts, ts, plan_id),
                )
                self._audit(c, plan_id, "PLAN_APPLIED", actor, {
                    "people_created": len(created_people),
                    "assertions_created": len(created_assertions),
                })
        except Exception as exc:
            with self.connect() as c:
                ts = now()
                c.execute(
                    "UPDATE plans SET status='failed',failure=?,updated_at=? WHERE plan_id=?",
                    (str(exc)[:4000], ts, plan_id),
                )
                self._audit(c, plan_id, "PLAN_APPLY_FAILED", actor, {
                    "error": str(exc), "people_created": created_people,
                    "assertions_created": created_assertions,
                })
            raise
        return self.get_plan(plan_id)

    def rollback_identity_plan(self, plan_id: str, identity_store: Any, actor: str) -> dict[str, Any]:
        actor = str(actor or "").strip()
        if not actor:
            raise ValueError("actor is required")
        plan = self.get_plan(plan_id)
        if plan["migration_type"] != "identity_seed":
            raise ValueError("compensating identity rollback only supports identity_seed plans")
        if plan["status"] == "rolled_back":
            return plan
        if plan["status"] not in {"applied", "failed"}:
            raise ValueError("only applied or partially failed plans can be rolled back")

        assertion_targets = [x for x in plan["targets"] if x["target_kind"] == "identity_assertion"]
        person_targets = [x for x in plan["targets"] if x["target_kind"] == "identity_person"]
        rollback_errors = []

        for target in assertion_targets:
            try:
                item = identity_store.get_assertion(target["target_ref"])
                if item["review_state"] not in {"outdated", "rejected", "corrected"}:
                    identity_store.review_assertion(
                        target["target_ref"], "outdated", actor,
                        note=f"Compensating rollback for migration plan {plan_id}",
                    )
            except Exception as exc:
                rollback_errors.append({"target": target["target_ref"], "error": str(exc)})

        for target in person_targets:
            try:
                identity_store.set_person_status(
                    target["target_ref"], "archived", actor,
                    note=f"Compensating rollback for migration plan {plan_id}",
                )
            except Exception as exc:
                rollback_errors.append({"target": target["target_ref"], "error": str(exc)})

        with self.connect() as c:
            ts = now()
            status = "rolled_back" if not rollback_errors else "failed"
            c.execute(
                "UPDATE plans SET status=?,rollback_by=?,rolled_back_at=?,updated_at=?,failure=? WHERE plan_id=?",
                (
                    status, actor[:200], ts, ts,
                    None if not rollback_errors else json.dumps(rollback_errors, ensure_ascii=False),
                    plan_id,
                ),
            )
            self._audit(c, plan_id, "PLAN_ROLLBACK_COMPLETED" if not rollback_errors else "PLAN_ROLLBACK_PARTIAL",
                        actor, {"errors": rollback_errors})
        return self.get_plan(plan_id)

    def state(self, limit: int = 100) -> dict[str, Any]:
        plans = self.list_plans(limit=limit)
        counts = {state: 0 for state in sorted(PLAN_STATES)}
        for plan in self.list_plans(limit=500):
            counts[plan["status"]] = counts.get(plan["status"], 0) + 1
        return {
            "ok": True,
            "schema": SCHEMA,
            "summary": {
                "plans": sum(counts.values()),
                "draft": counts.get("draft", 0),
                "approved": counts.get("approved", 0),
                "running": counts.get("running", 0),
                "applied": counts.get("applied", 0),
                "rolled_back": counts.get("rolled_back", 0),
                "failed": counts.get("failed", 0),
            },
            "plans": plans,
            "supported": {
                "migration_types": ["identity_seed", "learning_thor"],
                "bundle_schemas": [
                    IDENTITY_BUNDLE_SCHEMA,
                    LEARNING_THOR_BUNDLE_SCHEMA,
                ],
            },
            "policy": {
                "automatic_apply": False,
                "approval_hash_required": True,
                "silent_import": False,
                "destructive_rollback": False,
                "rollback_is_compensating": True,
                "source_bundle_preserved": True,
            },
        }
