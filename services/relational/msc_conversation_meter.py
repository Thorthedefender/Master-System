"""CAP-179 today-scoped Conversation Meter.

The meter is a persisted presentation/analytics projection over the current
day's event register and action-sensor observations. It never backfills prior
days and never upgrades its derived output into evidence, relationship state,
calibration, consent, or hidden-state inference.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import uuid
from typing import Any


SCHEMA = "MSC-CONVERSATION-METER-1.0"
ERROR = "MSC-CONVERSATION-METER-001"
VALID_RUN_CONTEXTS = {"MORNING", "INTRADAY", "STATUS"}
VALID_DAY_STATUSES = {"OPEN", "CLOSED"}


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


class ConversationMeterEngine:
    """Persist CAP-179 current-day traffic/action meter receipts."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversation_meter_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    event_register_id TEXT,
                    run_context TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    meter_state TEXT NOT NULL,
                    traffic_event_count INTEGER NOT NULL,
                    action_observation_count INTEGER NOT NULL,
                    event_register_json TEXT NOT NULL,
                    action_observations_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_conversation_meter_relation_day
                    ON conversation_meter_evaluations(
                        relation_id,local_date,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _validate_local_date(value: Any) -> str:
        text = str(value or "").strip()
        try:
            parsed = datetime.date.fromisoformat(text)
        except ValueError as exc:
            raise ValueError(
                ERROR + ": local_date must be ISO YYYY-MM-DD"
            ) from exc
        return parsed.isoformat()

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-179",
            "audit_unit": "LT-AUDIT-MIG-179",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT-CORRECTION",
            "source_evidence": ["C01/C02 correction"],
            "work_type": "UI/ANALYTICS",
            "source_owner": "Growth Engine/Feature",
            "native_owner": "ActionSensor/Orchestrator Command Surface",
            "foundation_transactions": [12],
            "today_scoped": True,
            "prior_day_backfill_forbidden": True,
            "open_day_may_be_empty": True,
            "empty_open_state": "OPEN/EMPTY",
            "traffic_is_current_day_event_register_only": True,
            "action_metrics_are_explicit_observations_only": True,
            "missing_observation_is_negative_evidence": False,
            "dashboard_output_is_evidence": False,
            "relationship_wall_mutated": False,
            "calibration_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "hidden_state_inferred": False,
            "raw_evidence_mutated": False,
            "automatic_behavior_executed": False,
        }

    def _load_event_register(
        self,
        relation_id: str,
        local_date: str,
    ) -> dict[str, Any] | None:
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM relational_current_day_event_registers
                WHERE relation_id=? AND local_date=?
                """,
                (relation_id, local_date),
            ).fetchone()
        if row is None:
            return None
        item = dict(row)
        try:
            packet_index = json.loads(item.pop("packet_index_json"))
        except Exception as exc:
            raise ValueError(
                ERROR + ": event register packet_index_json is invalid"
            ) from exc
        if not isinstance(packet_index, list):
            raise ValueError(ERROR + ": event register packet_index must be a list")
        status = self._clean(item.get("status"), 40).upper()
        if status not in VALID_DAY_STATUSES:
            raise ValueError(ERROR + ": event register status is unsupported")

        normalized_packets: list[dict[str, Any]] = []
        seen_event_ids: set[str] = set()
        last_sequence = -1
        for index, raw in enumerate(packet_index):
            if not isinstance(raw, dict):
                raise ValueError(
                    ERROR + f": packet_index[{index}] must be an object"
                )
            event_id = self._clean(raw.get("event_id"), 300)
            event_time = self._clean(raw.get("event_time"), 120)
            available = self._clean(
                raw.get("available_to_engine_at"), 120
            )
            try:
                ingest_sequence = int(raw.get("ingest_sequence"))
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    ERROR + f": packet_index[{index}] ingest_sequence invalid"
                ) from exc
            if not event_id or not event_time or not available:
                raise ValueError(
                    ERROR + f": packet_index[{index}] identity/time required"
                )
            if event_id in seen_event_ids:
                raise ValueError(ERROR + ": duplicate current-day event_id")
            if ingest_sequence < last_sequence:
                raise ValueError(ERROR + ": packet index sequence regressed")
            if event_time[:10] != local_date:
                raise ValueError(
                    ERROR + ": prior/future-day packet cannot enter meter"
                )
            seen_event_ids.add(event_id)
            last_sequence = ingest_sequence
            normalized_packets.append(
                {
                    "event_id": event_id,
                    "ingest_sequence": ingest_sequence,
                    "event_time": event_time,
                    "available_to_engine_at": available,
                }
            )

        cursor = int(item.get("packet_cursor_sequence") or 0)
        if normalized_packets and cursor != max(
            packet["ingest_sequence"] for packet in normalized_packets
        ):
            raise ValueError(ERROR + ": event register cursor/index mismatch")
        if not normalized_packets and cursor != 0:
            raise ValueError(ERROR + ": empty register has nonzero packet cursor")

        return {
            "event_register_id": str(item["event_register_id"]),
            "relation_id": str(item["relation_id"]),
            "local_date": str(item["local_date"]),
            "status": status,
            "packet_cursor_sequence": cursor,
            "processed_horizon_sequence": int(
                item.get("processed_horizon_sequence") or 0
            ),
            "packet_index": normalized_packets,
            "created_by_run_id": item.get("created_by_run_id"),
            "created_at": item.get("created_at"),
            "updated_at": item.get("updated_at"),
        }

    def _load_action_observations(
        self,
        relation_id: str,
        local_date: str,
        packet_ids: set[str],
        through_sequence: int,
    ) -> list[dict[str, Any]]:
        if not packet_ids:
            return []
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT a.*,e.event_time,e.ingest_sequence,e.runtime_eligible,
                       e.source_ref,e.source_tier
                FROM action_observations a
                JOIN evidence_events e ON e.event_id=a.event_id
                WHERE a.relation_id=? AND e.relation_id=?
                  AND e.runtime_eligible=1
                  AND e.ingest_sequence<=?
                  AND substr(e.event_time,1,10)=?
                ORDER BY e.ingest_sequence,a.created_at,a.action_id
                """,
                (
                    relation_id,
                    relation_id,
                    max(0, int(through_sequence)),
                    local_date,
                ),
            ).fetchall()

        result: list[dict[str, Any]] = []
        for row in rows:
            if str(row["event_id"]) not in packet_ids:
                continue
            try:
                metadata = json.loads(row["metadata_json"] or "{}")
            except Exception as exc:
                raise ValueError(
                    ERROR + ": action observation metadata is invalid"
                ) from exc
            if not isinstance(metadata, dict):
                raise ValueError(
                    ERROR + ": action observation metadata must be an object"
                )
            affordance = None
            affordance_key = None
            for key in (
                "conversation_affordance",
                "affordance",
                "invitation_state",
            ):
                if key in metadata and metadata.get(key) is not None:
                    affordance = metadata.get(key)
                    affordance_key = key
                    break
            result.append(
                {
                    "action_id": str(row["action_id"]),
                    "event_id": str(row["event_id"]),
                    "event_time": str(row["event_time"]),
                    "ingest_sequence": int(row["ingest_sequence"]),
                    "actor_person_id": row["actor_person_id"],
                    "target_person_id": row["target_person_id"],
                    "domain": str(row["domain"]),
                    "observed_or_received": str(
                        row["observed_or_received"]
                    ),
                    "response_occurred": (
                        None
                        if row["response_occurred"] is None
                        else bool(row["response_occurred"])
                    ),
                    "response_mode": row["response_mode"],
                    "reciprocity_level": row["reciprocity_level"],
                    "initiator": (
                        None
                        if row["initiator"] is None
                        else bool(row["initiator"])
                    ),
                    "sustain": (
                        None
                        if row["sustain"] is None
                        else bool(row["sustain"])
                    ),
                    "reinitiation": (
                        None
                        if row["reinitiation"] is None
                        else bool(row["reinitiation"])
                    ),
                    "escalation": (
                        None
                        if row["escalation"] is None
                        else bool(row["escalation"])
                    ),
                    "confidence": float(row["confidence"]),
                    "source_action_key": row["source_action_key"],
                    "source_ref": str(row["source_ref"]),
                    "source_tier": str(row["source_tier"]),
                    "explicit_affordance_key": affordance_key,
                    "explicit_affordance": affordance,
                }
            )
        return result

    @staticmethod
    def _decision(
        event_register: dict[str, Any] | None,
        actions: list[dict[str, Any]],
    ) -> dict[str, str]:
        if event_register is None:
            return {
                "result_state": "UNKNOWN_NO_CURRENT_DAY_EVENT_REGISTER",
                "status": "UNKNOWN_NO_DATA",
                "meter_state": "UNKNOWN",
            }
        traffic_count = len(event_register["packet_index"])
        if traffic_count == 0:
            if event_register["status"] == "OPEN":
                return {
                    "result_state": "CONVERSATION_METER_OPEN_EMPTY",
                    "status": "OPEN_EMPTY",
                    "meter_state": "EMPTY",
                }
            return {
                "result_state": "CONVERSATION_METER_CLOSED_EMPTY",
                "status": "NO_OP",
                "meter_state": "EMPTY",
            }
        if not actions:
            return {
                "result_state": "CONVERSATION_METER_TRAFFIC_UNCLASSIFIED",
                "status": "PARTIAL",
                "meter_state": "PARTIAL",
            }
        return {
            "result_state": "CONVERSATION_METER_CURRENT_DAY_ACTIVE",
            "status": "ACTIVE",
            "meter_state": "ACTIVE",
        }

    @classmethod
    def _result(
        cls,
        event_register: dict[str, Any] | None,
        actions: list[dict[str, Any]],
    ) -> dict[str, Any]:
        decision = cls._decision(event_register, actions)
        packets = (
            event_register["packet_index"]
            if event_register is not None
            else []
        )
        affordances = [
            {
                "action_id": item["action_id"],
                "event_id": item["event_id"],
                "key": item["explicit_affordance_key"],
                "value": item["explicit_affordance"],
            }
            for item in actions
            if item["explicit_affordance_key"] is not None
        ]
        return {
            **decision,
            "day_status": (
                event_register["status"]
                if event_register is not None
                else None
            ),
            "traffic_event_count": len(packets),
            "action_observation_count": len(actions),
            "response_observation_count": sum(
                item["response_occurred"] is not None for item in actions
            ),
            "response_occurred_count": sum(
                item["response_occurred"] is True for item in actions
            ),
            "reciprocity_observation_count": sum(
                item["reciprocity_level"] is not None for item in actions
            ),
            "initiation_observation_count": sum(
                item["initiator"] is not None for item in actions
            ),
            "initiated_action_count": sum(
                item["initiator"] is True for item in actions
            ),
            "sustain_observation_count": sum(
                item["sustain"] is not None for item in actions
            ),
            "sustained_action_count": sum(
                item["sustain"] is True for item in actions
            ),
            "reinitiation_observation_count": sum(
                item["reinitiation"] is not None for item in actions
            ),
            "reinitiated_action_count": sum(
                item["reinitiation"] is True for item in actions
            ),
            "escalation_observation_count": sum(
                item["escalation"] is not None for item in actions
            ),
            "escalated_action_count": sum(
                item["escalation"] is True for item in actions
            ),
            "affordance_observation_count": len(affordances),
            "affordance_observations": affordances,
            "domains": sorted(
                {item["domain"] for item in actions if item["domain"]}
            ),
            "current_day_event_ids": [
                packet["event_id"] for packet in packets
            ],
            "today_scoped": True,
            "prior_day_backfill_performed": False,
            "missing_observation_treated_as_negative": False,
            "hidden_state_inferred": False,
            "relationship_wall_mutated": False,
            "calibration_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "raw_evidence_mutated": False,
            "meter_promoted_to_evidence": False,
            "automatic_behavior_executed": False,
        }

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["event_register"] = json.loads(
            item.pop("event_register_json")
        )
        item["action_observations"] = json.loads(
            item.pop("action_observations_json")
        )
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Growth Engine/Feature"
        item["today_scoped"] = True
        item["dashboard_output_is_evidence"] = False
        item["relationship_wall_mutated"] = False
        item["calibration_mutated"] = False
        item["gates_mutated"] = False
        item["consent_mutated"] = False
        item["hidden_state_inferred"] = False
        return item

    def evaluate_current_day(
        self,
        *,
        relation_id: str,
        local_date: str,
        run_context: str,
        state_horizon: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        local_date = self._validate_local_date(local_date)
        run_context = self._clean(run_context, 40).upper()
        state_horizon = self._clean(state_horizon, 300)
        if not relation_id or not state_horizon:
            raise ValueError(
                ERROR + ": relation_id and state_horizon are required"
            )
        if run_context not in VALID_RUN_CONTEXTS:
            raise ValueError(ERROR + ": run_context is unsupported")
        self.store.get_relation(relation_id)

        event_register = self._load_event_register(
            relation_id,
            local_date,
        )
        packet_ids = (
            {
                item["event_id"]
                for item in event_register["packet_index"]
            }
            if event_register is not None
            else set()
        )
        cursor = (
            event_register["packet_cursor_sequence"]
            if event_register is not None
            else 0
        )
        actions = self._load_action_observations(
            relation_id,
            local_date,
            packet_ids,
            cursor,
        )
        result = self._result(event_register, actions)
        metadata = self._metadata()
        source_manifest = {
            "relation_id": relation_id,
            "local_date": local_date,
            "run_context": run_context,
            "state_horizon": state_horizon,
            "event_register": event_register,
            "action_observations": actions,
            "source_contract": {
                "capability": "CAP-179",
                "today_only": True,
                "open_empty_required": True,
                "event_register_is_traffic_authority": True,
                "action_sensor_is_action_metric_authority": True,
                "downstream_presentation_may_redefine": False,
                "meter_is_evidence": False,
                "wall_recalibration_allowed": False,
                "hidden_state_inference_allowed": False,
                "consent_mutation_allowed": False,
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
                SELECT * FROM conversation_meter_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if existing is not None:
            item = self._item(existing)
            verification = self.verify_evaluation(
                item["evaluation_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR + ": existing meter receipt failed verification"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "conversation-meter-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO conversation_meter_evaluations(
                    evaluation_id,relation_id,local_date,event_register_id,
                    run_context,state_horizon,result_state,status,meter_state,
                    traffic_event_count,action_observation_count,
                    event_register_json,action_observations_json,result_json,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    local_date,
                    (
                        event_register["event_register_id"]
                        if event_register is not None
                        else None
                    ),
                    run_context,
                    state_horizon,
                    result["result_state"],
                    result["status"],
                    result["meter_state"],
                    result["traffic_event_count"],
                    result["action_observation_count"],
                    _json(event_register),
                    _json(actions),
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
                SELECT * FROM conversation_meter_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        item = self._item(row)
        item["verification"] = self.verify_evaluation(evaluation_id)
        if not item["verification"]["ok"]:
            raise RuntimeError(
                ERROR + ": persisted meter receipt failed verification"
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
                SELECT * FROM conversation_meter_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)
        item = self._item(row)
        expected_result = self._result(
            item["event_register"],
            item["action_observations"],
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
        ):
            if manifest.get(key) != item[key]:
                errors.append(key + "_mismatch")
        if manifest.get("event_register") != item["event_register"]:
            errors.append("event_register_payload_mismatch")
        if manifest.get("action_observations") != item["action_observations"]:
            errors.append("action_observations_payload_mismatch")
        for key in (
            "result_state",
            "status",
            "meter_state",
            "traffic_event_count",
            "action_observation_count",
        ):
            if item[key] != expected_result[key]:
                errors.append(key + "_mismatch")
            if item["result"].get(key) != expected_result[key]:
                errors.append("result_payload_" + key + "_mismatch")
        for key in (
            "today_scoped",
            "prior_day_backfill_performed",
            "missing_observation_treated_as_negative",
            "hidden_state_inferred",
            "relationship_wall_mutated",
            "calibration_mutated",
            "gates_mutated",
            "consent_mutated",
            "raw_evidence_mutated",
            "meter_promoted_to_evidence",
            "automatic_behavior_executed",
        ):
            if item["result"].get(key) != expected_result[key]:
                errors.append("result_payload_" + key + "_mismatch")
        if item["source_manifest_sha256"] != expected_hash:
            errors.append("source_manifest_sha256_mismatch")
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("evaluation_fingerprint_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("metadata_contract_mismatch")
        return {
            "ok": not errors,
            "evaluation_id": evaluation_id,
            "schema": SCHEMA,
            "errors": errors,
        }

    def latest_evaluation(
        self,
        relation_id: str,
        *,
        local_date: str | None = None,
    ) -> dict[str, Any] | None:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        date_value = (
            self._validate_local_date(local_date)
            if local_date
            else None
        )
        with self.store.connect() as con:
            if date_value:
                row = con.execute(
                    """
                    SELECT * FROM conversation_meter_evaluations
                    WHERE relation_id=? AND local_date=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT 1
                    """,
                    (relation_id, date_value),
                ).fetchone()
            else:
                row = con.execute(
                    """
                    SELECT * FROM conversation_meter_evaluations
                    WHERE relation_id=?
                    ORDER BY local_date DESC,created_at DESC,evaluation_id DESC
                    LIMIT 1
                    """,
                    (relation_id,),
                ).fetchone()
        return self._item(row) if row is not None else None

    def list_evaluations(
        self,
        relation_id: str,
        *,
        local_date: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit_value = max(1, min(500, int(limit)))
        date_value = (
            self._validate_local_date(local_date)
            if local_date
            else None
        )
        with self.store.connect() as con:
            if date_value:
                rows = con.execute(
                    """
                    SELECT * FROM conversation_meter_evaluations
                    WHERE relation_id=? AND local_date=?
                    ORDER BY created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, date_value, limit_value),
                ).fetchall()
            else:
                rows = con.execute(
                    """
                    SELECT * FROM conversation_meter_evaluations
                    WHERE relation_id=?
                    ORDER BY local_date DESC,created_at DESC,evaluation_id DESC
                    LIMIT ?
                    """,
                    (relation_id, limit_value),
                ).fetchall()
        return [self._item(row) for row in rows]
