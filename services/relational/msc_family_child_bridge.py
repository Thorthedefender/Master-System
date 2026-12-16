"""Family/child bridge tracking for Learning Thor reconciliation.

CAP-142: family/child references can contribute a targeted response/continuity
bridge inside Relationship State / Integration Model. The bridge remains a
source-bounded continuity signal. It does not turn a family member or child
into a telemetry device and does not manufacture romance, partner title,
parental role, FormalSelection, enactment, consent, or numeric wall movement.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable


SCHEMA = "MSC-FAMILY-CHILD-BRIDGE-1.0"
ERROR = "MSC-RC-FAMILY-CHILD-BRIDGE-001"
AUTHORITY_LAWS = [
    "AUTH-006",
    "AUTH-007",
    "AUTH-024",
    "AUTH-025",
    "AUTH-027",
    "AUTH-035",
    "AUTH-036",
    "AUTH-038",
    "AUTH-039",
    "AUTH-040",
]
SOURCE_RULES = ["CO-031", "CO-034"]
REFERENCE_KINDS = {"family", "child"}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class FamilyChildBridgeEngine:
    """Persist explicit targeted-response/continuity family-child bridge receipts."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS family_child_bridge_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    packet_ids_json TEXT NOT NULL,
                    reference_kinds_json TEXT NOT NULL,
                    packet_count INTEGER NOT NULL,
                    targeted_response_count INTEGER NOT NULL,
                    continuity_count INTEGER NOT NULL,
                    bridge_packet_count INTEGER NOT NULL,
                    bridge_evidence_eligible INTEGER NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_rel_family_child_bridge
                    ON family_child_bridge_evaluations(
                        relation_id,horizon_kind,created_at DESC
                    );
                """
            )

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-142",
            "source_contract_class": "REPEATED-BEHAVIOR",
            "source_evidence": "Master Wall EOD 2026-09-23",
            "source_packet": "family/child reference",
            "source_semantic": "targeted response/continuity",
            "source_rules": SOURCE_RULES,
            "work_type": "STATE MODEL",
            "owner": "Relationship State/IntegrationModel",
            "authority_laws": AUTHORITY_LAWS,
            "family_child_reference_can_support_bridge_tracking": True,
            "targeted_response_and_continuity_required_for_bridge_credit": True,
            "targeted_response_without_continuity_is_bridge_credit": False,
            "continuity_without_targeted_response_is_bridge_credit": False,
            "missing_targeted_response_is_negative_relationship_evidence": False,
            "missing_continuity_is_negative_relationship_evidence": False,
            "third_party_is_telemetry_device": False,
            "third_party_hidden_state_inferred": False,
            "bridge_signal_inflates_romance_automatically": False,
            "bridge_signal_is_partner_title": False,
            "bridge_signal_is_parental_or_coparenting_role": False,
            "bridge_signal_is_numeric_wall_delta": False,
            "bridge_signal_moves_r_or_s_automatically": False,
            "bridge_signal_is_behavioral_selection": False,
            "bridge_signal_is_formal_selection": False,
            "bridge_signal_is_enactment": False,
            "bridge_signal_is_consent": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_r_wall": False,
            "evaluation_mutates_s_wall": False,
            "evaluation_mutates_behavioral_selection": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "historical_signal_can_self_promote_current": False,
            "selected_packets_frozen_in_receipt": True,
            "later_packets_create_new_receipt": True,
            "cap_143_topic_lane_state_implemented_here": False,
            "cap_146_external_social_circle_integration_implemented_here": False,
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
    def _explicit_bool(value: Any, field: str) -> tuple[bool, Any]:
        if isinstance(value, bool):
            return value, value
        if isinstance(value, int) and value in {0, 1}:
            return bool(value), value
        if isinstance(value, str):
            normalized = value.strip().upper()
            if normalized in {"YES", "TRUE", "OBSERVED", "PRESENT", "CONTINUING", "1"}:
                return True, value
            if normalized in {
                "NO",
                "FALSE",
                "NOT_OBSERVED",
                "ABSENT",
                "NOT_CONTINUING",
                "0",
            }:
                return False, value
        raise ValueError(ERROR + f": {field} requires an explicit boolean-like value")

    @classmethod
    def _normalize_reference_kind(cls, value: Any) -> tuple[str, Any]:
        source_native = value
        kind = cls._clean(value, 100).lower()
        if kind not in REFERENCE_KINDS:
            raise ValueError(ERROR + ": reference_kind must be family or child")
        return kind, source_native

    @classmethod
    def _normalize_packet(cls, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ValueError(ERROR + ": each bridge_packet must be an object")
        packet_id = cls._clean(value.get("packet_id"), 300)
        reference_key = cls._clean(value.get("reference_key"), 300)
        source_ref = cls._clean(value.get("source_ref"), 1000)
        source_tier = cls._clean(value.get("source_tier"), 100)
        source_identity = cls._clean(value.get("source_identity"), 500)
        observed_at = cls._clean(value.get("observed_at"), 100)
        if not all(
            [
                packet_id,
                reference_key,
                source_ref,
                source_tier,
                source_identity,
                observed_at,
            ]
        ):
            raise ValueError(
                ERROR
                + ": each packet requires packet_id, reference_key, source_ref, "
                + "source_tier, source_identity, and observed_at"
            )
        reference_kind, reference_kind_native = cls._normalize_reference_kind(
            value.get("reference_kind")
        )
        targeted, targeted_native = cls._explicit_bool(
            value.get("targeted_response_observed"),
            "targeted_response_observed",
        )
        continuity, continuity_native = cls._explicit_bool(
            value.get("continuity_observed"),
            "continuity_observed",
        )
        return {
            "packet_id": packet_id,
            "reference_key": reference_key,
            "reference_kind": reference_kind,
            "reference_kind_source_native": reference_kind_native,
            "targeted_response_observed": targeted,
            "targeted_response_observed_source_native": targeted_native,
            "continuity_observed": continuity,
            "continuity_observed_source_native": continuity_native,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "observed_at": observed_at,
        }

    @classmethod
    def _normalize_packets(
        cls,
        values: Iterable[Any] | None,
    ) -> list[dict[str, Any]]:
        if values is None or isinstance(values, (str, bytes, dict)):
            raise ValueError(ERROR + ": bridge_packets must be a non-empty array")
        packets = [cls._normalize_packet(value) for value in values]
        if not packets:
            raise ValueError(ERROR + ": bridge_packets must be a non-empty array")
        ids = [packet["packet_id"] for packet in packets]
        if len(ids) != len(set(ids)):
            raise ValueError(ERROR + ": packet_id values must be unique")
        return sorted(packets, key=lambda item: item["packet_id"])

    @staticmethod
    def _classify(
        packets: list[dict[str, Any]],
    ) -> tuple[bool, int, int, int, str, str]:
        targeted_count = sum(
            1 for packet in packets if packet["targeted_response_observed"]
        )
        continuity_count = sum(
            1 for packet in packets if packet["continuity_observed"]
        )
        bridge_count = sum(
            1
            for packet in packets
            if packet["targeted_response_observed"]
            and packet["continuity_observed"]
        )
        if bridge_count:
            return (
                True,
                targeted_count,
                continuity_count,
                bridge_count,
                "FAMILY_CHILD_TARGETED_CONTINUITY_BRIDGE_EVIDENCE",
                "STATE_RESOLVED",
            )
        if targeted_count:
            return (
                False,
                targeted_count,
                continuity_count,
                0,
                "FAMILY_CHILD_TARGETED_RESPONSE_WITHOUT_CONTINUITY",
                "STATE_RESOLVED",
            )
        if continuity_count:
            return (
                False,
                0,
                continuity_count,
                0,
                "FAMILY_CHILD_CONTINUITY_WITHOUT_TARGETED_RESPONSE",
                "STATE_RESOLVED",
            )
        return (
            False,
            0,
            0,
            0,
            "FAMILY_CHILD_REFERENCE_NO_BRIDGE_SIGNAL",
            "STATE_RESOLVED",
        )

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        horizon_kind: str,
        packets: list[dict[str, Any]],
        packet_ids: list[str],
        reference_kinds: list[str],
        packet_count: int,
        targeted_response_count: int,
        continuity_count: int,
        bridge_packet_count: int,
        bridge_evidence_eligible: bool,
        result_state: str,
        status: str,
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "horizon_kind": horizon_kind,
            "packets": packets,
            "packet_ids": packet_ids,
            "reference_kinds": reference_kinds,
            "packet_count": packet_count,
            "targeted_response_count": targeted_response_count,
            "continuity_count": continuity_count,
            "bridge_packet_count": bridge_packet_count,
            "bridge_evidence_eligible": bridge_evidence_eligible,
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
        item["reference_kinds"] = json.loads(item.pop("reference_kinds_json"))
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["bridge_evidence_eligible"] = bool(item["bridge_evidence_eligible"])
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Relationship State/IntegrationModel"
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        horizon_kind: str,
        bridge_packets: Iterable[Any] | None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        horizon = self._normalize_horizon(horizon_kind)
        packets = self._normalize_packets(bridge_packets)
        packet_ids = [packet["packet_id"] for packet in packets]
        reference_kinds = sorted({packet["reference_kind"] for packet in packets})
        packet_count = len(packets)
        (
            eligible,
            targeted_count,
            continuity_count,
            bridge_count,
            result_state,
            status,
        ) = self._classify(packets)
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            horizon_kind=horizon,
            packets=packets,
            packet_ids=packet_ids,
            reference_kinds=reference_kinds,
            packet_count=packet_count,
            targeted_response_count=targeted_count,
            continuity_count=continuity_count,
            bridge_packet_count=bridge_count,
            bridge_evidence_eligible=eligible,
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
                SELECT * FROM family_child_bridge_evaluations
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

        evaluation_id = "rel-family-child-bridge-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO family_child_bridge_evaluations(
                    evaluation_id,relation_id,horizon_kind,packet_ids_json,
                    reference_kinds_json,packet_count,targeted_response_count,
                    continuity_count,bridge_packet_count,bridge_evidence_eligible,
                    result_state,status,source_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    horizon,
                    _json(packet_ids),
                    _json(reference_kinds),
                    packet_count,
                    targeted_count,
                    continuity_count,
                    bridge_count,
                    int(eligible),
                    result_state,
                    status,
                    _json(packets),
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    _now(),
                ),
            )
            row = con.execute(
                """
                SELECT * FROM family_child_bridge_evaluations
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
        reference_kind: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        with self.store.connect() as con:
            params: list[Any] = [relation_id]
            where = "relation_id=?"
            if horizon_kind:
                where += " AND horizon_kind=?"
                params.append(self._normalize_horizon(horizon_kind))
            params.append(max(1, min(int(limit), 1000)))
            rows = con.execute(
                f"""
                SELECT * FROM family_child_bridge_evaluations
                WHERE {where}
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
        items = [self._item(row) for row in rows]
        if reference_kind:
            normalized, _ = self._normalize_reference_kind(reference_kind)
            items = [
                item for item in items
                if normalized in item["reference_kinds"]
            ]
        return items

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM family_child_bridge_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)
        item = self._item(row)
        errors: list[str] = []
        packets = item["source_manifest"]
        packet_ids = [packet.get("packet_id") for packet in packets]
        reference_kinds = sorted(
            {packet.get("reference_kind") for packet in packets}
        )
        if item["packet_ids"] != packet_ids:
            errors.append("packet_ids_manifest_mismatch")
        if item["reference_kinds"] != reference_kinds:
            errors.append("reference_kinds_manifest_mismatch")
        if int(item["packet_count"]) != len(packets):
            errors.append("packet_count_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        (
            expected_eligible,
            expected_targeted_count,
            expected_continuity_count,
            expected_bridge_count,
            expected_result,
            expected_status,
        ) = self._classify(packets)
        if int(item["targeted_response_count"]) != expected_targeted_count:
            errors.append("targeted_response_count_mismatch")
        if int(item["continuity_count"]) != expected_continuity_count:
            errors.append("continuity_count_mismatch")
        if int(item["bridge_packet_count"]) != expected_bridge_count:
            errors.append("bridge_packet_count_mismatch")
        if item["bridge_evidence_eligible"] != expected_eligible:
            errors.append("bridge_evidence_eligible_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")

        expected_hash = self._source_hash(
            relation_id=item["relation_id"],
            horizon_kind=item["horizon_kind"],
            packets=packets,
            packet_ids=item["packet_ids"],
            reference_kinds=item["reference_kinds"],
            packet_count=int(item["packet_count"]),
            targeted_response_count=int(item["targeted_response_count"]),
            continuity_count=int(item["continuity_count"]),
            bridge_packet_count=int(item["bridge_packet_count"]),
            bridge_evidence_eligible=item["bridge_evidence_eligible"],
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
