"""CAP-147 formal-selection hold under rich behavior.

The Learning Thor source rule is intentionally asymmetric: rich upper-band behavior
can coexist with no evidence-hard FormalSelection. This engine records that hold as
an immutable Relationship-State policy receipt. It never manufactures, clears, or
mutates FormalSelection itself.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable


SCHEMA = "MSC-FORMAL-SELECTION-HOLD-1.0"
ERROR = "MSC-RC-FORMAL-SELECTION-HOLD-001"
PRIMARY_AUTHORITY_LAW = "AUTH-040"
AUTHORITY_LAWS = (
    "AUTH-024",
    "AUTH-027",
    "AUTH-032",
    "AUTH-034",
    "AUTH-035",
    "AUTH-036",
    "AUTH-038",
    "AUTH-039",
    "AUTH-040",
)
EVIDENCE_HARD_AUTHORITIES = (
    "EXPLICIT",
    "EVIDENCE_HARD",
    "FORMAL_CLOSE",
    "MIGRATION_FROZEN",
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


class FormalSelectionHoldEngine:
    """Persist source-bounded hold decisions without mutating formal state."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS formal_selection_hold_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    packet_ids_json TEXT NOT NULL,
                    packet_count INTEGER NOT NULL,
                    rich_behavior_count INTEGER NOT NULL,
                    formal_selection_evidence_count INTEGER NOT NULL,
                    hold_active INTEGER NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_rel_formal_selection_hold
                    ON formal_selection_hold_evaluations(
                        relation_id,horizon_kind,created_at DESC
                    );
                """
            )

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
            if token in {"YES", "TRUE", "OBSERVED", "PRESENT", "ESTABLISHED", "1"}:
                return True, value
            if token in {
                "NO",
                "FALSE",
                "NOT_OBSERVED",
                "ABSENT",
                "NOT_ESTABLISHED",
                "0",
            }:
                return False, value
        raise ValueError(ERROR + f": {field} requires an explicit boolean-like value")

    @classmethod
    def _normalize_packet(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": every upper_band_packet must be an object")
        packet_id = cls._clean(raw.get("packet_id"), 300)
        source_ref = cls._clean(raw.get("source_ref"), 1000)
        source_tier = cls._clean(raw.get("source_tier"), 100)
        source_identity = cls._clean(raw.get("source_identity"), 500)
        observed_at = cls._clean(raw.get("observed_at"), 100)
        if not all([packet_id, source_ref, source_tier, source_identity, observed_at]):
            raise ValueError(
                ERROR
                + ": every packet requires packet_id, source_ref, source_tier, "
                + "source_identity, and observed_at"
            )

        rich_behavior, rich_native = cls._explicit_bool(
            raw.get("rich_behavior_observed"),
            "rich_behavior_observed",
        )
        formal_present, formal_native = cls._explicit_bool(
            raw.get("formal_selection_evidence_present"),
            "formal_selection_evidence_present",
        )
        authority = cls._clean(raw.get("formal_selection_authority"), 100).upper()
        observability = cls._clean(
            raw.get("formal_selection_observability"),
            100,
        ).upper()

        if formal_present:
            if authority not in EVIDENCE_HARD_AUTHORITIES:
                raise ValueError(
                    ERROR
                    + ": present FormalSelection evidence requires evidence-hard authority"
                )
            if observability != "KNOWN":
                raise ValueError(
                    ERROR
                    + ": present FormalSelection evidence requires KNOWN observability"
                )
        else:
            if authority and authority not in EVIDENCE_HARD_AUTHORITIES:
                raise ValueError(
                    ERROR + ": formal_selection_authority is not evidence-hard"
                )
            if observability and observability not in {
                "KNOWN",
                "OBSERVED",
                "SHADOW",
                "UNKNOWN",
                "MISSING",
            }:
                raise ValueError(
                    ERROR + ": invalid formal_selection_observability"
                )

        upper_band_context = raw.get("upper_band_context") or {}
        if not isinstance(upper_band_context, dict):
            raise ValueError(ERROR + ": upper_band_context must be an object")

        return {
            "packet_id": packet_id,
            "rich_behavior_observed": rich_behavior,
            "rich_behavior_observed_source_native": rich_native,
            "formal_selection_evidence_present": formal_present,
            "formal_selection_evidence_present_source_native": formal_native,
            "formal_selection_authority": authority or None,
            "formal_selection_observability": observability or None,
            "upper_band_context": upper_band_context,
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
            raise ValueError(ERROR + ": upper_band_packets must be an array")
        packets = [cls._normalize_packet(value) for value in values]
        ids = [packet["packet_id"] for packet in packets]
        if len(ids) != len(set(ids)):
            raise ValueError(ERROR + ": packet_id values must be unique")
        return sorted(packets, key=lambda item: item["packet_id"])

    @staticmethod
    def _classify(
        packets: list[dict[str, Any]],
    ) -> tuple[int, int, bool, str, str]:
        if not packets:
            return (
                0,
                0,
                False,
                "UNKNOWN_NO_UPPER_BAND_EVIDENCE",
                "UNKNOWN_NO_DATA",
            )
        rich_count = sum(1 for p in packets if p["rich_behavior_observed"])
        formal_count = sum(
            1 for p in packets if p["formal_selection_evidence_present"]
        )
        if formal_count:
            return (
                rich_count,
                formal_count,
                False,
                "FORMAL_SELECTION_HOLD_NOT_ACTIVE_EVIDENCE_HARD_PRESENT",
                "STATE_RESOLVED",
            )
        if rich_count:
            return (
                rich_count,
                0,
                True,
                "FORMAL_SELECTION_HELD_RICH_BEHAVIOR_WITHOUT_EVIDENCE_HARD_SELECTION",
                "STATE_RESOLVED",
            )
        return (
            0,
            0,
            False,
            "NO_RICH_BEHAVIOR_NO_FORMAL_SELECTION_HOLD_TRIGGER",
            "STATE_RESOLVED",
        )

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-147",
            "source_contract_class": "REPEATED-BEHAVIOR",
            "source_evidence": "Master Wall EOD 2026-09-22..26",
            "source_packet": "rich behavior lacking formal selection evidence",
            "source_semantic": "upper-band evidence",
            "work_type": "STATE MODEL",
            "owner": "Relationship State/Selection Policy",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "formal_selection_is_evidence_hard": True,
            "rich_behavior_can_coexist_with_no_formal_selection": True,
            "rich_behavior_promotes_formal_selection": False,
            "behavioral_selection_promotes_formal_selection": False,
            "willingness_promotes_formal_selection": False,
            "upper_band_magnitude_promotes_formal_selection": False,
            "reciprocity_promotes_formal_selection": False,
            "integration_promotes_formal_selection": False,
            "relationship_title_promotes_formal_selection": False,
            "enactment_promotes_formal_selection": False,
            "consent_promotes_formal_selection": False,
            "hold_is_negative_relationship_evidence": False,
            "hold_clears_existing_formal_selection": False,
            "formal_selection_evidence_requires_known_observability": True,
            "formal_selection_evidence_authorities": list(EVIDENCE_HARD_AUTHORITIES),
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
            "historical_hold_can_self_promote_current": False,
            "selected_packets_frozen_in_receipt": True,
            "later_packets_create_new_receipt": True,
            "cap_146_social_circle_integration_implemented_here": False,
            "cap_247_relationship_system_title_deconflation_implemented_here": False,
        }

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        horizon_kind: str,
        packets: list[dict[str, Any]],
        packet_ids: list[str],
        rich_behavior_count: int,
        formal_selection_evidence_count: int,
        hold_active: bool,
        result_state: str,
        status: str,
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "horizon_kind": horizon_kind,
            "packets": packets,
            "packet_ids": packet_ids,
            "rich_behavior_count": rich_behavior_count,
            "formal_selection_evidence_count": formal_selection_evidence_count,
            "hold_active": hold_active,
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
        item["hold_active"] = bool(item["hold_active"])
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Relationship State/Selection Policy"
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        horizon_kind: str,
        upper_band_packets: Iterable[Any] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        horizon = self._normalize_horizon(horizon_kind)
        packets = self._normalize_packets(upper_band_packets)
        packet_ids = [p["packet_id"] for p in packets]
        (
            rich_count,
            formal_count,
            hold_active,
            result_state,
            status,
        ) = self._classify(packets)
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            horizon_kind=horizon,
            packets=packets,
            packet_ids=packet_ids,
            rich_behavior_count=rich_count,
            formal_selection_evidence_count=formal_count,
            hold_active=hold_active,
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
                SELECT * FROM formal_selection_hold_evaluations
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

        evaluation_id = "rel-formal-selection-hold-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO formal_selection_hold_evaluations(
                    evaluation_id,relation_id,horizon_kind,packet_ids_json,
                    packet_count,rich_behavior_count,
                    formal_selection_evidence_count,hold_active,result_state,
                    status,source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    horizon,
                    _json(packet_ids),
                    len(packets),
                    rich_count,
                    formal_count,
                    int(hold_active),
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
                SELECT * FROM formal_selection_hold_evaluations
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
        hold_active: bool | None = None,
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
        if hold_active is not None:
            where += " AND hold_active=?"
            params.append(int(bool(hold_active)))
        params.append(max(1, min(int(limit), 1000)))
        with self.store.connect() as con:
            rows = con.execute(
                f"""
                SELECT * FROM formal_selection_hold_evaluations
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
                SELECT * FROM formal_selection_hold_evaluations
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
        if item["packet_ids"] != packet_ids:
            errors.append("packet_ids_manifest_mismatch")
        if int(item["packet_count"]) != len(normalized):
            errors.append("packet_count_mismatch")

        (
            expected_rich,
            expected_formal,
            expected_hold,
            expected_result,
            expected_status,
        ) = self._classify(normalized)
        if int(item["rich_behavior_count"]) != expected_rich:
            errors.append("rich_behavior_count_mismatch")
        if int(item["formal_selection_evidence_count"]) != expected_formal:
            errors.append("formal_selection_evidence_count_mismatch")
        if item["hold_active"] != expected_hold:
            errors.append("hold_active_mismatch")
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
            rich_behavior_count=int(item["rich_behavior_count"]),
            formal_selection_evidence_count=int(
                item["formal_selection_evidence_count"]
            ),
            hold_active=item["hold_active"],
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
            "authority_laws": list(AUTHORITY_LAWS),
            "errors": errors,
        }
