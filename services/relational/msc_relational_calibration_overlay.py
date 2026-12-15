"""Parallel calibration overlay and floor/ratchet governance.

Generalizes Learning Thor MUAC rules:
- OperationalWall != CalibrationOverlay
- LocalNonProof != AggregateAbsence
- calibration uncertainty never creates formal selection, enactment or consent
- repeated copies of one event do not narrow tolerance
- same-day excursion does not automatically install a structural floor
"""
from __future__ import annotations

import json
import uuid
from typing import Any

from services.ingest.msc_source_tier import (require_no_halo_icon_only_authority,
    require_no_personal_recalibration, require_no_personal_receive_frontier,
    require_no_personal_r8_adjacency, require_no_personal_r9_choice_topic,
    require_no_personal_rc_initiation,
    require_no_personal_rc_escalation,
    require_no_personal_high_r_reciprocity,
    require_no_personal_expressive_high_r_initiation,
    require_no_personal_c_to_d_stage,
    require_no_personal_c1_partner_viability,
    require_no_personal_c2_emerging_behavioral_selection,
    require_no_personal_c3_durable_behavioral_selection,
    require_no_personal_c4_unofficial_bilateral_partner_role_frontier,
    require_no_personal_d_durable_enacted_partnership_stage)

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
    now,
)

SENSOR_STATUSES = {
    "TAPED",
    "EARLY_CALIBRATION",
    "PARTIALLY_CALIBRATED",
    "CALIBRATED",
    "RECALIBRATION_REQUIRED",
}
EVIDENCE_HARD_COORDINATES = {
    ("R", "selection"),
    ("S", "selection"),
    ("RC", "escalation"),
    ("DC", "formal_selection"),
    ("REL", "formal_selection"),
    ("GI", "formal_selection"),
    ("CH", "formal_selection"),
}
INFORMATIVE_ANCHOR_TYPES = {
    "independent_output",
    "cross_day_recurrence",
    "cross_context_recurrence",
    "heterogeneous_load",
    "same_domain_reentry",
    "explicit_boundary_localization",
    "explicit_positive_selection",
    "explicit_negative_selection",
    "qualifying_enactment",
}


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def _decode(raw: str | None, default: Any) -> Any:
    if raw is None:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


