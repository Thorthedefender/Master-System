"""CAP-247 RelationshipSystem-vs-title ontology deconflation.

The Sept. 13 Learning Thor ontology correction makes RelationshipSystem the
whole continuing relational container while formal partner title/configuration
remains a separate variable. This engine persists that separation without
letting either side manufacture, erase, or redefine the other.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable


SCHEMA = "MSC-RELATIONSHIP-SYSTEM-TITLE-ONTOLOGY-1.0"
ERROR = "MSC-RC-RELATIONSHIP-SYSTEM-TITLE-001"
PRIMARY_AUTHORITY_LAW = "AUTH-036"
AUTHORITY_LAWS = (
    "AUTH-024",
    "AUTH-025",
    "AUTH-027",
    "AUTH-032",
    "AUTH-034",
    "AUTH-036",
    "AUTH-038",
    "AUTH-039",
    "AUTH-040",
)
SOURCE_RULES = ("CO-038", "CO-074", "SP3-008", "SP3-009")
SYSTEM_STATES = (
    "CONTINUING",
    "ESTABLISHED",
    "NOT_ESTABLISHED",
    "UNKNOWN",
)
TITLE_STATES = (
    "ESTABLISHED",
    "UNESTABLISHED",
    "UNKNOWN",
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


class RelationshipSystemTitleOntologyEngine:
    """Persist explicit container/title state as two non-interchangeable axes."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS relationship_system_title_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    horizon_kind TEXT NOT NULL,
                    packet_ids_json TEXT NOT NULL,
                    packet_count INTEGER NOT NULL,
                    selected_packet_id TEXT,
                    relationship_system_state TEXT,
                    relationship_title_state TEXT,
                    relationship_title_value TEXT,
                    formal_configuration_json TEXT NOT NULL,
                    contradiction_present INTEGER NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_rel_relationship_system_title
                    ON relationship_system_title_evaluations(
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

    @classmethod
    def _normalize_state(
        cls,
        value: Any,
        *,
        field: str,
        allowed: tuple[str, ...],
    ) -> tuple[str, Any]:
        native = value
        state = cls._clean(value, 80).upper().replace(" ", "_")
        aliases = {
            "PRESENT": "ESTABLISHED",
            "ACTIVE": "CONTINUING" if field == "relationship_system_state" else "ESTABLISHED",
            "OFF": "NOT_ESTABLISHED" if field == "relationship_system_state" else "UNESTABLISHED",
            "NONE": "NOT_ESTABLISHED" if field == "relationship_system_state" else "UNESTABLISHED",
            "NO_TITLE": "UNESTABLISHED",
            "NOT_TITLED": "UNESTABLISHED",
            "NOT_ESTABLISHED": "UNESTABLISHED" if field == "relationship_title_state" else "NOT_ESTABLISHED",
        }
        state = aliases.get(state, state)
        if state not in allowed:
            raise ValueError(
                ERROR + f": {field} must be one of {', '.join(allowed)}"
            )
        return state, native

    @staticmethod
    def _normalize_time(value: Any) -> tuple[str, str]:
        native = str(value or "").strip()
        if not native:
            raise ValueError(ERROR + ": observed_at is required")
        parsed = native
        if parsed.endswith("Z"):
            parsed = parsed[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(parsed)
        except ValueError as exc:
            raise ValueError(ERROR + ": observed_at must be ISO-8601") from exc
        if dt.tzinfo is None:
            raise ValueError(ERROR + ": observed_at must include timezone")
        return native, dt.astimezone(timezone.utc).isoformat()

    @classmethod
    def _normalize_packet(cls, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": every relationship_status_packet must be an object")
        packet_id = cls._clean(raw.get("packet_id"), 300)
        source_ref = cls._clean(raw.get("source_ref"), 1000)
        source_tier = cls._clean(raw.get("source_tier"), 100)
        source_identity = cls._clean(raw.get("source_identity"), 500)
        if not all([packet_id, source_ref, source_tier, source_identity]):
            raise ValueError(
                ERROR
                + ": every packet requires packet_id, source_ref, source_tier, "
                + "and source_identity"
            )

        system_state, _ = cls._normalize_state(
            raw.get("relationship_system_state"),
            field="relationship_system_state",
            allowed=SYSTEM_STATES,
        )
        system_native = raw.get(
            "relationship_system_state_source_native",
            raw.get("relationship_system_state"),
        )
        title_state, _ = cls._normalize_state(
            raw.get("relationship_title_state"),
            field="relationship_title_state",
            allowed=TITLE_STATES,
        )
        title_native = raw.get(
            "relationship_title_state_source_native",
            raw.get("relationship_title_state"),
        )
        title_value = cls._clean(raw.get("relationship_title_value"), 300)
        formal_configuration = raw.get("formal_configuration") or {}
        if not isinstance(formal_configuration, dict):
            raise ValueError(ERROR + ": formal_configuration must be an object")
        observed_native, observed_utc = cls._normalize_time(raw.get("observed_at"))
        return {
            "packet_id": packet_id,
            "relationship_system_state": system_state,
            "relationship_system_state_source_native": system_native,
            "relationship_title_state": title_state,
            "relationship_title_state_source_native": title_native,
            "relationship_title_value": title_value or None,
            "formal_configuration": formal_configuration,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "observed_at": observed_native,
            "observed_at_utc": observed_utc,
        }

    @classmethod
    def _normalize_packets(
        cls,
        values: Iterable[Any] | None,
    ) -> list[dict[str, Any]]:
        if values is None:
            return []
        if isinstance(values, (str, bytes, dict)):
            raise ValueError(ERROR + ": relationship_status_packets must be an array")
        packets = [cls._normalize_packet(value) for value in values]
        ids = [packet["packet_id"] for packet in packets]
        if len(ids) != len(set(ids)):
            raise ValueError(ERROR + ": packet_id values must be unique")
        return sorted(
            packets,
            key=lambda item: (item["observed_at_utc"], item["packet_id"]),
        )

    @staticmethod
    def _classify(
        packets: list[dict[str, Any]],
    ) -> tuple[
        str | None,
        str | None,
        str | None,
        dict[str, Any],
        bool,
        str,
        str,
        str | None,
    ]:
        if not packets:
            return (
                None,
                None,
                None,
                {},
                False,
                "UNKNOWN_NO_RELATIONSHIP_STATUS_PACKET",
                "UNKNOWN_NO_DATA",
                None,
            )

        selected = packets[-1]
        system_state = selected["relationship_system_state"]
        title_state = selected["relationship_title_state"]
        title_value = selected["relationship_title_value"]
        formal_configuration = selected["formal_configuration"]
        contradiction = (
            system_state == "NOT_ESTABLISHED"
            and title_state == "ESTABLISHED"
        )
        if contradiction:
            result_state = "RELATIONSHIP_SYSTEM_TITLE_CONTRADICTION_PRESERVED"
            status = "CONTRADICTION_PRESERVED"
        elif system_state == "UNKNOWN" or title_state == "UNKNOWN":
            result_state = "RELATIONSHIP_SYSTEM_TITLE_PARTIAL_UNKNOWN"
            status = "UNKNOWN_PARTIAL_DATA"
        else:
            result_state = "RELATIONSHIP_SYSTEM_TITLE_DECONFLATED"
            status = "ONTOLOGY_RESOLVED"

        return (
            system_state,
            title_state,
            title_value,
            formal_configuration,
            contradiction,
            result_state,
            status,
            selected["packet_id"],
        )

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-247",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "Daily Growth Tracker 2026-09-13",
            "source_packet": "relationship wording/status",
            "source_semantic": "relationship container + formal configuration",
            "work_type": "STATE MODEL",
            "owner": "Relationship State/Ontology",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "source_rules": list(SOURCE_RULES),
            "relationship_system_definition": "whole continuing dyadic relational container",
            "formal_partner_title_configuration_is_separate_variable": True,
            "relationship_defaults_to_container_unless_formal_status_context_says_otherwise": True,
            "formal_title_language_requires_supporting_evidence": True,
            "correction_lineage_relationship_not_title_persists": True,
            "partner_shaped_behavior_can_exist_while_formal_status_unselected": True,
            "relationship_system_state_is_relationship_title": False,
            "relationship_title_state_is_relationship_system": False,
            "title_absence_means_relationship_system_absence": False,
            "relationship_system_presence_creates_title": False,
            "formal_title_creates_relationship_system": False,
            "relationship_enactment_creates_title": False,
            "behavioral_selection_creates_title": False,
            "formal_selection_creates_title": False,
            "title_creates_formal_selection": False,
            "title_creates_enactment": False,
            "title_creates_consent": False,
            "contradiction_is_preserved_not_auto_repaired": True,
            "downstream_presentation_can_redefine_result": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_mutates_relationship_title": False,
            "evaluation_mutates_behavioral_selection": False,
            "evaluation_mutates_formal_selection": False,
            "evaluation_mutates_enactment": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_calibration": False,
            "historical_state_can_self_promote_current": False,
            "selected_packet_frozen_in_receipt": True,
            "later_packet_creates_new_receipt": True,
            "cap_147_formal_selection_hold_implemented_here": False,
            "cap_257_boundary_respect_continuity_implemented_here": False,
        }

    @staticmethod
    def _source_hash(
        *,
        relation_id: str,
        horizon_kind: str,
        packets: list[dict[str, Any]],
        packet_ids: list[str],
        selected_packet_id: str | None,
        relationship_system_state: str | None,
        relationship_title_state: str | None,
        relationship_title_value: str | None,
        formal_configuration: dict[str, Any],
        contradiction_present: bool,
        result_state: str,
        status: str,
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "horizon_kind": horizon_kind,
            "packets": packets,
            "packet_ids": packet_ids,
            "selected_packet_id": selected_packet_id,
            "relationship_system_state": relationship_system_state,
            "relationship_title_state": relationship_title_state,
            "relationship_title_value": relationship_title_value,
            "formal_configuration": formal_configuration,
            "contradiction_present": contradiction_present,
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
        item["formal_configuration"] = json.loads(
            item.pop("formal_configuration_json")
        )
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["contradiction_present"] = bool(item["contradiction_present"])
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Relationship State/Ontology"
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        horizon_kind: str,
        relationship_status_packets: Iterable[Any] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        horizon = self._normalize_horizon(horizon_kind)
        packets = self._normalize_packets(relationship_status_packets)
        packet_ids = [packet["packet_id"] for packet in packets]
        (
            system_state,
            title_state,
            title_value,
            formal_configuration,
            contradiction,
            result_state,
            status,
            selected_packet_id,
        ) = self._classify(packets)
        metadata = self._metadata()
        source_hash = self._source_hash(
            relation_id=relation_id,
            horizon_kind=horizon,
            packets=packets,
            packet_ids=packet_ids,
            selected_packet_id=selected_packet_id,
            relationship_system_state=system_state,
            relationship_title_state=title_state,
            relationship_title_value=title_value,
            formal_configuration=formal_configuration,
            contradiction_present=contradiction,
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
                SELECT * FROM relationship_system_title_evaluations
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

        evaluation_id = "rel-system-title-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO relationship_system_title_evaluations(
                    evaluation_id,relation_id,horizon_kind,packet_ids_json,
                    packet_count,selected_packet_id,relationship_system_state,
                    relationship_title_state,relationship_title_value,
                    formal_configuration_json,contradiction_present,result_state,
                    status,source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    horizon,
                    _json(packet_ids),
                    len(packets),
                    selected_packet_id,
                    system_state,
                    title_state,
                    title_value,
                    _json(formal_configuration),
                    int(contradiction),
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
                SELECT * FROM relationship_system_title_evaluations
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
        relationship_system_state: str | None = None,
        relationship_title_state: str | None = None,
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
        if relationship_system_state:
            state, _ = self._normalize_state(
                relationship_system_state,
                field="relationship_system_state",
                allowed=SYSTEM_STATES,
            )
            where += " AND relationship_system_state=?"
            params.append(state)
        if relationship_title_state:
            state, _ = self._normalize_state(
                relationship_title_state,
                field="relationship_title_state",
                allowed=TITLE_STATES,
            )
            where += " AND relationship_title_state=?"
            params.append(state)
        params.append(max(1, min(int(limit), 1000)))
        with self.store.connect() as con:
            rows = con.execute(
                f"""
                SELECT * FROM relationship_system_title_evaluations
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
                SELECT * FROM relationship_system_title_evaluations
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

        packet_ids = [packet["packet_id"] for packet in normalized]
        if item["packet_ids"] != packet_ids:
            errors.append("packet_ids_manifest_mismatch")
        if int(item["packet_count"]) != len(normalized):
            errors.append("packet_count_mismatch")

        (
            expected_system,
            expected_title,
            expected_title_value,
            expected_configuration,
            expected_contradiction,
            expected_result,
            expected_status,
            expected_selected,
        ) = self._classify(normalized)
        if item["selected_packet_id"] != expected_selected:
            errors.append("selected_packet_id_mismatch")
        if item["relationship_system_state"] != expected_system:
            errors.append("relationship_system_state_mismatch")
        if item["relationship_title_state"] != expected_title:
            errors.append("relationship_title_state_mismatch")
        if item["relationship_title_value"] != expected_title_value:
            errors.append("relationship_title_value_mismatch")
        if item["formal_configuration"] != expected_configuration:
            errors.append("formal_configuration_mismatch")
        if item["contradiction_present"] != expected_contradiction:
            errors.append("contradiction_present_mismatch")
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
            selected_packet_id=item["selected_packet_id"],
            relationship_system_state=item["relationship_system_state"],
            relationship_title_state=item["relationship_title_state"],
            relationship_title_value=item["relationship_title_value"],
            formal_configuration=item["formal_configuration"],
            contradiction_present=item["contradiction_present"],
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
