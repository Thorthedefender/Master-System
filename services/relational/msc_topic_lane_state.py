"""Topic-lane state tracking for Learning Thor reconciliation.

CAP-143 / SP3-005: a recurring topic lane can open, cap, or downshift without
causing global wall movement. This engine projects the latest explicit
source-bounded state from topic-specific packet history. It does not infer a
global escalation, branch-steer classification, targeted-return credit,
selection, enactment, consent, or numeric wall movement.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable


SCHEMA = "MSC-TOPIC-LANE-STATE-1.0"
ERROR = "MSC-RC-TOPIC-LANE-STATE-001"
PRIMARY_AUTHORITY_LAW = "AUTH-006"
AUTHORITY_LAWS = [
    "AUTH-006",
    "AUTH-007",
    "AUTH-024",
    "AUTH-025",
    "AUTH-027",
    "AUTH-028",
    "AUTH-035",
    "AUTH-036",
    "AUTH-038",
    "AUTH-039",
    "AUTH-040",
]
LANE_STATES = {"OPEN", "CAPPED", "DOWNSHIFTED"}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TopicLaneStateEngine:
    """Project latest explicit same-topic lane state from packet history."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS topic_lane_state_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    topic_key TEXT NOT NULL,
                    packet_ids_json TEXT NOT NULL,
                    packet_count INTEGER NOT NULL,
                    current_lane_state TEXT,
                    selected_packet_id TEXT,
                    source_manifest_json TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_topic_lane_state
                    ON topic_lane_state_evaluations(
                        relation_id,horizon_kind,topic_key,created_at DESC
                    );
                """
            )

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-143",
            "source_contract_class": "REPEATED-BEHAVIOR",
            "source_evidence": "Live Wall 2026-09-24",
            "source_packet": "recurring topic lane",
            "source_semantic": "topic-specific packet history",
            "source_rules": ["SP3-005"],
            "work_type": "STATE MODEL",
            "owner": "Relationship State/LaneTracker",
            "authority_laws": AUTHORITY_LAWS,
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "lane_state_is_topic_specific": True,
            "explicit_lane_states": sorted(LANE_STATES),
            "lane_can_open_without_global_wall_movement": True,
            "lane_can_cap_without_global_wall_movement": True,
            "lane_can_downshift_without_global_wall_movement": True,
            "packet_volume_does_not_create_recurrence_threshold": True,
            "latest_explicit_same_topic_state_selected": True,
            "cross_topic_packet_can_define_lane_state": False,
            "missing_topic_history_is_negative_relationship_evidence": False,
            "lane_state_implies_global_escalation": False,
            "lane_state_is_numeric_wall_delta": False,
            "lane_state_is_behavioral_selection": False,
            "lane_state_is_formal_selection": False,
            "lane_state_is_enactment": False,
            "lane_state_is_consent": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_topic_lane": False,
            "evaluation_mutates_global_wall": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_r_wall": False,
            "evaluation_mutates_s_wall": False,
            "evaluation_mutates_behavioral_selection": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "historical_state_can_self_promote_current": False,
            "selected_history_frozen_in_receipt": True,
            "later_packet_history_creates_new_receipt": True,
            "cap_144_branch_steer_downshift_implemented_here": False,
            "cap_145_targeted_return_credit_implemented_here": False,
        }

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _normalize_horizon(cls, value: Any) -> str:
        horizon = cls._clean(value, 32).upper()
        if horizon not in {"CURRENT", "HISTORICAL"}:
            raise ValueError(ERROR + ": horizon_kind must be CURRENT or HISTORICAL")
        return horizon

    @staticmethod
    def _parse_time(value: Any, field: str) -> datetime:
        text = str(value or "").strip()
        if not text:
            raise ValueError(ERROR + f": {field} is required")
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(ERROR + f": {field} must be ISO-8601") from exc
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    @classmethod
    def _normalize_lane_state(cls, value: Any) -> tuple[str, Any]:
        source_native = value
        state = cls._clean(value, 64).upper()
        aliases = {
            "OPENED": "OPEN",
            "CAP": "CAPPED",
            "DOWNSHIFT": "DOWNSHIFTED",
        }
        state = aliases.get(state, state)
        if state not in LANE_STATES:
            raise ValueError(
                ERROR + ": lane_state must be OPEN, CAPPED, or DOWNSHIFTED"
            )
        return state, source_native

    @classmethod
    def _normalize_packet(cls, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ValueError(ERROR + ": every topic packet must be an object")
        packet_id = cls._clean(value.get("packet_id"), 300)
        topic_key = cls._clean(value.get("topic_key"), 300)
        source_ref = cls._clean(value.get("source_ref"), 1000)
        source_tier = cls._clean(value.get("source_tier"), 100)
        source_identity = cls._clean(value.get("source_identity"), 500)
        observed_at = cls._clean(value.get("observed_at"), 100)
        if not all(
            [
                packet_id,
                topic_key,
                source_ref,
                source_tier,
                source_identity,
                observed_at,
            ]
        ):
            raise ValueError(
                ERROR
                + ": every packet requires packet_id, topic_key, source_ref, "
                + "source_tier, source_identity, and observed_at"
            )
        observed = cls._parse_time(observed_at, "observed_at")
        lane_state, source_native = cls._normalize_lane_state(
            value.get("lane_state")
        )
        if "lane_state_source_native" in value:
            preserved_native = value.get("lane_state_source_native")
            preserved_state, _ = cls._normalize_lane_state(preserved_native)
            if preserved_state != lane_state:
                raise ValueError(
                    ERROR + ": lane_state_source_native conflicts with lane_state"
                )
            source_native = preserved_native
        return {
            "packet_id": packet_id,
            "topic_key": topic_key,
            "lane_state": lane_state,
            "lane_state_source_native": source_native,
            "observed_at": observed_at,
            "observed_at_utc": observed.isoformat(),
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
        }

    @classmethod
    def _normalize_history(
        cls,
        values: Iterable[Any] | None,
        *,
        topic_key: str,
    ) -> list[dict[str, Any]]:
        if values is None:
            return []
        if isinstance(values, (str, bytes, dict)):
            raise ValueError(ERROR + ": topic_packet_history must be an array")
        packets = [cls._normalize_packet(value) for value in values]
        ids = [packet["packet_id"] for packet in packets]
        if len(ids) != len(set(ids)):
            raise ValueError(ERROR + ": packet_id values must be unique")
        for packet in packets:
            if packet["topic_key"] != topic_key:
                raise ValueError(
                    ERROR + ": all history packets must match topic_key"
                )
        return sorted(
            packets,
            key=lambda item: (
                item["observed_at_utc"],
                item["packet_id"],
            ),
        )

    @staticmethod
    def _project(
        packets: list[dict[str, Any]],
    ) -> tuple[str | None, str | None, str, str]:
        if not packets:
            return (
                None,
                None,
                "UNKNOWN_NO_TOPIC_LANE_HISTORY",
                "UNKNOWN_NO_DATA",
            )
        selected = packets[-1]
        state = selected["lane_state"]
        result_state = "TOPIC_LANE_" + state
        return (
            state,
            selected["packet_id"],
            result_state,
            "STATE_RESOLVED",
        )

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        horizon_kind: str,
        topic_key: str,
        packets: list[dict[str, Any]],
        packet_ids: list[str],
        current_lane_state: str | None,
        selected_packet_id: str | None,
        result_state: str,
        status: str,
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "horizon_kind": horizon_kind,
            "topic_key": topic_key,
            "packets": packets,
            "packet_ids": packet_ids,
            "current_lane_state": current_lane_state,
            "selected_packet_id": selected_packet_id,
            "result_state": result_state,
            "status": status,
        }
        return hashlib.sha256(_json(payload).encode("utf-8")).hexdigest()

    @staticmethod
    def _fingerprint(
        *,
        source_manifest_sha256: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256": source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["packet_ids"] = json.loads(item.pop("packet_ids_json"))
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Relationship State/LaneTracker"
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        horizon_kind: str,
        topic_key: str,
        topic_packet_history: Iterable[Any] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        topic_key = self._clean(topic_key, 300)
        if not relation_id or not topic_key:
            raise ValueError(ERROR + ": relation_id and topic_key are required")
        self.store.get_relation(relation_id)
        horizon = self._normalize_horizon(horizon_kind)
        packets = self._normalize_history(
            topic_packet_history,
            topic_key=topic_key,
        )
        packet_ids = [packet["packet_id"] for packet in packets]
        (
            current_lane_state,
            selected_packet_id,
            result_state,
            status,
        ) = self._project(packets)
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            horizon_kind=horizon,
            topic_key=topic_key,
            packets=packets,
            packet_ids=packet_ids,
            current_lane_state=current_lane_state,
            selected_packet_id=selected_packet_id,
            result_state=result_state,
            status=status,
        )
        fingerprint = self._fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM topic_lane_state_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._item(row)
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "rel-topic-lane-state-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO topic_lane_state_evaluations(
                    evaluation_id,relation_id,horizon_kind,topic_key,
                    packet_ids_json,packet_count,current_lane_state,
                    selected_packet_id,source_manifest_json,result_state,status,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    horizon,
                    topic_key,
                    _json(packet_ids),
                    len(packets),
                    current_lane_state,
                    selected_packet_id,
                    _json(packets),
                    result_state,
                    status,
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    _now(),
                ),
            )
            row = con.execute(
                """
                SELECT * FROM topic_lane_state_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        item = self._item(row)
        item["verification"] = self.verify_evaluation(evaluation_id)
        item["deduplicated"] = False
        return item

    def list_evaluations(
        self,
        relation_id: str,
        *,
        horizon_kind: str | None = None,
        topic_key: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        params: list[Any] = [relation_id]
        where = "relation_id=?"
        if horizon_kind:
            where += " AND horizon_kind=?"
            params.append(self._normalize_horizon(horizon_kind))
        if topic_key:
            where += " AND topic_key=?"
            params.append(self._clean(topic_key, 300))
        params.append(max(1, min(int(limit), 1000)))
        with self.store.connect() as con:
            rows = con.execute(
                f"""
                SELECT * FROM topic_lane_state_evaluations
                WHERE {where}
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
        return [self._item(row) for row in rows]

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM topic_lane_state_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)
        item = self._item(row)
        errors: list[str] = []
        packets = item["source_manifest"]
        try:
            normalized = self._normalize_history(
                packets,
                topic_key=item["topic_key"],
            )
        except ValueError:
            normalized = []
            errors.append("source_history_normalization_failed")
        if packets != normalized:
            errors.append("source_manifest_normalization_mismatch")
        packet_ids = [packet["packet_id"] for packet in normalized]
        if item["packet_ids"] != packet_ids:
            errors.append("packet_ids_manifest_mismatch")
        if int(item["packet_count"]) != len(normalized):
            errors.append("packet_count_mismatch")
        (
            expected_state,
            expected_selected,
            expected_result,
            expected_status,
        ) = self._project(normalized)
        if item["current_lane_state"] != expected_state:
            errors.append("current_lane_state_mismatch")
        if item["selected_packet_id"] != expected_selected:
            errors.append("selected_packet_id_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            relation_id=item["relation_id"],
            horizon_kind=item["horizon_kind"],
            topic_key=item["topic_key"],
            packets=normalized,
            packet_ids=item["packet_ids"],
            current_lane_state=item["current_lane_state"],
            selected_packet_id=item["selected_packet_id"],
            result_state=item["result_state"],
            status=item["status"],
        )
        if item["source_manifest_sha256"] != expected_hash:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            source_manifest_sha256=expected_hash,
            metadata=item["metadata"],
        )
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("evaluation_fingerprint_mismatch")
        return {
            "ok": not errors,
            "schema": SCHEMA,
            "evaluation_id": evaluation_id,
            "authority_laws": AUTHORITY_LAWS,
            "errors": errors,
        }
