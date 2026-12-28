"""External social-circle integration-by-identity tracking.

CAP-146 is source-bounded to Master Wall EOD 2026-09-26. The recovered
blocking fixture says "External/social-circle integration by identity: not
established." This engine therefore requires explicit social-context evidence
and explicit identity grounding before producing an established integration
receipt. Generic social/group presence is not enough.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable


SCHEMA = "MSC-EXTERNAL-SOCIAL-CIRCLE-INTEGRATION-1.0"
ERROR = "MSC-RC-EXTERNAL-SOCIAL-CIRCLE-INTEGRATION-001"
PRIMARY_AUTHORITY_LAW = "AUTH-006"
AUTHORITY_LAWS = [
    "AUTH-005",
    "AUTH-006",
    "AUTH-007",
    "AUTH-024",
    "AUTH-025",
    "AUTH-027",
    "AUTH-030",
    "AUTH-035",
    "AUTH-036",
    "AUTH-038",
    "AUTH-039",
    "AUTH-040",
]
SOURCE_RULES = ["CO-034"]


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ExternalSocialCircleIntegrationEngine:
    """Project identity-grounded external social-context integration receipts."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS external_social_circle_integration_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    packet_ids_json TEXT NOT NULL,
                    identity_keys_json TEXT NOT NULL,
                    packet_count INTEGER NOT NULL,
                    identity_grounded_count INTEGER NOT NULL,
                    social_context_count INTEGER NOT NULL,
                    established_packet_count INTEGER NOT NULL,
                    integration_by_identity_established INTEGER NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_rel_external_social_circle_integration
                    ON external_social_circle_integration_evaluations(
                        relation_id,horizon_kind,created_at DESC
                    );
                """
            )

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-146",
            "source_contract_class": "REPEATED-BEHAVIOR",
            "source_evidence": "Master Wall EOD 2026-09-26",
            "source_packet": "social-circle identity evidence",
            "source_semantic": "social-context packet",
            "source_rules": SOURCE_RULES,
            "work_type": "STATE MODEL",
            "owner": "Relationship State/IntegrationModel",
            "authority_laws": AUTHORITY_LAWS,
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "blocking_fixture": (
                "External/social-circle integration by identity: not established."
            ),
            "identity_grounding_required": True,
            "social_context_required": True,
            "generic_group_presence_is_identity_integration": False,
            "unresolved_identity_is_identity_integration": False,
            "identity_without_social_context_is_identity_integration": False,
            "social_context_without_identity_is_identity_integration": False,
            "not_established_is_negative_relationship_evidence": False,
            "third_party_is_telemetry_device": False,
            "third_party_hidden_state_inferred": False,
            "receive_or_nonreject_implies_reciprocity": False,
            "integration_signal_inflates_romance_automatically": False,
            "integration_signal_is_partner_title": False,
            "integration_signal_is_numeric_wall_delta": False,
            "integration_signal_moves_r_or_s_automatically": False,
            "integration_signal_is_behavioral_selection": False,
            "integration_signal_is_formal_selection": False,
            "integration_signal_is_enactment": False,
            "integration_signal_is_consent": False,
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
            "cap_147_formal_selection_hold_implemented_here": False,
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
        if isinstance(value, int) and not isinstance(value, bool) and value in {0, 1}:
            return bool(value), value
        if isinstance(value, str):
            token = value.strip().upper()
            if token in {"YES", "TRUE", "OBSERVED", "ESTABLISHED", "PRESENT", "1"}:
                return True, value
            if token in {
                "NO",
                "FALSE",
                "NOT_OBSERVED",
                "NOT_ESTABLISHED",
                "ABSENT",
                "0",
            }:
                return False, value
        raise ValueError(ERROR + f": {field} requires an explicit boolean-like value")

    @classmethod
    def _normalize_packet(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": every social_context_packet must be an object")
        packet_id = cls._clean(raw.get("packet_id"), 300)
        identity_key = cls._clean(raw.get("identity_key"), 300)
        source_ref = cls._clean(raw.get("source_ref"), 1000)
        source_tier = cls._clean(raw.get("source_tier"), 100)
        source_identity = cls._clean(raw.get("source_identity"), 500)
        observed_at = cls._clean(raw.get("observed_at"), 100)
        if not all(
            [packet_id, identity_key, source_ref, source_tier, source_identity, observed_at]
        ):
            raise ValueError(
                ERROR
                + ": every packet requires packet_id, identity_key, source_ref, "
                + "source_tier, source_identity, and observed_at"
            )
        identity_grounded, identity_native = cls._explicit_bool(
            raw.get("identity_grounded"),
            "identity_grounded",
        )
        social_context, social_native = cls._explicit_bool(
            raw.get("social_context_observed"),
            "social_context_observed",
        )
        if "identity_grounded_source_native" in raw:
            preserved_identity_native = raw.get("identity_grounded_source_native")
            preserved_identity, _ = cls._explicit_bool(
                preserved_identity_native,
                "identity_grounded_source_native",
            )
            if preserved_identity != identity_grounded:
                raise ValueError(
                    ERROR
                    + ": identity_grounded_source_native conflicts with identity_grounded"
                )
            identity_native = preserved_identity_native
        if "social_context_observed_source_native" in raw:
            preserved_social_native = raw.get("social_context_observed_source_native")
            preserved_social, _ = cls._explicit_bool(
                preserved_social_native,
                "social_context_observed_source_native",
            )
            if preserved_social != social_context:
                raise ValueError(
                    ERROR
                    + ": social_context_observed_source_native conflicts with social_context_observed"
                )
            social_native = preserved_social_native
        return {
            "packet_id": packet_id,
            "identity_key": identity_key,
            "identity_grounded": identity_grounded,
            "identity_grounded_source_native": identity_native,
            "social_context_observed": social_context,
            "social_context_observed_source_native": social_native,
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
        if values is None:
            return []
        if isinstance(values, (str, bytes, dict)):
            raise ValueError(ERROR + ": social_context_packets must be an array")
        packets = [cls._normalize_packet(value) for value in values]
        ids = [packet["packet_id"] for packet in packets]
        if len(ids) != len(set(ids)):
            raise ValueError(ERROR + ": packet_id values must be unique")
        return sorted(packets, key=lambda item: item["packet_id"])

    @staticmethod
    def _classify(
        packets: list[dict[str, Any]],
    ) -> tuple[bool, int, int, int, str, str]:
        if not packets:
            return (
                False,
                0,
                0,
                0,
                "UNKNOWN_NO_SOCIAL_CONTEXT_PACKET",
                "UNKNOWN_NO_DATA",
            )
        identity_count = sum(1 for p in packets if p["identity_grounded"])
        social_count = sum(1 for p in packets if p["social_context_observed"])
        established_count = sum(
            1
            for p in packets
            if p["identity_grounded"] and p["social_context_observed"]
        )
        if established_count:
            return (
                True,
                identity_count,
                social_count,
                established_count,
                "EXTERNAL_SOCIAL_CIRCLE_INTEGRATION_BY_IDENTITY_ESTABLISHED",
                "STATE_RESOLVED",
            )
        if social_count:
            return (
                False,
                identity_count,
                social_count,
                0,
                "SOCIAL_CONTEXT_WITHOUT_IDENTITY_NO_INTEGRATION",
                "STATE_RESOLVED",
            )
        if identity_count:
            return (
                False,
                identity_count,
                0,
                0,
                "IDENTITY_WITHOUT_SOCIAL_CONTEXT_NO_INTEGRATION",
                "STATE_RESOLVED",
            )
        return (
            False,
            0,
            0,
            0,
            "EXTERNAL_SOCIAL_CIRCLE_INTEGRATION_BY_IDENTITY_NOT_ESTABLISHED",
            "STATE_RESOLVED",
        )

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        horizon_kind: str,
        packets: list[dict[str, Any]],
        packet_ids: list[str],
        identity_keys: list[str],
        identity_grounded_count: int,
        social_context_count: int,
        established_packet_count: int,
        established: bool,
        result_state: str,
        status: str,
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "horizon_kind": horizon_kind,
            "packets": packets,
            "packet_ids": packet_ids,
            "identity_keys": identity_keys,
            "identity_grounded_count": identity_grounded_count,
            "social_context_count": social_context_count,
            "established_packet_count": established_packet_count,
            "integration_by_identity_established": established,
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
        item["identity_keys"] = json.loads(item.pop("identity_keys_json"))
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["integration_by_identity_established"] = bool(
            item["integration_by_identity_established"]
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Relationship State/IntegrationModel"
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        horizon_kind: str,
        social_context_packets: Iterable[Any] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        horizon = self._normalize_horizon(horizon_kind)
        packets = self._normalize_packets(social_context_packets)
        packet_ids = [p["packet_id"] for p in packets]
        identity_keys = sorted({p["identity_key"] for p in packets})
        (
            established,
            identity_count,
            social_count,
            established_count,
            result_state,
            status,
        ) = self._classify(packets)
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            horizon_kind=horizon,
            packets=packets,
            packet_ids=packet_ids,
            identity_keys=identity_keys,
            identity_grounded_count=identity_count,
            social_context_count=social_count,
            established_packet_count=established_count,
            established=established,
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
                SELECT * FROM external_social_circle_integration_evaluations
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

        evaluation_id = "rel-external-social-circle-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO external_social_circle_integration_evaluations(
                    evaluation_id,relation_id,horizon_kind,packet_ids_json,
                    identity_keys_json,packet_count,identity_grounded_count,
                    social_context_count,established_packet_count,
                    integration_by_identity_established,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    horizon,
                    _json(packet_ids),
                    _json(identity_keys),
                    len(packets),
                    identity_count,
                    social_count,
                    established_count,
                    int(established),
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
                SELECT * FROM external_social_circle_integration_evaluations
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
        identity_key: str | None = None,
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
        params.append(max(1, min(int(limit), 1000)))
        with self.store.connect() as con:
            rows = con.execute(
                f"""
                SELECT * FROM external_social_circle_integration_evaluations
                WHERE {where}
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
        items = [self._item(row) for row in rows]
        if identity_key:
            key = self._clean(identity_key, 300)
            items = [item for item in items if key in item["identity_keys"]]
        return items

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM external_social_circle_integration_evaluations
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
            normalized = self._normalize_packets(packets)
        except ValueError:
            normalized = []
            errors.append("source_packet_normalization_failed")
        if packets != normalized:
            errors.append("source_manifest_normalization_mismatch")
        packet_ids = [p["packet_id"] for p in normalized]
        identity_keys = sorted({p["identity_key"] for p in normalized})
        if item["packet_ids"] != packet_ids:
            errors.append("packet_ids_manifest_mismatch")
        if item["identity_keys"] != identity_keys:
            errors.append("identity_keys_manifest_mismatch")
        if int(item["packet_count"]) != len(normalized):
            errors.append("packet_count_mismatch")

        (
            expected_established,
            expected_identity_count,
            expected_social_count,
            expected_established_count,
            expected_result,
            expected_status,
        ) = self._classify(normalized)
        if int(item["identity_grounded_count"]) != expected_identity_count:
            errors.append("identity_grounded_count_mismatch")
        if int(item["social_context_count"]) != expected_social_count:
            errors.append("social_context_count_mismatch")
        if int(item["established_packet_count"]) != expected_established_count:
            errors.append("established_packet_count_mismatch")
        if item["integration_by_identity_established"] != expected_established:
            errors.append("integration_by_identity_established_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        expected_hash = self._source_hash(
            relation_id=item["relation_id"],
            horizon_kind=item["horizon_kind"],
            packets=normalized,
            packet_ids=item["packet_ids"],
            identity_keys=item["identity_keys"],
            identity_grounded_count=int(item["identity_grounded_count"]),
            social_context_count=int(item["social_context_count"]),
            established_packet_count=int(item["established_packet_count"]),
            established=item["integration_by_identity_established"],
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