class RelationalCalibrationOverlay:
    def __init__(self, store: RelationalCalibrationStore):
        self.store = store
        self._init_tables()

    def _init_tables(self) -> None:
        with self.store.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS relational_calibration_overlay (
                    overlay_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    node_key TEXT NOT NULL,
                    coordinate_key TEXT NOT NULL,
                    operational_snapshot_id TEXT,
                    operational_center_json TEXT NOT NULL,
                    calibration_center_json TEXT NOT NULL,
                    calibration_tolerance REAL NOT NULL,
                    scale_min REAL,
                    scale_max REAL,
                    sensor_status TEXT NOT NULL,
                    measurement_architecture TEXT NOT NULL,
                    evidence_hard INTEGER NOT NULL,
                    active INTEGER NOT NULL,
                    version INTEGER NOT NULL,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,node_key,coordinate_key,version)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_overlay_active
                    ON relational_calibration_overlay(
                        relation_id,active,node_key,coordinate_key
                    );

                CREATE TABLE IF NOT EXISTS relational_calibration_residuals (
                    residual_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    overlay_id TEXT NOT NULL,
                    source_event_id TEXT,
                    independence_key TEXT NOT NULL,
                    anchor_type TEXT NOT NULL,
                    informative_anchor INTEGER NOT NULL,
                    duplicate_anchor INTEGER NOT NULL,
                    prior_center_json TEXT NOT NULL,
                    prior_tolerance REAL NOT NULL,
                    observed_event_class TEXT NOT NULL,
                    event_implied_direction TEXT NOT NULL,
                    operational_wall_delta_json TEXT NOT NULL,
                    residual_json TEXT NOT NULL,
                    proposed_center_json TEXT,
                    proposed_tolerance REAL,
                    applied INTEGER NOT NULL,
                    reason TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_residual_independence
                    ON relational_calibration_residuals(
                        relation_id,independence_key,anchor_type
                    );

                CREATE TABLE IF NOT EXISTS relational_floor_candidates (
                    floor_candidate_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    node_key TEXT NOT NULL,
                    coordinate_key TEXT NOT NULL,
                    current_floor_json TEXT NOT NULL,
                    proposed_floor_json TEXT NOT NULL,
                    independence_keys_json TEXT NOT NULL,
                    support_evaluation_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    owner_confirmed INTEGER NOT NULL,
                    source_ref TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    promoted_at TEXT
                );
                """
            )

    @staticmethod
    def _is_evidence_hard(node_key: str, coordinate_key: str) -> bool:
        node = str(node_key or "").strip().upper()
        coord = str(coordinate_key or "").strip().lower()
        return (node, coord) in EVIDENCE_HARD_COORDINATES or node == "E"

    @staticmethod
    def _bounded_tolerance(
        center: Any,
        tolerance: float,
        scale_min: float | None,
        scale_max: float | None,
    ) -> dict[str, Any]:
        if not isinstance(center, (int, float)):
            return {
                "center": center,
                "tolerance": tolerance,
                "lower": None,
                "upper": None,
            }
        lower = float(center) - tolerance
        upper = float(center) + tolerance
        if scale_min is not None:
            lower = max(float(scale_min), lower)
        if scale_max is not None:
            upper = min(float(scale_max), upper)
        return {
            "center": float(center),
            "tolerance": tolerance,
            "lower": lower,
            "upper": upper,
        }

    def set_overlay(
        self,
        *,
        relation_id: str,
        node_key: str,
        coordinate_key: str,
        operational_center: Any,
        calibration_center: Any,
        calibration_tolerance: float,
        sensor_status: str,
        measurement_architecture: str,
        source_kind: str,
        source_ref: str,
        operational_snapshot_id: str | None = None,
        scale_min: float | None = None,
        scale_max: float | None = None,
        actor: str = "calibration",
    ) -> dict[str, Any]:
        require_no_personal_d_durable_enacted_partnership_stage(source_kind, measurement_architecture, source_ref, node_key, coordinate_key)
        require_no_personal_c4_unofficial_bilateral_partner_role_frontier(source_kind, measurement_architecture, source_ref, node_key, coordinate_key)
        require_no_personal_c3_durable_behavioral_selection(source_kind, measurement_architecture, source_ref, node_key, coordinate_key)
        require_no_personal_c2_emerging_behavioral_selection(source_kind, measurement_architecture, source_ref, node_key, coordinate_key)
        require_no_personal_c1_partner_viability(source_kind, measurement_architecture, source_ref, node_key, coordinate_key)
        require_no_personal_c_to_d_stage(source_kind, measurement_architecture, source_ref, node_key, coordinate_key)
        require_no_personal_expressive_high_r_initiation(source_kind, measurement_architecture, source_ref, node_key, coordinate_key)
        require_no_personal_high_r_reciprocity(source_kind, measurement_architecture, source_ref, node_key, coordinate_key)
        require_no_personal_rc_escalation(source_kind, measurement_architecture, source_ref, node_key, coordinate_key)
        require_no_personal_rc_initiation(source_kind, measurement_architecture, source_ref, node_key, coordinate_key)
        require_no_personal_r9_choice_topic(source_kind, measurement_architecture, source_ref, node_key, coordinate_key)
        require_no_personal_r8_adjacency(source_kind, measurement_architecture, source_ref, node_key, coordinate_key)
        require_no_personal_receive_frontier(source_kind, measurement_architecture, source_ref, node_key, coordinate_key)
        require_no_personal_recalibration(source_kind, measurement_architecture, source_ref, node_key, coordinate_key)
        require_no_halo_icon_only_authority(source_kind, measurement_architecture)
        self.store.get_relation(relation_id)
        node = str(node_key or "").strip().upper()
        coord = str(coordinate_key or "").strip().lower()
        status = str(sensor_status or "").strip().upper()
        if status not in SENSOR_STATUSES:
            raise ValueError("unsupported sensor_status")
        tolerance = float(calibration_tolerance)
        if tolerance < 0:
            raise ValueError("calibration_tolerance must be >= 0")
        evidence_hard = self._is_evidence_hard(node, coord)
        if evidence_hard and tolerance != 0:
            raise ValueError(
                "evidence-hard coordinates cannot be widened by calibration tolerance"
            )
        if scale_min is not None and scale_max is not None and float(scale_min) > float(scale_max):
            raise ValueError("scale_min cannot exceed scale_max")
        with self.store.connect() as c:
            current = c.execute(
                """
                SELECT MAX(version) AS version
                FROM relational_calibration_overlay
                WHERE relation_id=? AND node_key=? AND coordinate_key=?
                """,
                (relation_id, node, coord),
            ).fetchone()
            version = int(current["version"] or 0) + 1
            c.execute(
                """
                UPDATE relational_calibration_overlay
                SET active=0
                WHERE relation_id=? AND node_key=? AND coordinate_key=? AND active=1
                """,
                (relation_id, node, coord),
            )
            overlay_id = "rel-overlay-" + uuid.uuid4().hex
            c.execute(
                """
                INSERT INTO relational_calibration_overlay VALUES(
                    ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
                )
                """,
                (
                    overlay_id,
                    relation_id,
                    node,
                    coord,
                    operational_snapshot_id,
                    _json(operational_center),
                    _json(calibration_center),
                    tolerance,
                    scale_min,
                    scale_max,
                    status,
                    measurement_architecture,
                    int(evidence_hard),
                    1,
                    version,
                    str(source_kind or "").strip()[:120],
                    str(source_ref or "").strip()[:1600],
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "CALIBRATION_OVERLAY_VERSIONED",
                "calibration_overlay",
                overlay_id,
                actor=actor,
                payload={
                    "node_key": node,
                    "coordinate_key": coord,
                    "version": version,
                    "evidence_hard": evidence_hard,
                    "operational_wall_mutated": False,
                },
            )
            row = c.execute(
                "SELECT * FROM relational_calibration_overlay WHERE overlay_id=?",
                (overlay_id,),
            ).fetchone()
        return self._overlay(row)

    @classmethod
    def _overlay(cls, row) -> dict[str, Any]:
        item = dict(row)
        item["operational_center"] = _decode(item.pop("operational_center_json"), None)
        item["calibration_center"] = _decode(item.pop("calibration_center_json"), None)
        item["evidence_hard"] = bool(item["evidence_hard"])
        item["active"] = bool(item["active"])
        item["interval"] = cls._bounded_tolerance(
            item["calibration_center"],
            float(item["calibration_tolerance"]),
            item["scale_min"],
            item["scale_max"],
        )
        return item

    def record_residual(
        self,
        *,
        relation_id: str,
        overlay_id: str,
        independence_key: str,
        anchor_type: str,
        informative_anchor: bool,
        observed_event_class: str,
        event_implied_direction: str,
        operational_wall_delta: Any,
        residual: Any,
        reason: str,
        source_event_id: str | None = None,
        proposed_center: Any | None = None,
        proposed_tolerance: float | None = None,
        apply_update: bool = False,
        sensor_status: str | None = None,
        actor: str = "calibration",
    ) -> dict[str, Any]:
        independence_key = str(independence_key or "").strip()
        anchor_type = str(anchor_type or "").strip().lower()
        if not independence_key:
            raise ValueError("independence_key is required")
        if informative_anchor and anchor_type not in INFORMATIVE_ANCHOR_TYPES:
            raise ValueError("unsupported informative anchor_type")
        with self.store.connect() as c:
            overlay_row = c.execute(
                """
                SELECT * FROM relational_calibration_overlay
                WHERE overlay_id=? AND relation_id=? AND active=1
                """,
                (overlay_id, relation_id),
            ).fetchone()
            if overlay_row is None:
                raise KeyError(overlay_id)
            duplicate = c.execute(
                """
                SELECT 1 FROM relational_calibration_residuals
                WHERE relation_id=? AND independence_key=? AND anchor_type=?
                LIMIT 1
                """,
                (relation_id, independence_key, anchor_type),
            ).fetchone() is not None
        overlay = self._overlay(overlay_row)
        prior_tolerance = float(overlay["calibration_tolerance"])

        if proposed_tolerance is not None:
            proposed_tolerance = float(proposed_tolerance)
            if proposed_tolerance < 0:
                raise ValueError("proposed_tolerance must be >= 0")
            if overlay["evidence_hard"] and proposed_tolerance != 0:
                raise ValueError("evidence-hard coordinate tolerance must remain 0")
            if proposed_tolerance < prior_tolerance and (
                not informative_anchor or duplicate
            ):
                raise ValueError(
                    "tolerance narrowing requires a genuinely informative independent anchor"
                )

        can_apply = (
            bool(apply_update)
            and bool(informative_anchor)
            and not duplicate
        )
        residual_id = "rel-residual-" + uuid.uuid4().hex
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_calibration_residuals VALUES(
                    ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
                )
                """,
                (
                    residual_id,
                    relation_id,
                    overlay_id,
                    source_event_id,
                    independence_key,
                    anchor_type,
                    int(bool(informative_anchor)),
                    int(bool(duplicate)),
                    _json(overlay["calibration_center"]),
                    prior_tolerance,
                    str(observed_event_class or "")[:1000],
                    str(event_implied_direction or "")[:500],
                    _json(operational_wall_delta),
                    _json(residual),
                    None if proposed_center is None else _json(proposed_center),
                    proposed_tolerance,
                    int(can_apply),
                    str(reason or "")[:8000],
                    now(),
                ),
            )

        updated_overlay = overlay
        if can_apply:
            updated_overlay = self.set_overlay(
                relation_id=relation_id,
                node_key=overlay["node_key"],
                coordinate_key=overlay["coordinate_key"],
                operational_center=overlay["operational_center"],
                calibration_center=(
                    overlay["calibration_center"]
                    if proposed_center is None
                    else proposed_center
                ),
                calibration_tolerance=(
                    prior_tolerance
                    if proposed_tolerance is None
                    else proposed_tolerance
                ),
                sensor_status=sensor_status or overlay["sensor_status"],
                measurement_architecture=overlay["measurement_architecture"],
                source_kind="calibration_residual",
                source_ref=residual_id,
                operational_snapshot_id=overlay["operational_snapshot_id"],
                scale_min=overlay["scale_min"],
                scale_max=overlay["scale_max"],
                actor=actor,
            )

        return {
            "ok": True,
            "residual_id": residual_id,
            "duplicate_anchor": duplicate,
            "informative_anchor": bool(informative_anchor),
            "applied": can_apply,
            "overlay_before": overlay,
            "overlay_after": updated_overlay,
            "operational_wall_mutated": False,
            "formal_state_mutated": False,
            "gate_state_mutated": False,
        }

    def create_floor_candidate(
        self,
        *,
        relation_id: str,
        node_key: str,
        coordinate_key: str,
        current_floor: Any,
        proposed_floor: Any,
        independence_keys: list[str],
        support_evaluation: dict[str, Any],
        source_ref: str,
        actor: str = "calibration",
    ) -> dict[str, Any]:
        keys = sorted({str(value).strip() for value in independence_keys if str(value).strip()})
        if not keys:
            raise ValueError("floor candidate requires independent support anchors")
        evaluation = dict(support_evaluation or {})
        if bool(evaluation.get("single_day_only", False)):
            status = "WATCH"
        elif bool(evaluation.get("multi_observation", False)):
            status = "CANDIDATE"
        else:
            status = "WATCH"
        candidate_id = "rel-floor-" + uuid.uuid4().hex
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_floor_candidates VALUES(
                    ?,?,?,?,?,?,?,?,?,?,?,?,NULL
                )
                """,
                (
                    candidate_id,
                    relation_id,
                    str(node_key or "").upper(),
                    str(coordinate_key or "").lower(),
                    _json(current_floor),
                    _json(proposed_floor),
                    _json(keys),
                    _json(evaluation),
                    status,
                    0,
                    str(source_ref or "")[:1600],
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "FLOOR_CANDIDATE_RECORDED",
                "floor_candidate",
                candidate_id,
                actor=actor,
                payload={
                    "status": status,
                    "single_day_only": bool(evaluation.get("single_day_only", False)),
                    "independent_anchor_count": len(keys),
                },
            )
            row = c.execute(
                "SELECT * FROM relational_floor_candidates WHERE floor_candidate_id=?",
                (candidate_id,),
            ).fetchone()
        return self._floor(row)

    @staticmethod
    def _floor(row) -> dict[str, Any]:
        item = dict(row)
        item["current_floor"] = _decode(item.pop("current_floor_json"), None)
        item["proposed_floor"] = _decode(item.pop("proposed_floor_json"), None)
        item["independence_keys"] = _decode(item.pop("independence_keys_json"), [])
        item["support_evaluation"] = _decode(item.pop("support_evaluation_json"), {})
        item["owner_confirmed"] = bool(item["owner_confirmed"])
        return item

    def promote_floor(
        self,
        floor_candidate_id: str,
        *,
        owner_confirmed: bool,
        actor: str = "owner",
    ) -> dict[str, Any]:
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_floor_candidates
                WHERE floor_candidate_id=?
                """,
                (floor_candidate_id,),
            ).fetchone()
            if row is None:
                raise KeyError(floor_candidate_id)
        item = self._floor(row)
        evaluation = item["support_evaluation"]
        if not owner_confirmed:
            raise ValueError("floor promotion requires owner confirmation")
        if item["status"] != "CANDIDATE":
            raise ValueError("floor candidate is not structurally eligible")
        if not bool(evaluation.get("multi_observation", False)):
            raise ValueError("floor promotion requires multi-observation support")
        if bool(evaluation.get("single_day_only", False)):
            raise ValueError("same-day settlement cannot install structural floor")
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_floor_candidates
                SET status='PROMOTED',owner_confirmed=1,promoted_at=?
                WHERE floor_candidate_id=?
                """,
                (now(), floor_candidate_id),
            )
            self.store._audit(
                c,
                item["relation_id"],
                "STRUCTURAL_FLOOR_PROMOTED",
                "floor_candidate",
                floor_candidate_id,
                actor=actor,
                payload={
                    "current_floor": item["current_floor"],
                    "proposed_floor": item["proposed_floor"],
                    "automatic": False,
                },
            )
            updated = c.execute(
                "SELECT * FROM relational_floor_candidates WHERE floor_candidate_id=?",
                (floor_candidate_id,),
            ).fetchone()
        return self._floor(updated)

    def state(self, relation_id: str, *, limit: int = 200) -> dict[str, Any]:
        limit = max(1, min(500, int(limit)))
        with self.store.connect() as c:
            overlays = c.execute(
                """
                SELECT * FROM relational_calibration_overlay
                WHERE relation_id=? AND active=1
                ORDER BY node_key,coordinate_key
                LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
            residuals = c.execute(
                """
                SELECT * FROM relational_calibration_residuals
                WHERE relation_id=? ORDER BY created_at DESC LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
            floors = c.execute(
                """
                SELECT * FROM relational_floor_candidates
                WHERE relation_id=? ORDER BY created_at DESC LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
        return {
            "ok": True,
            "schema": "MSC-CALIBRATION-OVERLAY-1.0",
            "relation_id": relation_id,
            "overlays": [self._overlay(row) for row in overlays],
            "residuals": [
                {
                    **dict(row),
                    "informative_anchor": bool(row["informative_anchor"]),
                    "duplicate_anchor": bool(row["duplicate_anchor"]),
                    "applied": bool(row["applied"]),
                    "prior_center": _decode(row["prior_center_json"], None),
                    "operational_wall_delta": _decode(row["operational_wall_delta_json"], None),
                    "residual": _decode(row["residual_json"], None),
                    "proposed_center": _decode(row["proposed_center_json"], None),
                }
                for row in residuals
            ],
            "floor_candidates": [self._floor(row) for row in floors],
            "laws": {
                "operational_wall_equals_calibration_overlay": False,
                "local_nonproof_equals_aggregate_absence": False,
                "duplicate_event_narrows_tolerance": False,
                "calendar_time_narrows_tolerance": False,
                "calibration_uncertainty_creates_selection": False,
                "calibration_uncertainty_creates_enactment": False,
                "calibration_uncertainty_creates_consent": False,
                "same_day_excursion_installs_floor": False,
                "prediction_error_equals_relationship_failure": False,
            },
        }
