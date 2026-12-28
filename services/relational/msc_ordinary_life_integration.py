"""Ordinary-life integration tracking for Learning Thor reconciliation.

CAP-141 / CO-031: work, money, health, family, home-life, and schedule
continuity can strengthen relationship integration without romance inflation.
The engine records source-bounded integration eligibility only; it does not
manufacture romantic escalation, numeric wall movement, formal selection,
enactment, or consent.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable


SCHEMA = "MSC-ORDINARY-LIFE-INTEGRATION-1.0"
ERROR = "MSC-RC-ORDINARY-LIFE-INTEGRATION-001"
AUTHORITY_LAWS = ["AUTH-006", "AUTH-007", "AUTH-024", "AUTH-025", "AUTH-035", "AUTH-038", "AUTH-039", "AUTH-040"]
ALLOWED_DOMAINS = {"work", "money", "health", "family", "home", "schedule"}
DOMAIN_ALIASES = {
    "home-life": "home",
    "home_life": "home",
    "schedules": "schedule",
}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class OrdinaryLifeIntegrationEngine:
    """Persist ordinary-life continuity receipts without romance inflation."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS ordinary_life_integration_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    packet_ids_json TEXT NOT NULL,
                    domain_keys_json TEXT NOT NULL,
                    packet_count INTEGER NOT NULL,
                    continuity_packet_count INTEGER NOT NULL,
                    integration_evidence_eligible INTEGER NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_rel_ordinary_life_integration
                    ON ordinary_life_integration_evaluations(
                        relation_id,horizon_kind,created_at DESC
                    );
                """
            )

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-141",
            "source_contract_class": "REPEATED-BEHAVIOR",
            "source_cluster": "C04/EOD artifacts",
            "source_rules": ["CO-031"],
            "work_type": "STATE MODEL",
            "owner": "Relationship State/IntegrationModel",
            "authority_laws": AUTHORITY_LAWS,
            "ordinary_life_domains": sorted(ALLOWED_DOMAINS),
            "continuity_may_strengthen_integration": True,
            "continuity_strengthens_romance_automatically": False,
            "integration_evidence_is_numeric_wall_delta": False,
            "integration_evidence_moves_r_or_s_automatically": False,
            "integration_evidence_is_behavioral_selection": False,
            "integration_evidence_is_formal_selection": False,
            "integration_evidence_is_enactment": False,
            "integration_evidence_is_consent": False,
            "missing_continuity_is_negative_relationship_evidence": False,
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
            "cap_142_targeted_family_child_bridge_implemented_here": False,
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
            if normalized in {"NO", "FALSE", "NOT_OBSERVED", "ABSENT", "NOT_CONTINUING", "0"}:
                return False, value
        raise ValueError(ERROR + f": {field} requires an explicit boolean-like value")

    @classmethod
    def _normalize_domain(cls, value: Any) -> tuple[str, Any]:
        source_native = value
        domain = cls._clean(value, 100).lower()
        domain = DOMAIN_ALIASES.get(domain, domain)
        if domain not in ALLOWED_DOMAINS:
            raise ValueError(
                ERROR
                + ": domain_key must be one of "
                + ",".join(sorted(ALLOWED_DOMAINS))
            )
        return domain, source_native

    @classmethod
    def _normalize_packet(cls, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ValueError(ERROR + ": each ordinary_life_packet must be an object")
        packet_id = cls._clean(value.get("packet_id"), 300)
        source_ref = cls._clean(value.get("source_ref"), 1000)
        source_tier = cls._clean(value.get("source_tier"), 100)
        source_identity = cls._clean(value.get("source_identity"), 500)
        observed_at = cls._clean(value.get("observed_at"), 100)
        if not all([packet_id, source_ref, source_tier, source_identity, observed_at]):
            raise ValueError(
                ERROR
                + ": each packet requires packet_id, source_ref, source_tier, "
                + "source_identity, and observed_at"
            )
        domain, domain_native = cls._normalize_domain(value.get("domain_key"))
        continuity, continuity_native = cls._explicit_bool(
            value.get("continuity_observed"),
            "continuity_observed",
        )
        return {
            "packet_id": packet_id,
            "domain_key": domain,
            "domain_key_source_native": domain_native,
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
            raise ValueError(ERROR + ": ordinary_life_packets must be a non-empty array")
        packets = [cls._normalize_packet(value) for value in values]
        if not packets:
            raise ValueError(ERROR + ": ordinary_life_packets must be a non-empty array")
        ids = [packet["packet_id"] for packet in packets]
        if len(ids) != len(set(ids)):
            raise ValueError(ERROR + ": packet_id values must be unique")
        return sorted(packets, key=lambda item: item["packet_id"])

    @staticmethod
    def _classify(
        packets: list[dict[str, Any]],
    ) -> tuple[bool, int, str, str]:
        continuity_count = sum(
            1 for packet in packets if packet["continuity_observed"]
        )
        if continuity_count:
            return (
                True,
                continuity_count,
                "ORDINARY_LIFE_CONTINUITY_INTEGRATION_EVIDENCE",
                "STATE_RESOLVED",
            )
        return (
            False,
            0,
            "ORDINARY_LIFE_PACKET_NO_CONTINUITY_SIGNAL",
            "STATE_RESOLVED",
        )

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        horizon_kind: str,
        packets: list[dict[str, Any]],
        packet_ids: list[str],
        domain_keys: list[str],
        packet_count: int,
        continuity_packet_count: int,
        integration_evidence_eligible: bool,
        result_state: str,
        status: str,
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "horizon_kind": horizon_kind,
            "packets": packets,
            "packet_ids": packet_ids,
            "domain_keys": domain_keys,
            "packet_count": packet_count,
            "continuity_packet_count": continuity_packet_count,
            "integration_evidence_eligible": integration_evidence_eligible,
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
        item["domain_keys"] = json.loads(item.pop("domain_keys_json"))
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["integration_evidence_eligible"] = bool(
            item["integration_evidence_eligible"]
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
        ordinary_life_packets: Iterable[Any] | None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        horizon = self._normalize_horizon(horizon_kind)
        packets = self._normalize_packets(ordinary_life_packets)
        packet_ids = [packet["packet_id"] for packet in packets]
        domain_keys = sorted({packet["domain_key"] for packet in packets})
        packet_count = len(packets)
        (
            eligible,
            continuity_count,
            result_state,
            status,
        ) = self._classify(packets)
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            horizon_kind=horizon,
            packets=packets,
            packet_ids=packet_ids,
            domain_keys=domain_keys,
            packet_count=packet_count,
            continuity_packet_count=continuity_count,
            integration_evidence_eligible=eligible,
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
                SELECT * FROM ordinary_life_integration_evaluations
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

        evaluation_id = "rel-ordinary-life-integration-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO ordinary_life_integration_evaluations(
                    evaluation_id,relation_id,horizon_kind,packet_ids_json,
                    domain_keys_json,packet_count,continuity_packet_count,
                    integration_evidence_eligible,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    horizon,
                    _json(packet_ids),
                    _json(domain_keys),
                    packet_count,
                    continuity_count,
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
                SELECT * FROM ordinary_life_integration_evaluations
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
        domain_key: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        rows: list[Any]
        with self.store.connect() as con:
            params: list[Any] = [relation_id]
            where = "relation_id=?"
            if horizon_kind:
                where += " AND horizon_kind=?"
                params.append(self._normalize_horizon(horizon_kind))
            params.append(max(1, min(int(limit), 1000)))
            rows = con.execute(
                f"""
                SELECT * FROM ordinary_life_integration_evaluations
                WHERE {where}
                ORDER BY created_at DESC,evaluation_id DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
        items = [self._item(row) for row in rows]
        if domain_key:
            normalized, _ = self._normalize_domain(domain_key)
            items = [
                item for item in items
                if normalized in item["domain_keys"]
            ]
        return items

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM ordinary_life_integration_evaluations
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
        domain_keys = sorted({packet.get("domain_key") for packet in packets})
        if item["packet_ids"] != packet_ids:
            errors.append("packet_ids_manifest_mismatch")
        if item["domain_keys"] != domain_keys:
            errors.append("domain_keys_manifest_mismatch")
        if int(item["packet_count"]) != len(packets):
            errors.append("packet_count_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        (
            expected_eligible,
            expected_continuity_count,
            expected_result,
            expected_status,
        ) = self._classify(packets)
        if int(item["continuity_packet_count"]) != expected_continuity_count:
            errors.append("continuity_packet_count_mismatch")
        if item["integration_evidence_eligible"] != expected_eligible:
            errors.append("integration_evidence_eligible_mismatch")
        if item["result_state"] != expected_result:
            errors.append("result_state_mismatch")
        if item["status"] != expected_status:
            errors.append("status_mismatch")

        expected_hash = self._source_hash(
            relation_id=item["relation_id"],
            horizon_kind=item["horizon_kind"],
            packets=packets,
            packet_ids=item["packet_ids"],
            domain_keys=item["domain_keys"],
            packet_count=int(item["packet_count"]),
            continuity_packet_count=int(item["continuity_packet_count"]),
            integration_evidence_eligible=item["integration_evidence_eligible"],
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
