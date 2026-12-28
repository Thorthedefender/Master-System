"""CAP-133 R/S action-threshold calibration.

The recovered Learning Thor source defines thresholds as multidimensional,
mode-specific empirical reachability regions. Calibration is deliberately
partial: occurrence anchors can establish bounded regions, while unsupported
rungs remain unresolved rather than being numerically back-solved.

This engine writes an append-only calibration receipt only. It never rewrites
source evidence, wall state, gates, consent, semantic action-rung definitions,
or the promoted calibration profile/overlay.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-RS-THRESHOLD-CALIBRATION-1.0"
ERROR = "MSC-RC-RS-THRESHOLD-CALIBRATION-001"
PRIMARY_AUTHORITY_LAW = "AUTH-034"
AUTHORITY_LAWS = (
    "AUTH-009",
    "AUTH-024",
    "AUTH-027",
    "AUTH-032",
    "AUTH-034",
    "AUTH-038",
    "AUTH-039",
    "AUTH-040",
)
# VER-014 / GAP-009: audit-reported lineage, not a reconstructed definition.
_RS_CAL_V03_IDS = frozenset({"lt-rs-cal-0.3", "v0.3", "0.3"})


def rs_calibration_v03_source_gap() -> dict[str, Any]:
    """Return a fresh source-gap descriptor without creating calibration data."""
    return {
        "gap_id": "GAP-009",
        "audit_lineage_ref": "VER-014",
        "gap_status": "OPEN_RS_CAL_V03_SOURCE_LIMITATION",
        "audit_reported_recovered_versions": [
            "0.1", "0.2", "0.4", "0.5", "0.6", "0.7", "0.8"
        ],
        "missing_version": "0.3",
        "historical_existence_status": "UNKNOWN",
        "historical_promotion_status": "UNKNOWN",
        "definition_status": "UNKNOWN",
        "threshold_semantics_status": "UNKNOWN",
        "source_bytes_verified": False,
        "historical_behavior_verified": False,
        "definition_reconstructed": False,
        "evaluation_permitted": False,
    }


VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3"}
VALID_ANCHOR_KINDS = {
    "OCCURRENCE",
    "GATE_CENSORED",
    "INVALID_POSITIVE",
    "PENDING_UNREAD",
    "SHORT_UNRESOLVED",
}
VALID_CONFIDENCE = {"LOW", "LOW-MEDIUM", "MEDIUM", "MEDIUM-HIGH", "HIGH"}
CONFIDENCE_RANK = {
    "LOW": 1,
    "LOW-MEDIUM": 2,
    "MEDIUM": 3,
    "MEDIUM-HIGH": 4,
    "HIGH": 5,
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


class RSThresholdCalibrationEngine:
    """Derive bounded R/S threshold regions from explicit anchor history."""

    def __init__(self, store: Any, registry: Any) -> None:
        self.store = store
        self.registry = registry
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS rs_threshold_calibration_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    source_lineage_id TEXT NOT NULL,
                    source_version TEXT NOT NULL,
                    semantic_schema TEXT NOT NULL,
                    source_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    calibrated_entry_count INTEGER NOT NULL,
                    unresolved_rung_count INTEGER NOT NULL,
                    excluded_anchor_count INTEGER NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_rs_threshold_calibration
                    ON rs_threshold_calibration_evaluations(
                        relation_id,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _finite_vector(value: Any, name: str) -> list[float]:
        if not isinstance(value, list) or len(value) != 5:
            raise ValueError(ERROR + f": {name} must contain five coordinates")
        result: list[float] = []
        for item in value:
            if isinstance(item, bool):
                raise ValueError(ERROR + f": {name} contains boolean")
            try:
                number = float(item)
            except (TypeError, ValueError):
                raise ValueError(ERROR + f": {name} contains nonnumeric value")
            if not math.isfinite(number):
                raise ValueError(ERROR + f": {name} contains nonfinite value")
            result.append(number)
        return result

    def _load_lineage(
        self,
        *,
        relation_id: str,
        source_lineage_id: str,
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        source_lineage_id = self._clean(source_lineage_id, 300)
        items = self.registry.source_calibrations(relation_id, limit=100)
        lineage = next(
            (
                item
                for item in items
                if item.get("lineage_id") == source_lineage_id
            ),
            None,
        )
        if lineage is None:
            raise ValueError(
                ERROR + ": source calibration lineage does not belong to relation"
            )
        if lineage.get("source_kind") != "learning_thor_calibration_state":
            raise ValueError(
                ERROR + ": source lineage is not Learning Thor calibration state"
            )
        # A promotion claim cannot fill the specific historical source gap.
        if str(lineage.get("version") or "").strip().casefold() in _RS_CAL_V03_IDS:
            raise ValueError(
                ERROR + ": GAP-009 R/S calibration v0.3 definition UNKNOWN; "
                "independent source recovery and review required"
            )
        if lineage.get("semantic_schema") != "LT-RS-ACTION-SEM-0.1":
            raise ValueError(ERROR + ": unsupported action semantic schema")
        if "PROMOTED" not in str(lineage.get("source_status") or "").upper():
            raise ValueError(ERROR + ": source calibration status is not promoted")
        if not lineage.get("legacy_promoted"):
            raise ValueError(ERROR + ": source calibration is not promoted lineage")
        if lineage.get("runnable_profile_created"):
            raise ValueError(
                ERROR + ": CAP-133 requires source-lineage calibration, not a back-solved runnable profile"
            )
        return {
            "lineage_id": lineage["lineage_id"],
            "relation_id": lineage["relation_id"],
            "version": lineage["version"],
            "semantic_schema": lineage["semantic_schema"],
            "source_status": lineage["source_status"],
            "source_kind": lineage["source_kind"],
            "source_ref": lineage["source_ref"],
            "source_revision_id": lineage["source_revision_id"],
            "source_horizon": lineage["source_horizon"],
            "legacy_promoted": bool(lineage["legacy_promoted"]),
            "runnable_profile_created": bool(
                lineage["runnable_profile_created"]
            ),
            "payload": lineage.get("payload") or {},
        }

    @classmethod
    def _normalize_anchor(
        cls,
        anchor: Any,
        index: int,
    ) -> dict[str, Any]:
        if not isinstance(anchor, dict):
            raise ValueError(ERROR + f": anchor {index} must be an object")
        domain = cls._clean(anchor.get("domain"), 10).upper()
        if domain not in {"R", "S"}:
            raise ValueError(ERROR + f": anchor {index} domain must be R or S")
        rung = anchor.get("rung")
        if isinstance(rung, bool):
            raise ValueError(ERROR + f": anchor {index} rung is invalid")
        try:
            rung = int(rung)
        except (TypeError, ValueError):
            raise ValueError(ERROR + f": anchor {index} rung is invalid")
        if rung < 1 or rung > 10:
            raise ValueError(ERROR + f": anchor {index} rung must be 1..10")

        actor_mode = cls._clean(anchor.get("actor_mode"), 160)
        family = cls._clean(anchor.get("threshold_family"), 120).upper()
        kind = cls._clean(anchor.get("anchor_kind"), 80).upper()
        source_ref = cls._clean(anchor.get("source_ref"), 2000)
        source_basis = cls._clean(anchor.get("source_basis"), 4000)
        source_tier = cls._clean(anchor.get("source_tier"), 30).lower()
        confidence = cls._clean(anchor.get("confidence"), 40).upper()
        if not all((actor_mode, family, kind, source_ref, source_basis)):
            raise ValueError(
                ERROR
                + f": anchor {index} requires actor_mode, threshold_family, anchor_kind, source_ref, and source_basis"
            )
        if kind not in VALID_ANCHOR_KINDS:
            raise ValueError(ERROR + f": anchor {index} anchor_kind is unsupported")
        if source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + f": anchor {index} source_tier is unsupported")
        if confidence not in VALID_CONFIDENCE:
            raise ValueError(ERROR + f": anchor {index} confidence is unsupported")

        pre_r = anchor.get("pre_r")
        pre_s = anchor.get("pre_s")
        if kind == "OCCURRENCE":
            pre_r = cls._finite_vector(pre_r, f"anchor {index} pre_r")
            pre_s = cls._finite_vector(pre_s, f"anchor {index} pre_s")
        else:
            pre_r = (
                cls._finite_vector(pre_r, f"anchor {index} pre_r")
                if pre_r is not None
                else None
            )
            pre_s = (
                cls._finite_vector(pre_s, f"anchor {index} pre_s")
                if pre_s is not None
                else None
            )

        runtime_eligible = anchor.get("runtime_eligible", False)
        if not isinstance(runtime_eligible, bool):
            raise ValueError(
                ERROR + f": anchor {index} runtime_eligible must be boolean"
            )
        event_time = cls._clean(anchor.get("event_time"), 120)
        available_at = cls._clean(anchor.get("available_to_engine_at"), 120)
        return {
            "domain": domain,
            "rung": rung,
            "actor_mode": actor_mode,
            "threshold_family": family,
            "anchor_kind": kind,
            "pre_r": pre_r,
            "pre_s": pre_s,
            "source_ref": source_ref,
            "source_basis": source_basis,
            "source_tier": source_tier,
            "confidence": confidence,
            "event_time": event_time or None,
            "available_to_engine_at": available_at or None,
            "runtime_eligible": runtime_eligible,
        }

    @staticmethod
    def _excluded_reason(kind: str) -> str | None:
        return {
            "GATE_CENSORED": "GATE_CENSORED_NOT_POSITIVE_THRESHOLD_ANCHOR",
            "INVALID_POSITIVE": "INVALID_POSITIVE_ANCHOR_EXCLUDED",
            "PENDING_UNREAD": "PENDING_UNREAD_NOT_NONOCCURRENCE",
            "SHORT_UNRESOLVED": "SHORT_UNRESOLVED_WINDOW_NOT_ZERO_OUTPUT",
        }.get(kind)

    @staticmethod
    def _region(vectors: list[list[float]]) -> dict[str, list[float]]:
        return {
            "low": [min(values) for values in zip(*vectors)],
            "high": [max(values) for values in zip(*vectors)],
        }

    @classmethod
    def _calibrate(
        cls,
        anchors: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
        groups: dict[tuple[str, int, str, str], list[dict[str, Any]]] = {}
        excluded: list[dict[str, Any]] = []
        supported_rungs: set[tuple[str, int]] = set()

        for anchor in anchors:
            reason = cls._excluded_reason(anchor["anchor_kind"])
            if reason:
                excluded.append(
                    {
                        "anchor": anchor,
                        "reason": reason,
                        "used_for_threshold_fit": False,
                    }
                )
                continue
            key = (
                anchor["domain"],
                anchor["rung"],
                anchor["actor_mode"],
                anchor["threshold_family"],
            )
            groups.setdefault(key, []).append(anchor)
            supported_rungs.add((anchor["domain"], anchor["rung"]))

        entries: list[dict[str, Any]] = []
        for key in sorted(groups):
            domain, rung, actor_mode, family = key
            group = groups[key]
            confidence = max(
                (item["confidence"] for item in group),
                key=lambda value: CONFIDENCE_RANK[value],
            )
            rank = CONFIDENCE_RANK[confidence]
            fit_status = (
                "CALIBRATED-PARTIAL"
                if rank >= CONFIDENCE_RANK["HIGH"]
                else "PROVISIONAL"
                if rank >= CONFIDENCE_RANK["MEDIUM"]
                else "SPARSE"
            )
            entries.append(
                {
                    "domain": domain,
                    "rung": rung,
                    "actor_mode": actor_mode,
                    "threshold_family": family,
                    "occurrence_anchor_count": len(group),
                    "r_region": cls._region(
                        [item["pre_r"] for item in group]
                    ),
                    "s_region": cls._region(
                        [item["pre_s"] for item in group]
                    ),
                    "lower_bound": "UNRESOLVED",
                    "confidence": confidence,
                    "status": fit_status,
                    "source_tiers": sorted(
                        {item["source_tier"] for item in group}
                    ),
                    "historical_anchor_present": any(
                        not item["runtime_eligible"] for item in group
                    ),
                    "live_anchor_present": any(
                        item["runtime_eligible"] for item in group
                    ),
                    "threshold_is_hidden_desire": False,
                    "threshold_is_consent": False,
                    "threshold_guarantees_behavior": False,
                }
            )

        unresolved = [
            f"{domain}{rung}"
            for domain in ("R", "S")
            for rung in range(1, 11)
            if (domain, rung) not in supported_rungs
        ]
        return entries, excluded, unresolved

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-133",
            "sweep02_status": "SUPERSEDED",
            "sweep02_discovery_state": "MODIFIED",
            "source_contract_class": "EXPLICIT_CALIBRATION_DERIVED",
            "source_evidence": "C07 + calibration files",
            "work_type": "CALIBRATION",
            "owner": "Calibration/Action Threshold Calibrator",
            "foundation_transactions": [10],
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "output_source_tier": "tier3",
            "calibration_is_deliberately_partial": True,
            "threshold_is_multidimensional_region": True,
            "threshold_is_mode_specific": True,
            "occurrence_anchor_is_reachability_bound": True,
            "single_occurrence_establishes_lower_bound": False,
            "missing_upper_rung_anchor_is_error": False,
            "missing_upper_rung_anchor_is_unresolved": True,
            "backsolve_missing_thresholds": False,
            "threshold_implies_hidden_desire": False,
            "threshold_implies_consent": False,
            "threshold_guarantees_behavior": False,
            "gate_censored_event_is_positive_anchor": False,
            "invalid_positive_event_is_positive_anchor": False,
            "pending_unread_is_nonoccurrence_anchor": False,
            "short_unresolved_window_is_zero_output_anchor": False,
            "derived_output_can_upgrade_source_tier": False,
            "evaluation_mutates_source_evidence": False,
            "evaluation_mutates_wall_state": False,
            "evaluation_mutates_action_semantics": False,
            "evaluation_mutates_gate_state": False,
            "evaluation_mutates_consent": False,
            "evaluation_mutates_relationship_state": False,
            "evaluation_promotes_calibration_profile": False,
            "evaluation_mutates_calibration_overlay": False,
            "historical_and_live_anchors_preserved_separately": True,
            "cap_137_freeze_policy_implemented_here": False,
            "cap_138_center_hold_implemented_here": False,
            "cap_139_confidence_strengthening_implemented_here": False,
            "cap_196_residual_tracking_implemented_here": False,
            "cap_369_clean_nonoccurrence_anchor_implemented_here": False,
        }

    @staticmethod
    def _source_hash(
        *,
        source_manifest: dict[str, Any],
        anchors: list[dict[str, Any]],
        result: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest": source_manifest,
                    "anchors": anchors,
                    "result": result,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _fingerprint(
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
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Calibration/Action Threshold Calibrator"
        item["source_evidence_mutated"] = False
        item["wall_mutated"] = False
        item["profile_promoted"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        source_lineage_id: str,
        anchor_history: list[dict[str, Any]],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        source_lineage_id = self._clean(source_lineage_id, 300)
        if not relation_id or not source_lineage_id:
            raise ValueError(
                ERROR + ": relation_id and source_lineage_id are required"
            )
        if not isinstance(anchor_history, list) or not anchor_history:
            raise ValueError(ERROR + ": anchor_history must be a non-empty list")

        lineage = self._load_lineage(
            relation_id=relation_id,
            source_lineage_id=source_lineage_id,
        )
        anchors = [
            self._normalize_anchor(anchor, index)
            for index, anchor in enumerate(anchor_history, start=1)
        ]
        entries, excluded, unresolved = self._calibrate(anchors)
        result_state = (
            "PARTIAL_RS_THRESHOLD_CALIBRATION_RESOLVED"
            if entries
            else "UNKNOWN_NO_VALID_CALIBRATION_ANCHOR"
        )
        status = "CALIBRATION_PARTIAL" if entries else "UNKNOWN_NO_DATA"
        result = {
            "calibrated_entries": entries,
            "excluded_anchors": excluded,
            "unresolved_rungs": unresolved,
            "complete_numeric_r1_r10_lattice": False,
            "complete_numeric_s1_s10_lattice": False,
            "source_profile_remains_lineage_only": True,
            "result_state": result_state,
            "status": status,
        }
        metadata = self._metadata()
        source_manifest = {
            "calibration_lineage": lineage,
            "anchor_history": anchors,
            "source_contract": {
                "threshold_interpretation": (
                    "multidimensional empirical reachability region"
                ),
                "semantic_schema": lineage["semantic_schema"],
                "source_version": lineage["version"],
                "source_horizon": lineage["source_horizon"],
                "audit1_row_superseded": True,
                "sweep02_reconciled": True,
            },
        }
        source_hash = self._source_hash(
            source_manifest=source_manifest,
            anchors=anchors,
            result=result,
        )
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM rs_threshold_calibration_evaluations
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

        evaluation_id = "rel-rs-threshold-cal-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO rs_threshold_calibration_evaluations(
                    evaluation_id,relation_id,source_lineage_id,
                    source_version,semantic_schema,source_horizon,
                    result_state,status,calibrated_entry_count,
                    unresolved_rung_count,excluded_anchor_count,result_json,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    source_lineage_id,
                    lineage["version"],
                    lineage["semantic_schema"],
                    lineage["source_horizon"],
                    result_state,
                    status,
                    len(entries),
                    len(unresolved),
                    len(excluded),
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
                SELECT * FROM rs_threshold_calibration_evaluations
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
                SELECT * FROM rs_threshold_calibration_evaluations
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
                SELECT * FROM rs_threshold_calibration_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        errors: list[str] = []
        source = item["source_manifest"]
        result = item["result"]
        lineage = source.get("calibration_lineage")
        if not isinstance(lineage, dict):
            errors.append("calibration_lineage_not_object")
            lineage = {}
        if lineage.get("lineage_id") != item["source_lineage_id"]:
            errors.append("source_lineage_id_mismatch")
        if lineage.get("relation_id") != item["relation_id"]:
            errors.append("source_relation_mismatch")
        if lineage.get("version") != item["source_version"]:
            errors.append("source_version_mismatch")
        if lineage.get("semantic_schema") != item["semantic_schema"]:
            errors.append("semantic_schema_mismatch")
        if lineage.get("source_horizon") != item["source_horizon"]:
            errors.append("source_horizon_mismatch")
        if lineage.get("runnable_profile_created") is not False:
            errors.append("unexpected_runnable_profile")

        if result.get("result_state") != item["result_state"]:
            errors.append("result_state_mismatch")
        if result.get("status") != item["status"]:
            errors.append("status_mismatch")
        entries = result.get("calibrated_entries")
        excluded = result.get("excluded_anchors")
        unresolved = result.get("unresolved_rungs")
        if not isinstance(entries, list):
            errors.append("calibrated_entries_not_list")
            entries = []
        if not isinstance(excluded, list):
            errors.append("excluded_anchors_not_list")
            excluded = []
        if not isinstance(unresolved, list):
            errors.append("unresolved_rungs_not_list")
            unresolved = []
        if len(entries) != item["calibrated_entry_count"]:
            errors.append("calibrated_entry_count_mismatch")
        if len(excluded) != item["excluded_anchor_count"]:
            errors.append("excluded_anchor_count_mismatch")
        if len(unresolved) != item["unresolved_rung_count"]:
            errors.append("unresolved_rung_count_mismatch")
        if result.get("complete_numeric_r1_r10_lattice") is not False:
            errors.append("fabricated_complete_r_lattice")
        if result.get("complete_numeric_s1_s10_lattice") is not False:
            errors.append("fabricated_complete_s_lattice")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")

        for entry in entries:
            if entry.get("lower_bound") != "UNRESOLVED":
                errors.append("unexpected_numeric_lower_bound")
        source_contract = source.get("source_contract")
        if not isinstance(source_contract, dict):
            errors.append("source_contract_not_object")
        anchors = source.get("anchor_history")
        if not isinstance(anchors, list):
            errors.append("anchor_history_not_list")
            anchors = []
        expected_hash = self._source_hash(
            source_manifest=source,
            anchors=anchors,
            result=result,
        )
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
            "source_evidence_mutated": False,
            "wall_mutated": False,
            "profile_promoted": False,
        }


__all__ = [
    "AUTHORITY_LAWS",
    "ERROR",
    "PRIMARY_AUTHORITY_LAW",
    "SCHEMA",
    "RSThresholdCalibrationEngine",
]
