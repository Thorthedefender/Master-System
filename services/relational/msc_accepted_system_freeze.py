"""CAP-183 source-bounded accepted-system stability policy.

Recovered contract:
- After an accepted Growth subsystem reaches the source acceptance level (~9.9/10),
  do not reopen repair work merely to keep polishing.
- A concrete unresolved defect or an explicit evolution request reopens work.
- Missing defect/evolution state is not silently converted into "nothing is wrong."
- This policy governs Growth/runtime repair stability only; it cannot freeze
  relational evidence/state, gates, consent, or unrelated MSC subsystems.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import uuid
from typing import Any

from services.relational.msc_growth_acceptance_feedback import (
    GrowthAcceptanceFeedbackEngine,
)


SCHEMA = "MSC-ACCEPTED-SYSTEM-FREEZE-1.0"
ERROR = "MSC-ACCEPTED-SYSTEM-FREEZE-001"
ACCEPTANCE_THRESHOLD = 9.9
VALID_RUN_CONTEXTS = {
    "REPAIR_CHECK",
    "STABILITY_REVIEW",
    "EVOLUTION_REVIEW",
}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3", "derived"}
VALID_DEFECT_STATUSES = {"OPEN", "RESOLVED"}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _sha(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class AcceptedSystemFreezeEngine:
    """Persist accepted-system repair-cycle stability decisions."""

    def __init__(
        self,
        store: Any,
        acceptance_feedback: GrowthAcceptanceFeedbackEngine | None = None,
    ) -> None:
        self.store = store
        self.acceptance_feedback = (
            acceptance_feedback or GrowthAcceptanceFeedbackEngine(store)
        )
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS accepted_system_freeze_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    run_context TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    subject_key TEXT NOT NULL,
                    subject_version TEXT,
                    acceptance_evaluation_id TEXT,
                    acceptance_rating REAL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    freeze_active INTEGER,
                    repair_allowed INTEGER,
                    unresolved_defect_count INTEGER NOT NULL,
                    acceptance_snapshot_json TEXT,
                    defect_register_json TEXT NOT NULL,
                    evolution_request_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_accepted_system_freeze_subject_day
                    ON accepted_system_freeze_evaluations(
                        relation_id,subject_key,local_date,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _local_date(value: Any) -> str:
        text = str(value or "").strip()
        try:
            return datetime.date.fromisoformat(text).isoformat()
        except ValueError as exc:
            raise ValueError(
                ERROR + ": local_date must be ISO YYYY-MM-DD"
            ) from exc

    @classmethod
    def _tier(cls, value: Any, label: str) -> str:
        tier = cls._clean(value, 30).lower()
        if tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + f": {label} source_tier is unsupported")
        return tier

    @classmethod
    def _defect_register(cls, raw: Any) -> dict[str, Any]:
        if raw is None:
            return {
                "source_available": False,
                "items": [],
                "source_ref": None,
                "source_tier": None,
                "source_horizon": None,
            }
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": defect_register must be an object")
        available = raw.get("source_available")
        if not isinstance(available, bool):
            raise ValueError(
                ERROR + ": defect_register source_available must be boolean"
            )
        source_ref = cls._clean(raw.get("source_ref"), 2000) or None
        source_horizon = cls._clean(raw.get("source_horizon"), 300) or None
        if not available:
            return {
                "source_available": False,
                "items": [],
                "source_ref": source_ref,
                "source_tier": None,
                "source_horizon": source_horizon,
            }

        source_tier = cls._tier(
            raw.get("source_tier"),
            "defect_register",
        )
        if not source_ref or not source_horizon:
            raise ValueError(
                ERROR
                + ": defect_register source_ref/source_horizon required"
            )
        raw_items = raw.get("items")
        if not isinstance(raw_items, list):
            raise ValueError(ERROR + ": defect_register.items must be a list")

        items: list[dict[str, Any]] = []
        ids: set[str] = set()
        for index, raw_item in enumerate(raw_items):
            if not isinstance(raw_item, dict):
                raise ValueError(
                    ERROR
                    + f": defect_register.items[{index}] must be an object"
                )
            defect_id = cls._clean(raw_item.get("defect_id"), 300)
            summary = cls._clean(raw_item.get("summary"), 1000)
            status = cls._clean(raw_item.get("status"), 40).upper()
            component = cls._clean(raw_item.get("component"), 300) or None
            defect_source_ref = (
                cls._clean(raw_item.get("source_ref"), 2000) or source_ref
            )
            if not defect_id or not summary or status not in VALID_DEFECT_STATUSES:
                raise ValueError(
                    ERROR
                    + f": defect_register.items[{index}] identity/summary/status invalid"
                )
            if defect_id in ids:
                raise ValueError(
                    ERROR + ": defect_register defect_id values must be unique"
                )
            ids.add(defect_id)
            items.append(
                {
                    "defect_id": defect_id,
                    "summary": summary,
                    "component": component,
                    "status": status,
                    "source_ref": defect_source_ref,
                }
            )
        return {
            "source_available": True,
            "items": items,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
        }

    @classmethod
    def _evolution_request(cls, raw: Any) -> dict[str, Any]:
        if raw is None:
            return {
                "source_available": False,
                "requested": None,
                "request_id": None,
                "detail": None,
                "source_ref": None,
                "source_tier": None,
                "source_horizon": None,
            }
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": evolution_request must be an object")
        available = raw.get("source_available")
        if not isinstance(available, bool):
            raise ValueError(
                ERROR + ": evolution_request source_available must be boolean"
            )
        source_ref = cls._clean(raw.get("source_ref"), 2000) or None
        source_horizon = cls._clean(raw.get("source_horizon"), 300) or None
        if not available:
            return {
                "source_available": False,
                "requested": None,
                "request_id": None,
                "detail": None,
                "source_ref": source_ref,
                "source_tier": None,
                "source_horizon": source_horizon,
            }

        requested = raw.get("requested")
        if not isinstance(requested, bool):
            raise ValueError(
                ERROR + ": evolution_request.requested must be boolean"
            )
        source_tier = cls._tier(
            raw.get("source_tier"),
            "evolution_request",
        )
        if not source_ref or not source_horizon:
            raise ValueError(
                ERROR
                + ": evolution_request source_ref/source_horizon required"
            )
        request_id = cls._clean(raw.get("request_id"), 300) or None
        detail = cls._clean(raw.get("detail"), 4000) or None
        if requested and not request_id:
            raise ValueError(
                ERROR + ": requested evolution requires request_id"
            )
        return {
            "source_available": True,
            "requested": requested,
            "request_id": request_id,
            "detail": detail,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-183",
            "audit_unit": "LT-AUDIT-MIG-183",
            "source_status": "CURRENT",
            "source_discovery_state": "IMPLICIT-CONTRACT",
            "source_evidence": [
                "C02 Sept18 acceptance",
                "CO-045",
                "PAT-070",
                "VER-027",
            ],
            "work_type": "RUNTIME",
            "owner": "Growth Learning/Stability Policy",
            "foundation_transactions": [12, 192],
            "reads": ["acceptance history", "defect register"],
            "acceptance_threshold": ACCEPTANCE_THRESHOLD,
            "accepted_without_defect_stays_frozen": True,
            "concrete_defect_reopens_repair": True,
            "explicit_evolution_reopens_work": True,
            "missing_defect_register_means_no_defect": False,
            "missing_evolution_state_means_no_request": False,
            "score_alone_authorizes_freeze": False,
            "automatic_repair_executed": False,
            "relationship_state_mutated": False,
            "counterpart_state_mutated": False,
            "raw_evidence_mutated": False,
            "calibration_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "automatic_behavior_executed": False,
        }

    def _latest_acceptance_at_or_before(
        self,
        relation_id: str,
        subject_key: str,
        local_date: str,
    ) -> dict[str, Any] | None:
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT *
                FROM growth_acceptance_feedback_evaluations
                WHERE relation_id=? AND subject_key=? AND local_date<=?
                ORDER BY local_date DESC, created_at DESC
                LIMIT 1
                """,
                (relation_id, subject_key, local_date),
            ).fetchone()
        if row is None:
            return None
        return self.acceptance_feedback._item(row)

    @staticmethod
    def _unresolved_defects(
        acceptance: dict[str, Any] | None,
        defect_register: dict[str, Any],
    ) -> list[dict[str, Any]]:
        if not defect_register["source_available"]:
            return []

        registered = {
            item["defect_id"]: item
            for item in defect_register["items"]
        }
        unresolved: dict[str, dict[str, Any]] = {
            item["defect_id"]: {
                **item,
                "reason": "DEFECT_REGISTER_OPEN",
            }
            for item in defect_register["items"]
            if item["status"] == "OPEN"
        }

        if acceptance is not None:
            for item in acceptance.get("concrete_defects") or []:
                defect_id = str(item.get("defect_id") or "").strip()
                if not defect_id:
                    continue
                registered_item = registered.get(defect_id)
                if registered_item is None:
                    unresolved[defect_id] = {
                        "defect_id": defect_id,
                        "summary": item.get("summary") or item.get("detail"),
                        "component": item.get("component"),
                        "status": "OPEN_UNREGISTERED",
                        "source_ref": acceptance["source_manifest"].get(
                            "source_ref"
                        ),
                        "reason": "ACCEPTANCE_DEFECT_NOT_RESOLVED_IN_REGISTER",
                    }
                elif registered_item["status"] == "OPEN":
                    unresolved[defect_id] = {
                        **registered_item,
                        "reason": "ACCEPTANCE_DEFECT_STILL_OPEN",
                    }
                else:
                    unresolved.pop(defect_id, None)

        return sorted(
            unresolved.values(),
            key=lambda item: str(item.get("defect_id") or ""),
        )

    @classmethod
    def _result(
        cls,
        *,
        acceptance: dict[str, Any] | None,
        defect_register: dict[str, Any],
        evolution_request: dict[str, Any],
    ) -> dict[str, Any]:
        if acceptance is None:
            result_state = "UNKNOWN_NO_ACCEPTANCE_HISTORY"
            status = "UNKNOWN_NO_DATA"
            freeze_active = None
            repair_allowed = None
            unresolved = []
        elif not defect_register["source_available"]:
            result_state = "UNKNOWN_NO_DEFECT_REGISTER"
            status = "UNKNOWN_NO_DATA"
            freeze_active = None
            repair_allowed = None
            unresolved = []
        elif not evolution_request["source_available"]:
            result_state = "UNKNOWN_NO_EVOLUTION_REQUEST_STATE"
            status = "UNKNOWN_NO_DATA"
            freeze_active = None
            repair_allowed = None
            unresolved = cls._unresolved_defects(
                acceptance,
                defect_register,
            )
        else:
            unresolved = cls._unresolved_defects(
                acceptance,
                defect_register,
            )
            rating = float(acceptance["rating"])
            evolution = evolution_request["requested"] is True

            if rating < ACCEPTANCE_THRESHOLD:
                result_state = "ACCEPTED_SYSTEM_NOT_AT_FREEZE_THRESHOLD"
                status = "OPEN_REPAIR"
                freeze_active = False
                repair_allowed = True
            elif unresolved and evolution:
                result_state = (
                    "ACCEPTED_SYSTEM_OPEN_FOR_DEFECT_AND_EVOLUTION"
                )
                status = "OPEN_REPAIR"
                freeze_active = False
                repair_allowed = True
            elif unresolved:
                result_state = (
                    "ACCEPTED_SYSTEM_REPAIR_REOPENED_FOR_CONCRETE_DEFECT"
                )
                status = "OPEN_REPAIR"
                freeze_active = False
                repair_allowed = True
            elif evolution:
                result_state = (
                    "ACCEPTED_SYSTEM_REOPENED_FOR_EXPLICIT_EVOLUTION"
                )
                status = "OPEN_EVOLUTION"
                freeze_active = False
                repair_allowed = True
            else:
                result_state = "ACCEPTED_SYSTEM_FREEZE_ACTIVE"
                status = "FROZEN"
                freeze_active = True
                repair_allowed = False

        return {
            "result_state": result_state,
            "status": status,
            "freeze_active": freeze_active,
            "repair_allowed": repair_allowed,
            "acceptance_threshold": ACCEPTANCE_THRESHOLD,
            "acceptance_rating": (
                None if acceptance is None else float(acceptance["rating"])
            ),
            "acceptance_evaluation_id": (
                None
                if acceptance is None
                else acceptance["evaluation_id"]
            ),
            "unresolved_defect_count": len(unresolved),
            "unresolved_defects": unresolved,
            "explicit_evolution_requested": (
                evolution_request.get("requested")
                if evolution_request["source_available"]
                else None
            ),
            "accepted_without_defect_stays_frozen": True,
            "concrete_defect_reopens_repair": True,
            "explicit_evolution_reopens_work": True,
            "missing_defect_register_treated_as_empty": False,
            "missing_evolution_state_treated_as_false": False,
            "automatic_repair_executed": False,
            "relationship_state_mutated": False,
            "counterpart_state_mutated": False,
            "raw_evidence_mutated": False,
            "calibration_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "automatic_behavior_executed": False,
        }

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["acceptance_snapshot"] = (
            None
            if item["acceptance_snapshot_json"] is None
            else json.loads(item.pop("acceptance_snapshot_json"))
        )
        if "acceptance_snapshot_json" in item:
            item.pop("acceptance_snapshot_json")
        item["defect_register"] = json.loads(
            item.pop("defect_register_json")
        )
        item["evolution_request"] = json.loads(
            item.pop("evolution_request_json")
        )
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Growth Learning/Stability Policy"
        item["freeze_active"] = (
            None
            if item["freeze_active"] is None
            else bool(item["freeze_active"])
        )
        item["repair_allowed"] = (
            None
            if item["repair_allowed"] is None
            else bool(item["repair_allowed"])
        )
        if item["acceptance_rating"] is not None:
            item["acceptance_rating"] = float(item["acceptance_rating"])
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        local_date: str,
        run_context: str,
        state_horizon: str,
        subject_key: str,
        defect_register: dict[str, Any] | None,
        evolution_request: dict[str, Any] | None,
        note: str = "",
        actor: str = "owner",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        local_date = self._local_date(local_date)
        run_context = self._clean(run_context, 40).upper()
        state_horizon = self._clean(state_horizon, 300)
        subject_key = self._clean(subject_key, 300)
        if not relation_id or not state_horizon or not subject_key:
            raise ValueError(
                ERROR
                + ": relation_id, state_horizon, and subject_key are required"
            )
        if run_context not in VALID_RUN_CONTEXTS:
            raise ValueError(ERROR + ": run_context is unsupported")
        self.store.get_relation(relation_id)

        acceptance = self._latest_acceptance_at_or_before(
            relation_id,
            subject_key,
            local_date,
        )
        defects = self._defect_register(defect_register)
        evolution = self._evolution_request(evolution_request)
        result = self._result(
            acceptance=acceptance,
            defect_register=defects,
            evolution_request=evolution,
        )
        metadata = self._metadata()
        subject_version = (
            None if acceptance is None else acceptance.get("subject_version")
        )
        source_manifest = {
            "relation_id": relation_id,
            "local_date": local_date,
            "run_context": run_context,
            "state_horizon": state_horizon,
            "subject_key": subject_key,
            "subject_version": subject_version,
            "acceptance_snapshot": acceptance,
            "defect_register": defects,
            "evolution_request": evolution,
            "source_contract": {
                "capability": "CAP-183",
                "accepted_threshold": ACCEPTANCE_THRESHOLD,
                "accepted_without_defect_stays_frozen": True,
                "concrete_defect_reopens_repair": True,
                "explicit_evolution_reopens_work": True,
                "missing_register_cannot_prove_no_defect": True,
                "missing_evolution_state_cannot_prove_no_request": True,
                "repair_is_not_executed_by_policy": True,
                "downstream_presentation_may_redefine": False,
            },
        }
        source_hash = _sha(
            {"source_manifest": source_manifest, "result": result}
        )
        fingerprint = _sha(
            {
                "source_manifest": source_manifest,
                "metadata": metadata,
            }
        )

        with self.store.connect() as con:
            existing = con.execute(
                """
                SELECT * FROM accepted_system_freeze_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if existing is not None:
            item = self._item(existing)
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR + ": existing evaluation failed verification"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "accepted-system-freeze-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO accepted_system_freeze_evaluations(
                    evaluation_id,relation_id,local_date,run_context,
                    state_horizon,subject_key,subject_version,
                    acceptance_evaluation_id,acceptance_rating,
                    result_state,status,freeze_active,repair_allowed,
                    unresolved_defect_count,acceptance_snapshot_json,
                    defect_register_json,evolution_request_json,result_json,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    local_date,
                    run_context,
                    state_horizon,
                    subject_key,
                    subject_version,
                    result["acceptance_evaluation_id"],
                    result["acceptance_rating"],
                    result["result_state"],
                    result["status"],
                    (
                        None
                        if result["freeze_active"] is None
                        else int(result["freeze_active"])
                    ),
                    (
                        None
                        if result["repair_allowed"] is None
                        else int(result["repair_allowed"])
                    ),
                    result["unresolved_defect_count"],
                    None if acceptance is None else _json(acceptance),
                    _json(defects),
                    _json(evolution),
                    _json(result),
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    _now(),
                ),
            )
            row = con.execute(
                """
                SELECT * FROM accepted_system_freeze_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()

        item = self._item(row)
        item["verification"] = self.verify_evaluation(evaluation_id)
        if not item["verification"]["ok"]:
            raise RuntimeError(
                ERROR + ": persisted evaluation failed verification"
            )
        item["deduplicated"] = False
        return item

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        if not evaluation_id:
            raise ValueError(ERROR + ": evaluation_id is required")
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM accepted_system_freeze_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        expected = self._result(
            acceptance=item["acceptance_snapshot"],
            defect_register=item["defect_register"],
            evolution_request=item["evolution_request"],
        )
        expected_hash = _sha(
            {
                "source_manifest": item["source_manifest"],
                "result": item["result"],
            }
        )
        expected_fingerprint = _sha(
            {
                "source_manifest": item["source_manifest"],
                "metadata": item["metadata"],
            }
        )
        errors: list[str] = []
        manifest = item["source_manifest"]
        for key in (
            "relation_id",
            "local_date",
            "run_context",
            "state_horizon",
            "subject_key",
            "subject_version",
        ):
            if manifest.get(key) != item.get(key):
                errors.append("SOURCE_MANIFEST_ROW_MISMATCH:" + key)
        if manifest.get("acceptance_snapshot") != item["acceptance_snapshot"]:
            errors.append("SOURCE_MANIFEST_ROW_MISMATCH:acceptance_snapshot")
        if manifest.get("defect_register") != item["defect_register"]:
            errors.append("SOURCE_MANIFEST_ROW_MISMATCH:defect_register")
        if manifest.get("evolution_request") != item["evolution_request"]:
            errors.append("SOURCE_MANIFEST_ROW_MISMATCH:evolution_request")
        if expected != item["result"]:
            errors.append("RESULT_MISMATCH")
        if item["result_state"] != expected["result_state"]:
            errors.append("RESULT_STATE_MISMATCH")
        if item["status"] != expected["status"]:
            errors.append("STATUS_MISMATCH")
        if item["freeze_active"] != expected["freeze_active"]:
            errors.append("FREEZE_STATE_MISMATCH")
        if item["repair_allowed"] != expected["repair_allowed"]:
            errors.append("REPAIR_PERMISSION_MISMATCH")
        if (
            item["unresolved_defect_count"]
            != expected["unresolved_defect_count"]
        ):
            errors.append("DEFECT_COUNT_MISMATCH")
        if item["source_manifest_sha256"] != expected_hash:
            errors.append("SOURCE_MANIFEST_HASH_MISMATCH")
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("FINGERPRINT_MISMATCH")
        if item["metadata"] != self._metadata():
            errors.append("METADATA_MISMATCH")
        if item["result"].get("automatic_repair_executed") is not False:
            errors.append("AUTOMATIC_REPAIR_FIREWALL")
        if item["result"].get("relationship_state_mutated") is not False:
            errors.append("RELATIONAL_STATE_FIREWALL")
        if (
            item["status"] == "FROZEN"
            and item["repair_allowed"] is not False
        ):
            errors.append("FROZEN_REPAIR_PERMISSION_FIREWALL")

        return {
            "ok": not errors,
            "schema": SCHEMA,
            "evaluation_id": evaluation_id,
            "errors": errors,
        }

    def list_evaluations(
        self,
        relation_id: str,
        *,
        subject_key: str | None = None,
        local_date: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(1000, int(limit)))
        clauses = ["relation_id=?"]
        params: list[Any] = [relation_id]
        if subject_key is not None:
            key = self._clean(subject_key, 300)
            if not key:
                raise ValueError(ERROR + ": subject_key is empty")
            clauses.append("subject_key=?")
            params.append(key)
        if local_date is not None:
            clauses.append("local_date=?")
            params.append(self._local_date(local_date))
        params.append(limit)
        query = (
            "SELECT * FROM accepted_system_freeze_evaluations WHERE "
            + " AND ".join(clauses)
            + " ORDER BY local_date DESC, created_at DESC LIMIT ?"
        )
        with self.store.connect() as con:
            rows = con.execute(query, params).fetchall()
        return [self._item(row) for row in rows]

    def latest_evaluation(
        self,
        relation_id: str,
        *,
        subject_key: str | None = None,
        local_date: str | None = None,
    ) -> dict[str, Any] | None:
        items = self.list_evaluations(
            relation_id,
            subject_key=subject_key,
            local_date=local_date,
            limit=1,
        )
        return items[0] if items else None
