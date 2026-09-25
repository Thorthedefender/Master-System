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


SCHEMA = "MSC-MIGRATION-PLANNER-1.0"
IDENTITY_BUNDLE_SCHEMA = "MSC-IDENTITY-SEED-1.0"
PLAN_STATES = {"draft", "approved", "applied", "rolled_back", "cancelled", "failed"}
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


class MigrationStore:
    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def connect(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.db_path)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        return c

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
                "applied": counts.get("applied", 0),
                "rolled_back": counts.get("rolled_back", 0),
                "failed": counts.get("failed", 0),
            },
            "plans": plans,
            "supported": {
                "migration_types": ["identity_seed"],
                "bundle_schemas": [IDENTITY_BUNDLE_SCHEMA],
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
