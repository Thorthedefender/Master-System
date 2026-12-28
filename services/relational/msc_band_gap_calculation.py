"""CAP-134 R/S band-gap calculation.

Source formula:
    BandGap_i = PostTransitionFloor_i - PreTransitionCeiling_i

This is diagnostic analytics over explicitly supplied adjacent-band values. It
does not calibrate thresholds, move floors/centers, or mutate relationship,
selection, enactment, gate, consent, or calibration state.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any


SCHEMA = "MSC-BAND-GAP-CALCULATION-1.0"
ERROR = "MSC-RC-BAND-GAP-001"
PRIMARY_AUTHORITY_LAW = "AUTH-036"
AUTHORITY_LAWS = (
    "AUTH-023",
    "AUTH-024",
    "AUTH-025",
    "AUTH-026",
    "AUTH-027",
    "AUTH-032",
    "AUTH-034",
    "AUTH-036",
    "AUTH-038",
    "AUTH-039",
    "AUTH-040",
)
DOMAINS = ("R", "S")


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class BandGapCalculationEngine:
    """Apply the exact source band-gap subtraction to explicit adjacent bands."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS band_gap_calculations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    domain_key TEXT NOT NULL,
                    pre_band_key TEXT NOT NULL,
                    post_band_key TEXT NOT NULL,
                    pre_transition_ceiling_json TEXT NOT NULL,
                    post_transition_floor_json TEXT NOT NULL,
                    band_gap_json TEXT NOT NULL,
                    arithmetic_manifest_json TEXT NOT NULL,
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
                CREATE INDEX IF NOT EXISTS idx_band_gap_calculations
                    ON band_gap_calculations(
                        relation_id,domain_key,pre_band_key,post_band_key,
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
            "source_capability": "CAP-134",
            "source_contract_class": "EXPLICIT",
            "source_evidence": "R/S Wall Model",
            "source_packet": "wall update",
            "source_semantic": "adjacent band values",
            "work_type": "ANALYTICS",
            "owner": "RelationshipState/BandModel",
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "formula": "BandGap_i = PostTransitionFloor_i - PreTransitionCeiling_i",
            "known_adjacent_bands_required": True,
            "r_s_domains_only": True,
            "thresholds_calibrated_here": False,
            "floors_promoted_here": False,
            "centers_moved_here": False,
            "relationship_state_mutated": False,
            "formal_selection_mutated": False,
            "enactment_mutated": False,
            "gate_state_mutated": False,
            "consent_mutated": False,
            "calibration_mutated": False,
            "negative_gap_clamped_to_zero": False,
            "positive_gap_implies_escalation": False,
            "zero_gap_implies_no_relationship_change": False,
            "missing_value_interpreted_as_zero": False,
            "downstream_presentation_can_redefine_result": False,
            "transaction_154_local_vs_global_escalation_implemented_here": False,
            "transaction_155_high_state_settlement_implemented_here": False,
            "transaction_165_threshold_calibration_implemented_here": False,
        }

    @classmethod
    def _decimal(cls, value: Any, field: str) -> Decimal:
        if isinstance(value, bool) or value is None:
            raise ValueError(ERROR + ": " + field + " must be a finite number")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(ERROR + ": " + field + " must be a finite number")
        if not isinstance(value, (int, float, str, Decimal)):
            raise ValueError(ERROR + ": " + field + " must be a finite number")
        raw = str(value).strip()
        if not raw:
            raise ValueError(ERROR + ": " + field + " must be a finite number")
        try:
            out = Decimal(raw)
        except InvalidOperation as exc:
            raise ValueError(
                ERROR + ": " + field + " must be a finite number"
            ) from exc
        if not out.is_finite():
            raise ValueError(ERROR + ": " + field + " must be a finite number")
        return out

    @staticmethod
    def _canonical_decimal(value: Decimal) -> str:
        if value == value.to_integral():
            return str(value.quantize(Decimal("1")))
        text = format(value.normalize(), "f")
        return text.rstrip("0").rstrip(".") if "." in text else text

    @classmethod
    def _json_number(cls, value: Decimal) -> int | float:
        if value == value.to_integral():
            return int(value)
        return float(cls._canonical_decimal(value))

    @classmethod
    def _calculation(
        cls,
        *,
        pre_transition_ceiling: Any,
        post_transition_floor: Any,
    ) -> dict[str, Any]:
        pre = cls._decimal(pre_transition_ceiling, "pre_transition_ceiling")
        post = cls._decimal(post_transition_floor, "post_transition_floor")
        gap = post - pre
        return {
            "pre_decimal": cls._canonical_decimal(pre),
            "post_decimal": cls._canonical_decimal(post),
            "gap_decimal": cls._canonical_decimal(gap),
            "band_gap": cls._json_number(gap),
        }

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
        item["pre_transition_ceiling"] = json.loads(
            item.pop("pre_transition_ceiling_json")
        )
        item["post_transition_floor"] = json.loads(
            item.pop("post_transition_floor_json")
        )
        item["band_gap"] = json.loads(item.pop("band_gap_json"))
        item["arithmetic_manifest"] = json.loads(
            item.pop("arithmetic_manifest_json")
        )
        item["source_manifest"] = json.loads(item.pop("source_manifest_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "RelationshipState/BandModel"
        item["relationship_state_mutated"] = False
        item["calibration_mutated"] = False
        item["floor_mutated"] = False
        item["selection_mutated"] = False
        item["enactment_mutated"] = False
        item["consent_mutated"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        domain_key: str,
        pre_band_key: str,
        post_band_key: str,
        pre_transition_ceiling: Any,
        post_transition_floor: Any,
        adjacent: bool,
        source_ref: str,
        source_tier: str,
        source_identity: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        domain_key = self._clean(domain_key, 20).upper()
        pre_band_key = self._clean(pre_band_key, 160)
        post_band_key = self._clean(post_band_key, 160)
        source_ref = self._clean(source_ref, 1200)
        source_tier = self._clean(source_tier, 80)
        source_identity = self._clean(source_identity, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        if domain_key not in DOMAINS:
            raise ValueError(ERROR + ": domain_key must be R or S")
        if not pre_band_key or not post_band_key:
            raise ValueError(ERROR + ": pre_band_key and post_band_key are required")
        if pre_band_key == post_band_key:
            raise ValueError(ERROR + ": adjacent bands must be distinct")
        if adjacent is not True:
            raise ValueError(ERROR + ": known adjacent bands are required")
        if not all((source_ref, source_tier, source_identity)):
            raise ValueError(
                ERROR + ": source_ref, source_tier, and source_identity are required"
            )
        self.store.get_relation(relation_id)
        arithmetic = self._calculation(
            pre_transition_ceiling=pre_transition_ceiling,
            post_transition_floor=post_transition_floor,
        )
        source_manifest = {
            "formula": "BandGap_i = PostTransitionFloor_i - PreTransitionCeiling_i",
            "relation_id": relation_id,
            "domain_key": domain_key,
            "pre_band_key": pre_band_key,
            "post_band_key": post_band_key,
            "adjacent": True,
            "pre_transition_ceiling": pre_transition_ceiling,
            "post_transition_floor": post_transition_floor,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "arithmetic_manifest": {
                "operation": "subtract",
                "minuend": "post_transition_floor",
                "subtrahend": "pre_transition_ceiling",
                "pre_decimal": arithmetic["pre_decimal"],
                "post_decimal": arithmetic["post_decimal"],
                "gap_decimal": arithmetic["gap_decimal"],
                "negative_gap_clamped": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash(source_manifest)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM band_gap_calculations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if row is not None:
            item = self._item(row)
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(ERROR + ": existing state readback verification failed")
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "rel-band-gap-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO band_gap_calculations(
                    evaluation_id,relation_id,domain_key,pre_band_key,
                    post_band_key,pre_transition_ceiling_json,
                    post_transition_floor_json,band_gap_json,
                    arithmetic_manifest_json,result_state,status,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    domain_key,
                    pre_band_key,
                    post_band_key,
                    _json(pre_transition_ceiling),
                    _json(post_transition_floor),
                    _json(arithmetic["band_gap"]),
                    _json(source_manifest["arithmetic_manifest"]),
                    "BAND_GAP_RESOLVED",
                    "ANALYTICS_RESOLVED",
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    _now(),
                ),
            )
            row = con.execute(
                "SELECT * FROM band_gap_calculations WHERE evaluation_id=?",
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
                SELECT * FROM band_gap_calculations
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
                "SELECT * FROM band_gap_calculations WHERE evaluation_id=?",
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
            arithmetic = self._calculation(
                pre_transition_ceiling=item["pre_transition_ceiling"],
                post_transition_floor=item["post_transition_floor"],
            )
        except ValueError:
            arithmetic = None
            errors.append("persisted_numeric_input_invalid")
        if arithmetic is not None:
            expected_manifest = {
                "operation": "subtract",
                "minuend": "post_transition_floor",
                "subtrahend": "pre_transition_ceiling",
                "pre_decimal": arithmetic["pre_decimal"],
                "post_decimal": arithmetic["post_decimal"],
                "gap_decimal": arithmetic["gap_decimal"],
                "negative_gap_clamped": False,
            }
            if item["band_gap"] != arithmetic["band_gap"]:
                errors.append("band_gap_mismatch")
            if item["arithmetic_manifest"] != expected_manifest:
                errors.append("arithmetic_manifest_mismatch")
            expected_source = {
                "formula": "BandGap_i = PostTransitionFloor_i - PreTransitionCeiling_i",
                "relation_id": item["relation_id"],
                "domain_key": item["domain_key"],
                "pre_band_key": item["pre_band_key"],
                "post_band_key": item["post_band_key"],
                "adjacent": True,
                "pre_transition_ceiling": item["pre_transition_ceiling"],
                "post_transition_floor": item["post_transition_floor"],
                "source_ref": source.get("source_ref"),
                "source_tier": source.get("source_tier"),
                "source_identity": source.get("source_identity"),
                "arithmetic_manifest": expected_manifest,
            }
            if source != expected_source:
                errors.append("source_manifest_projection_mismatch")
        if item["result_state"] != "BAND_GAP_RESOLVED":
            errors.append("result_state_mismatch")
        if item["status"] != "ANALYTICS_RESOLVED":
            errors.append("status_mismatch")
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
            "relationship_state_mutated": False,
            "calibration_mutated": False,
            "floor_mutated": False,
            "selection_mutated": False,
            "enactment_mutated": False,
            "consent_mutated": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "DOMAINS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "BandGapCalculationEngine",
]
