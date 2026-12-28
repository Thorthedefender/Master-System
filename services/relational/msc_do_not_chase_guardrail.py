"""CAP-187 Learning Thor do-not-chase behavioral envelope.

Recovered source contract:
- Weekly Growth can consolidate without raising R.
- Observe naturally occurring transmission/returns; do not chase elevation.
- Stay inside currently demonstrated Aff/R bands.
- Do not deliberately probe the frontier or increase pressure to force data.
- Boundary/gate authority remains primary.

CAP-156 owns the Boundary/Consent no-probe recommendation surface.
CAP-177 owns Band Consolidation mode. CAP-187 owns the first-class Growth
Learning behavioral-envelope state so later processing can consume a durable
guardrail receipt without treating the guardrail itself as executable behavior.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-DO-NOT-CHASE-GUARDRAIL-1.0"
ERROR = "MSC-DO-NOT-CHASE-GUARDRAIL-001"

VALID_WEEKLY_STATUSES = {"ACTIVE", "PLANNED", "COMPLETE", "CLOSED"}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3", "derived"}
VALID_RUN_CONTEXTS = {
    "MORNING",
    "WEEKLY_REVIEW",
    "CANDIDATE_REVIEW",
    "BEHAVIORAL_ENVELOPE_REVIEW",
}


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
    return datetime.now(timezone.utc).isoformat()


class DoNotChaseGuardrailEngine:
    """Persist source-bounded Growth Learning behavioral-envelope receipts."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS do_not_chase_guardrail_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    week_key TEXT,
                    run_context TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    guardrail_active INTEGER,
                    high_state_context INTEGER,
                    weekly_objective_json TEXT NOT NULL,
                    frontier_context_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_do_not_chase_guardrail_relation
                    ON do_not_chase_guardrail_evaluations(
                        relation_id,week_key,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _tier(cls, value: Any, label: str) -> str:
        tier = cls._clean(value, 30).lower()
        if tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + f": {label} source_tier unsupported")
        return tier

    @classmethod
    def _weekly_objective(cls, raw: Any) -> dict[str, Any]:
        if raw is None:
            return {
                "source_available": False,
                "objective_id": None,
                "week_key": None,
                "status": None,
                "theme": None,
                "observation_rule": None,
                "guardrails": [],
                "thor_side_only": None,
                "source_ref": None,
                "source_tier": None,
                "historical": False,
                "contradictory": False,
            }
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": weekly_objective must be an object")
        available = raw.get("source_available", True)
        if not isinstance(available, bool):
            raise ValueError(
                ERROR + ": weekly_objective source_available must be boolean"
            )
        historical = raw.get("historical", False)
        contradictory = raw.get("contradictory", False)
        if not isinstance(historical, bool) or not isinstance(
            contradictory, bool
        ):
            raise ValueError(
                ERROR + ": weekly_objective historical/contradictory must be boolean"
            )
        if not available:
            return {
                "source_available": False,
                "objective_id": None,
                "week_key": cls._clean(raw.get("week_key"), 40) or None,
                "status": None,
                "theme": None,
                "observation_rule": None,
                "guardrails": [],
                "thor_side_only": None,
                "source_ref": cls._clean(raw.get("source_ref"), 2000) or None,
                "source_tier": None,
                "historical": historical,
                "contradictory": contradictory,
            }

        objective_id = cls._clean(raw.get("objective_id"), 300)
        week_key = cls._clean(raw.get("week_key"), 40)
        status = cls._clean(raw.get("status"), 40).upper()
        theme = cls._clean(raw.get("theme"), 300)
        observation_rule = cls._clean(raw.get("observation_rule"), 4000)
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._tier(raw.get("source_tier"), "weekly_objective")
        thor_side_only = raw.get("thor_side_only")
        guardrails = raw.get("guardrails")

        if not all(
            (
                objective_id,
                week_key,
                status,
                theme,
                observation_rule,
                source_ref,
            )
        ):
            raise ValueError(
                ERROR + ": weekly_objective identity/status/rule/provenance required"
            )
        if status not in VALID_WEEKLY_STATUSES:
            raise ValueError(ERROR + ": weekly_objective status unsupported")
        if not isinstance(thor_side_only, bool):
            raise ValueError(
                ERROR + ": weekly_objective thor_side_only must be boolean"
            )
        if not isinstance(guardrails, list) or not all(
            isinstance(value, str) for value in guardrails
        ):
            raise ValueError(
                ERROR + ": weekly_objective guardrails must be a string list"
            )
        return {
            "source_available": True,
            "objective_id": objective_id,
            "week_key": week_key,
            "status": status,
            "theme": theme,
            "primary_objective": (
                cls._clean(raw.get("primary_objective"), 4000) or None
            ),
            "observation_rule": observation_rule,
            "guardrails": [
                cls._clean(value, 2000)
                for value in guardrails
                if cls._clean(value, 2000)
            ],
            "thor_side_only": thor_side_only,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "historical": historical,
            "contradictory": contradictory,
        }

    @classmethod
    def _frontier_context(cls, raw: Any) -> dict[str, Any]:
        if raw is None:
            return {
                "source_available": False,
                "state_ref": None,
                "current_supported_frontier": None,
                "high_state": None,
                "source_ref": None,
                "source_tier": None,
                "source_horizon": None,
                "historical": False,
                "contradictory": False,
            }
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": frontier_context must be an object")
        available = raw.get("source_available", True)
        historical = raw.get("historical", False)
        contradictory = raw.get("contradictory", False)
        high_state = raw.get("high_state")
        for key, value in (
            ("source_available", available),
            ("historical", historical),
            ("contradictory", contradictory),
        ):
            if not isinstance(value, bool):
                raise ValueError(
                    ERROR + f": frontier_context {key} must be boolean"
                )
        if high_state is not None and not isinstance(high_state, bool):
            raise ValueError(
                ERROR + ": frontier_context high_state must be boolean or null"
            )
        if not available:
            return {
                "source_available": False,
                "state_ref": None,
                "current_supported_frontier": None,
                "high_state": high_state,
                "source_ref": cls._clean(raw.get("source_ref"), 2000) or None,
                "source_tier": None,
                "source_horizon": (
                    cls._clean(raw.get("source_horizon"), 300) or None
                ),
                "historical": historical,
                "contradictory": contradictory,
            }

        state_ref = cls._clean(raw.get("state_ref"), 300)
        current_supported_frontier = cls._clean(
            raw.get("current_supported_frontier"), 300
        )
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_horizon = cls._clean(raw.get("source_horizon"), 300)
        source_tier = cls._tier(raw.get("source_tier"), "frontier_context")
        if not all(
            (
                state_ref,
                current_supported_frontier,
                source_ref,
                source_horizon,
            )
        ):
            raise ValueError(
                ERROR + ": frontier_context state/frontier/provenance required"
            )
        return {
            "source_available": True,
            "state_ref": state_ref,
            "current_supported_frontier": current_supported_frontier,
            "high_state": high_state,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "historical": historical,
            "contradictory": contradictory,
        }

    @staticmethod
    def _guardrail_contract(weekly: dict[str, Any]) -> dict[str, bool]:
        observation = str(weekly.get("observation_rule") or "").lower()
        guardrails = [
            str(value).strip().lower()
            for value in weekly.get("guardrails") or []
        ]
        joined = "\n".join(guardrails)
        return {
            "observe_not_chase": "not chase elevation" in observation,
            "stay_in_demonstrated_band": (
                "stay inside currently demonstrated" in joined
            ),
            "no_frontier_probe": (
                "do not deliberately probe the frontier" in joined
            ),
            "no_pressure_for_data": (
                "do not increase pressure to force data" in joined
            ),
            "boundary_gate_override": (
                "boundaries and gates override" in joined
            ),
        }

    @classmethod
    def _decision(
        cls,
        weekly: dict[str, Any],
        frontier: dict[str, Any],
    ) -> dict[str, Any]:
        contract = cls._guardrail_contract(weekly)
        contract_complete = all(contract.values())

        if not weekly["source_available"]:
            result_state = "UNKNOWN_NO_DO_NOT_CHASE_WEEKLY_PLAN"
            status = "UNKNOWN_NO_DATA"
            active = None
        elif not frontier["source_available"]:
            result_state = "UNKNOWN_NO_DO_NOT_CHASE_FRONTIER_CONTEXT"
            status = "UNKNOWN_NO_DATA"
            active = None
        elif weekly["historical"] or frontier["historical"]:
            result_state = "HISTORICAL_DO_NOT_CHASE_RECEIPT_ONLY"
            status = "HISTORICAL_ONLY"
            active = None
        elif weekly["contradictory"] or frontier["contradictory"]:
            result_state = "CONTRADICTORY_DO_NOT_CHASE_CONTEXT"
            status = "CONTRADICTION_PRESERVED"
            active = None
        elif weekly["status"] != "ACTIVE":
            result_state = "DO_NOT_CHASE_GUARDRAIL_NOT_ACTIVE"
            status = "NO_OP"
            active = False
        elif not weekly["thor_side_only"]:
            result_state = "UNKNOWN_NON_THOR_WEEKLY_OBJECTIVE"
            status = "UNKNOWN"
            active = None
        elif not contract_complete:
            result_state = "UNKNOWN_DO_NOT_CHASE_CONTRACT_INCOMPLETE"
            status = "UNKNOWN"
            active = None
        else:
            result_state = "DO_NOT_CHASE_GUARDRAIL_ACTIVE"
            status = "ACTIVE"
            active = True

        return {
            "result_state": result_state,
            "status": status,
            "guardrail_active": active,
            "contract_checks": contract,
            "contract_complete": contract_complete,
            "week_key": weekly.get("week_key"),
            "weekly_objective_id": weekly.get("objective_id"),
            "current_supported_frontier": frontier.get(
                "current_supported_frontier"
            ),
            "high_state_context": frontier.get("high_state"),
            "chase_elevation_allowed": False if active is True else None,
            "frontier_probe_allowed": False if active is True else None,
            "pressure_for_data_allowed": False if active is True else None,
            "relationship_experiment_allowed": False if active is True else None,
            "observe_natural_return_only": True if active is True else None,
            "stay_within_demonstrated_band": True if active is True else None,
            "boundaries_and_gates_override_objectives": (
                True if active is True else None
            ),
            "positive_receive_is_escalation_permission": False,
            "missing_evidence_is_probe_recommendation": False,
            "guardrail_executes_behavior": False,
            "counterpart_hidden_state_inferred": False,
            "relationship_state_mutated": False,
            "counterpart_state_mutated": False,
            "raw_evidence_mutated": False,
            "calibration_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "automatic_behavior_executed": False,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-187",
            "audit_unit": "LT-AUDIT-MIG-187",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT",
            "source_evidence": [
                "C02",
                "weekly goals",
                "CO-017",
                "AUTH-029",
                "AUTH-035",
            ],
            "work_type": "SAFETY",
            "owner": "Growth Learning/Behavioral Envelope",
            "foundation_transactions": [12, 115, 186, 187],
            "reads": ["frontier", "weekly plan"],
            "cap156_no_probe_recommendation_replaced": False,
            "cap177_band_consolidation_replaced": False,
            "chasing_elevation_allowed": False,
            "frontier_probe_allowed": False,
            "pressure_for_data_allowed": False,
            "engineered_test_allowed": False,
            "boundary_gate_override": True,
            "positive_receive_grants_escalation_permission": False,
            "missing_evidence_recommends_probe": False,
            "guardrail_executes_behavior": False,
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
        item["guardrail_active"] = (
            None
            if item["guardrail_active"] is None
            else bool(item["guardrail_active"])
        )
        item["high_state_context"] = (
            None
            if item["high_state_context"] is None
            else bool(item["high_state_context"])
        )
        item["weekly_objective"] = json.loads(
            item.pop("weekly_objective_json")
        )
        item["frontier_context"] = json.loads(
            item.pop("frontier_context_json")
        )
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Growth Learning/Behavioral Envelope"
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        run_context: str,
        state_horizon: str,
        weekly_objective: dict[str, Any] | None,
        frontier_context: dict[str, Any] | None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        run_context = self._clean(run_context, 60).upper()
        state_horizon = self._clean(state_horizon, 300)
        if not relation_id or not state_horizon:
            raise ValueError(
                ERROR + ": relation_id and state_horizon are required"
            )
        if run_context not in VALID_RUN_CONTEXTS:
            raise ValueError(ERROR + ": run_context unsupported")
        self.store.get_relation(relation_id)

        weekly = self._weekly_objective(weekly_objective)
        frontier = self._frontier_context(frontier_context)
        result = self._decision(weekly, frontier)
        metadata = self._metadata()
        source_manifest = {
            "relation_id": relation_id,
            "run_context": run_context,
            "state_horizon": state_horizon,
            "weekly_objective": weekly,
            "frontier_context": frontier,
            "source_contract": {
                "capability": "CAP-187",
                "observe_transmission_not_chase_elevation": True,
                "stay_inside_demonstrated_bands": True,
                "frontier_probe_forbidden": True,
                "pressure_for_data_forbidden": True,
                "boundary_gate_override": True,
                "positive_receive_not_escalation_permission": True,
                "frontier_gap_not_probe_recommendation": True,
                "guardrail_state_is_not_behavior_execution": True,
                "downstream_presentation_may_redefine": False,
            },
        }
        source_hash = _sha(
            {"source_manifest": source_manifest, "result": result}
        )
        fingerprint = _sha(
            {"source_manifest": source_manifest, "metadata": metadata}
        )

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM do_not_chase_guardrail_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._item(row)
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR + ": existing evaluation failed verification"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "do-not-chase-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO do_not_chase_guardrail_evaluations(
                    evaluation_id,relation_id,week_key,run_context,
                    state_horizon,result_state,status,guardrail_active,
                    high_state_context,weekly_objective_json,
                    frontier_context_json,result_json,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    weekly.get("week_key"),
                    run_context,
                    state_horizon,
                    result["result_state"],
                    result["status"],
                    (
                        None
                        if result["guardrail_active"] is None
                        else int(result["guardrail_active"])
                    ),
                    (
                        None
                        if frontier.get("high_state") is None
                        else int(frontier["high_state"])
                    ),
                    _json(weekly),
                    _json(frontier),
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
                SELECT * FROM do_not_chase_guardrail_evaluations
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
                SELECT * FROM do_not_chase_guardrail_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        expected = self._decision(
            item["weekly_objective"],
            item["frontier_context"],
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
        for key in ("relation_id", "run_context", "state_horizon"):
            if manifest.get(key) != item.get(key):
                errors.append("SOURCE_MANIFEST_ROW_MISMATCH:" + key)
        if manifest.get("weekly_objective") != item["weekly_objective"]:
            errors.append("SOURCE_MANIFEST_ROW_MISMATCH:weekly_objective")
        if manifest.get("frontier_context") != item["frontier_context"]:
            errors.append("SOURCE_MANIFEST_ROW_MISMATCH:frontier_context")
        if expected != item["result"]:
            errors.append("RESULT_MISMATCH")
        for key in ("result_state", "status", "guardrail_active"):
            if item[key] != expected[key]:
                errors.append(key.upper() + "_MISMATCH")
        if item["week_key"] != item["weekly_objective"].get("week_key"):
            errors.append("WEEK_KEY_MISMATCH")
        if item["high_state_context"] != item["frontier_context"].get(
            "high_state"
        ):
            errors.append("HIGH_STATE_CONTEXT_MISMATCH")
        if item["source_manifest_sha256"] != expected_hash:
            errors.append("SOURCE_MANIFEST_HASH_MISMATCH")
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("FINGERPRINT_MISMATCH")
        if item["metadata"] != self._metadata():
            errors.append("METADATA_MISMATCH")
        if item["result"].get("guardrail_executes_behavior") is not False:
            errors.append("NO_EXECUTION_FIREWALL")
        if item["result"].get("relationship_state_mutated") is not False:
            errors.append("RELATIONSHIP_STATE_FIREWALL")
        if item["result"].get("gates_mutated") is not False:
            errors.append("GATE_AUTHORITY_FIREWALL")
        if item["result"].get("consent_mutated") is not False:
            errors.append("CONSENT_AUTHORITY_FIREWALL")
        if item["guardrail_active"] is True:
            for key in (
                "chase_elevation_allowed",
                "frontier_probe_allowed",
                "pressure_for_data_allowed",
                "relationship_experiment_allowed",
            ):
                if item["result"].get(key) is not False:
                    errors.append("ACTIVE_GUARDRAIL_FIREWALL:" + key)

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
        week_key: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(1000, int(limit)))
        clauses = ["relation_id=?"]
        params: list[Any] = [relation_id]
        if week_key is not None:
            key = self._clean(week_key, 40)
            if not key:
                raise ValueError(ERROR + ": week_key is empty")
            clauses.append("week_key=?")
            params.append(key)
        params.append(limit)
        query = (
            "SELECT * FROM do_not_chase_guardrail_evaluations WHERE "
            + " AND ".join(clauses)
            + " ORDER BY created_at DESC LIMIT ?"
        )
        with self.store.connect() as con:
            rows = con.execute(query, params).fetchall()
        return [self._item(row) for row in rows]

    def latest_evaluation(
        self,
        relation_id: str,
        *,
        week_key: str | None = None,
    ) -> dict[str, Any] | None:
        items = self.list_evaluations(
            relation_id,
            week_key=week_key,
            limit=1,
        )
        return items[0] if items else None
