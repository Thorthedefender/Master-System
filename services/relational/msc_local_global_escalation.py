"""CAP-135 local vs global escalation analytics.

Recovered source law:
    AffLocalEscalation may be YES while RC_GlobalEscalation=0.

The purpose of this capability is to prevent local-lane escalation from being
overpromoted into a global wall move. Local lane and global wall escalation are
independent explicit inputs. This engine classifies their relationship without
mutating either source state or any downstream relationship authority.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-LOCAL-GLOBAL-ESCALATION-1.0"
ERROR = "MSC-RC-LOCAL-GLOBAL-ESCALATION-001"
PRIMARY_AUTHORITY_LAW = "AUTH-036"
AUTHORITY_LAWS = (
    "AUTH-020",
    "AUTH-023",
    "AUTH-024",
    "AUTH-025",
    "AUTH-026",
    "AUTH-027",
    "AUTH-028",
    "AUTH-030",
    "AUTH-032",
    "AUTH-034",
    "AUTH-035",
    "AUTH-036",
    "AUTH-038",
    "AUTH-039",
    "AUTH-040",
)


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class LocalGlobalEscalationEngine:
    """Classify explicit local-lane vs global-wall escalation state."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS local_global_escalation_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    local_lane_key TEXT NOT NULL,
                    global_wall_key TEXT NOT NULL,
                    local_lane_state_json TEXT NOT NULL,
                    global_wall_state_json TEXT NOT NULL,
                    local_escalation INTEGER NOT NULL,
                    global_escalation INTEGER NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_local_global_escalation
                    ON local_global_escalation_evaluations(
                        relation_id,horizon_kind,local_lane_key,global_wall_key,
                        created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-135",
            "source_contract_class": "REPEATED-BEHAVIOR",
            "source_evidence": "C04/C07",
            "source_packet": "local lane + global wall",
            "source_semantic": "local/global escalation split",
            "work_type": "ANALYTICS",
            "owner": "RelationshipState/EscalationPolicy",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "recovered_rule": (
                "AffLocalEscalation may be YES while RC_GlobalEscalation=0"
            ),
            "local_escalation_implies_global_escalation": False,
            "global_escalation_implies_local_lane_escalation": False,
            "local_lane_can_escalate_without_global_promotion": True,
            "local_nonproof_erases_global_wall": False,
            "one_high_class_action_implies_global_wall_move": False,
            "action_volume_implies_global_wall_move": False,
            "frontier_height_implies_global_wall_move": False,
            "positive_band_gap_implies_global_escalation": False,
            "behavioral_selection_implies_global_escalation": False,
            "formal_selection_implies_global_escalation": False,
            "enactment_implies_global_escalation": False,
            "consent_implies_global_escalation": False,
            "missing_local_or_global_interpreted_as_false": False,
            "historical_state_promoted_to_current": False,
            "evaluation_mutates_local_lane": False,
            "evaluation_mutates_global_wall": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_floor": False,
            "evaluation_mutates_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "transaction_155_high_state_settlement_implemented_here": False,
            "transaction_167_center_hold_implemented_here": False,
        }

    @classmethod
    def _explicit_bool(cls, value: Any, field: str) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, int) and not isinstance(value, bool):
            if value in (0, 1):
                return bool(value)
            raise ValueError(ERROR + ": " + field + " must be explicit YES/NO or 1/0")
        if isinstance(value, str):
            token = value.strip().upper()
            if token in {"YES", "TRUE", "1", "ESCALATED"}:
                return True
            if token in {"NO", "FALSE", "0", "NOT_ESCALATED", "HELD"}:
                return False
        raise ValueError(ERROR + ": " + field + " must be explicit YES/NO or 1/0")

    @classmethod
    def _normalize_state(cls, raw: Any, *, kind: str) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": " + kind + " state must be an object")
        key_name = "lane_key" if kind == "local_lane" else "wall_key"
        escalation_name = "local_escalation" if kind == "local_lane" else "global_escalation"
        key = cls._clean(raw.get(key_name), 160)
        source_ref = cls._clean(raw.get("source_ref"), 1200)
        source_tier = cls._clean(raw.get("source_tier"), 80)
        source_identity = cls._clean(raw.get("source_identity"), 300)
        observed_at = cls._clean(raw.get("observed_at"), 120)
        if not key:
            raise ValueError(ERROR + ": " + key_name + " is required")
        if escalation_name not in raw:
            raise ValueError(ERROR + ": " + escalation_name + " is required")
        if not all((source_ref, source_tier, source_identity)):
            raise ValueError(
                ERROR + ": source_ref, source_tier, and source_identity are required"
            )
        raw_value = raw.get(escalation_name)
        normalized = cls._explicit_bool(raw_value, escalation_name)
        item = {
            key_name: key,
            escalation_name: raw_value,
            "normalized_escalation": normalized,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "observed_at": observed_at or None,
            "metadata": (
                dict(raw.get("metadata"))
                if isinstance(raw.get("metadata"), dict)
                else {}
            ),
        }
        _json(item)
        return item

    @staticmethod
    def _result(local: bool, global_: bool) -> tuple[str, str]:
        if local and not global_:
            return "LOCAL_ESCALATION_WITHOUT_GLOBAL_PROMOTION", "STATE_RESOLVED"
        if local and global_:
            return "LOCAL_AND_GLOBAL_ESCALATION", "STATE_RESOLVED"
        if not local and global_:
            return "GLOBAL_ESCALATION_WITHOUT_LOCAL_LANE", "STATE_RESOLVED"
        return "NO_LOCAL_OR_GLOBAL_ESCALATION", "STATE_RESOLVED"

    @staticmethod
    def _source_hash(payload: dict[str, Any]) -> str:
        return hashlib.sha256(_json(payload).encode("utf-8")).hexdigest()

    @staticmethod
    def _fingerprint(source_manifest_sha256: str, metadata: dict[str, Any]) -> str:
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
        item["local_lane_state"] = json.loads(item.pop("local_lane_state_json"))
        item["global_wall_state"] = json.loads(item.pop("global_wall_state_json"))
        item["local_escalation"] = bool(item["local_escalation"])
        item["global_escalation"] = bool(item["global_escalation"])
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/EscalationPolicy"
        item["local_lane_mutated"] = False
        item["global_wall_mutated"] = False
        item["relationship_state_mutated"] = False
        item["selection_mutated"] = False
        item["enactment_mutated"] = False
        item["consent_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        horizon_kind: str,
        local_lane_state: dict[str, Any],
        global_wall_state: dict[str, Any],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        horizon_kind = self._clean(horizon_kind, 40).lower()
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        if horizon_kind not in {"current", "historical"}:
            raise ValueError(ERROR + ": horizon_kind must be current or historical")
        self.store.get_relation(relation_id)

        local = self._normalize_state(local_lane_state, kind="local_lane")
        global_ = self._normalize_state(global_wall_state, kind="global_wall")
        local_flag = bool(local["normalized_escalation"])
        global_flag = bool(global_["normalized_escalation"])
        result_state, status = self._result(local_flag, global_flag)
        source_manifest = {
            "relation_id": relation_id,
            "horizon_kind": horizon_kind,
            "local_lane_state": local,
            "global_wall_state": global_,
            "projection": {
                "semantic": "Local vs global escalation",
                "recovered_rule": (
                    "AffLocalEscalation may be YES while RC_GlobalEscalation=0"
                ),
                "local_lane_key": local["lane_key"],
                "global_wall_key": global_["wall_key"],
                "local_escalation": local_flag,
                "global_escalation": global_flag,
                "local_escalation_infers_global_escalation": False,
                "global_escalation_infers_local_escalation": False,
                "local_nonproof_erases_global_wall": False,
                "positive_band_gap_infers_global_escalation": False,
                "frontier_height_infers_global_escalation": False,
                "selection_infers_global_escalation": False,
                "enactment_infers_global_escalation": False,
                "consent_infers_global_escalation": False,
                "historical_state_promoted_to_current": False,
                "local_lane_rewritten": False,
                "global_wall_rewritten": False,
                "relationship_state_rewritten": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash(source_manifest)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM local_global_escalation_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._item(row)
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR + ": existing state readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "rel-local-global-escalation-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO local_global_escalation_evaluations(
                    evaluation_id,relation_id,horizon_kind,
                    local_lane_key,global_wall_key,
                    local_lane_state_json,global_wall_state_json,
                    local_escalation,global_escalation,
                    result_state,status,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    horizon_kind,
                    local["lane_key"],
                    global_["wall_key"],
                    _json(local),
                    _json(global_),
                    int(local_flag),
                    int(global_flag),
                    result_state,
                    status,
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
                SELECT * FROM local_global_escalation_evaluations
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
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM local_global_escalation_evaluations
                WHERE relation_id=?
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
        return [self._item(row) for row in rows]

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM local_global_escalation_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)
        item = self._item(row)
        errors: list[str] = []
        source = item["source_manifest"]
        if not isinstance(source, dict):
            source = {}
            errors.append("source_manifest_not_object")
        try:
            local = self._normalize_state(
                source.get("local_lane_state"),
                kind="local_lane",
            )
            global_ = self._normalize_state(
                source.get("global_wall_state"),
                kind="global_wall",
            )
        except ValueError:
            local = None
            global_ = None
            errors.append("source_state_normalization_failed")

        if local is not None and global_ is not None:
            local_flag = bool(local["normalized_escalation"])
            global_flag = bool(global_["normalized_escalation"])
            expected_result, expected_status = self._result(
                local_flag,
                global_flag,
            )
            if item["local_lane_state"] != local:
                errors.append("local_lane_state_mismatch")
            if item["global_wall_state"] != global_:
                errors.append("global_wall_state_mismatch")
            if item["local_lane_key"] != local["lane_key"]:
                errors.append("local_lane_key_mismatch")
            if item["global_wall_key"] != global_["wall_key"]:
                errors.append("global_wall_key_mismatch")
            if item["local_escalation"] != local_flag:
                errors.append("local_escalation_mismatch")
            if item["global_escalation"] != global_flag:
                errors.append("global_escalation_mismatch")
            if item["result_state"] != expected_result:
                errors.append("result_state_mismatch")
            if item["status"] != expected_status:
                errors.append("status_mismatch")
            expected_source = {
                "relation_id": item["relation_id"],
                "horizon_kind": item["horizon_kind"],
                "local_lane_state": local,
                "global_wall_state": global_,
                "projection": {
                    "semantic": "Local vs global escalation",
                    "recovered_rule": (
                        "AffLocalEscalation may be YES while RC_GlobalEscalation=0"
                    ),
                    "local_lane_key": local["lane_key"],
                    "global_wall_key": global_["wall_key"],
                    "local_escalation": local_flag,
                    "global_escalation": global_flag,
                    "local_escalation_infers_global_escalation": False,
                    "global_escalation_infers_local_escalation": False,
                    "local_nonproof_erases_global_wall": False,
                    "positive_band_gap_infers_global_escalation": False,
                    "frontier_height_infers_global_escalation": False,
                    "selection_infers_global_escalation": False,
                    "enactment_infers_global_escalation": False,
                    "consent_infers_global_escalation": False,
                    "historical_state_promoted_to_current": False,
                    "local_lane_rewritten": False,
                    "global_wall_rewritten": False,
                    "relationship_state_rewritten": False,
                },
            }
            if source != expected_source:
                errors.append("source_manifest_projection_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")
        expected_hash = self._source_hash(item["source_manifest"])
        if expected_hash != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            item["source_manifest_sha256"],
            item["metadata"],
        )
        if expected_fingerprint != item["evaluation_fingerprint"]:
            errors.append("evaluation_fingerprint_mismatch")
        return {
            "ok": not errors,
            "evaluation_id": evaluation_id,
            "schema": SCHEMA,
            "errors": errors,
            "source_manifest_sha256": item["source_manifest_sha256"],
            "evaluation_fingerprint": item["evaluation_fingerprint"],
            "local_lane_mutated": False,
            "global_wall_mutated": False,
            "relationship_state_mutated": False,
            "selection_mutated": False,
            "enactment_mutated": False,
            "consent_mutated": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "LocalGlobalEscalationEngine",
]
