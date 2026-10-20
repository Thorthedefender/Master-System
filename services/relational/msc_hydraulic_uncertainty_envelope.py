"""CAP-213 recovered hydraulic working uncertainty and derived read-only scenarios.

Source: Learning Thor Hydraulic 1000 Sandbox Replay 2026-09-20.
Approximate +/-80 on each new 0..1000 taped axis only. No recovered
statistical distribution, confidence interval, calibrated sensor errors, or
live-wall inference. Derived bounded flow scenarios are NOT source estimates.
No live mutation, gates, consent, or counterpart inference.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import datetime, timezone
from typing import Any

from services.relational.msc_hydraulic_pressure import LEGACY_DAILY_PRESSURE, LEGACY_UPPER_BAND_PRESSURE
from services.relational.msc_hydraulic_diameter import LEGACY_DAILY_DIAMETER, LEGACY_UPPER_BAND_DIAMETER
from services.relational.msc_hydraulic_strength import LEGACY_DAILY_STRENGTH, LEGACY_UPPER_BAND_STRENGTH
from services.relational.msc_hydraulic_qualified_flow import LEGACY_DAILY_QUALIFIED_FLOW, LEGACY_UPPER_BAND_QUALIFIED_FLOW, calculate_qualified_flow


SCHEMA = "MSC-HYDRAULIC-UNCERTAINTY-ENVELOPE-1.0"
ERROR = "MSC-HYDRAULIC-UNCERTAINTY-ENVELOPE-001"
OUTPUT_SOURCE_TIER = "TIER3 / MODEL-DERIVED"
SOURCE_REF = "Hydraulic 1000 Sandbox Replay 2026-09-20"
SOURCE_BUILD = "LT-HYD-1000-SBX-0.1"
SOURCE_PROJECT = "Learning Thor"
SOURCE_STATUS = "HISTORICAL / EXPERIMENTAL / READ-ONLY"
SENSOR_DEFINITION = (
    "Approximate +/-80 on each taped hydraulic 0-1000 sensor axis."
)
UNCERTAINTY_PLUS_MINUS = 80
SCALE_MIN = 0
SCALE_MAX = 1000
SOURCE_FORMULA = "Pressure * sqrt(Diameter * Strength) / 1000"
UNCERTAINTY_TYPE = "APPROXIMATE_TAPED_SENSOR_AXIS_HALF_WIDTH"
SCENARIO_TYPE = "DERIVED_FLOW_CORNERS_NOT_STATISTICAL_CONFIDENCE"

# Derived per-date source-anchored approximate half-width annotations (80),
# NOT observed daily uncertainty measurements or calibrated error estimates.
LEGACY_DAILY_UNCERTAINTY_ENVELOPE: tuple[tuple[str, int, int], ...] = tuple(
    (date, UNCERTAINTY_PLUS_MINUS, UNCERTAINTY_PLUS_MINUS) for date, _, _ in LEGACY_DAILY_QUALIFIED_FLOW
)

LEGACY_UPPER_BAND_UNCERTAINTY_ENVELOPE: tuple[tuple[str, int], ...] = tuple(
    (domain, UNCERTAINTY_PLUS_MINUS) for domain, _ in LEGACY_UPPER_BAND_QUALIFIED_FLOW
)


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


def _sha(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def axial_band(value: int) -> dict[str, int | bool]:
    """Source approximate +/-80 on 0..1000, clipped; no statistical meaning."""
    if isinstance(value, bool) or not isinstance(value, int) or not SCALE_MIN <= value <= SCALE_MAX:
        raise ValueError(ERROR + ": invalid source sensor point")
    lo = max(SCALE_MIN, value - UNCERTAINTY_PLUS_MINUS)
    hi = min(SCALE_MAX, value + UNCERTAINTY_PLUS_MINUS)
    return {"nominal": value, "lower": lo, "upper": hi,
            "clipped_lower": lo != value - UNCERTAINTY_PLUS_MINUS,
            "clipped_upper": hi != value + UNCERTAINTY_PLUS_MINUS}


def _band_entry(p: int, d: int, st: int, flow: int) -> dict[str, Any]:
    bands = {"pressure": axial_band(p), "diameter": axial_band(d),
             "strength": axial_band(st), "qualified_flow": axial_band(flow)}
    scenario_lower = calculate_qualified_flow(bands["pressure"]["lower"], bands["diameter"]["lower"], bands["strength"]["lower"])
    scenario_upper = calculate_qualified_flow(bands["pressure"]["upper"], bands["diameter"]["upper"], bands["strength"]["upper"])
    return {"sensors": bands, "source_nominal_qualified_flow": flow,
            "derived_flow_corner_scenario": {"lower": scenario_lower, "upper": scenario_upper}}


def _source_bands() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    cols = (LEGACY_DAILY_PRESSURE, LEGACY_DAILY_DIAMETER, LEGACY_DAILY_STRENGTH, LEGACY_DAILY_QUALIFIED_FLOW)
    if any(len(col) != 25 for col in cols):
        raise RuntimeError(ERROR + ": incomplete source daily series")
    daily = []
    for p, d, st, flow in zip(*cols):
        if not (p[0] == d[0] == st[0] == flow[0]):
            raise RuntimeError(ERROR + ": source date mismatch")
        daily.append({"date": flow[0], "R": _band_entry(p[1], d[1], st[1], flow[1]),
                      "S": _band_entry(p[2], d[2], st[2], flow[2])})
    upper_maps = [dict(col) for col in (LEGACY_UPPER_BAND_PRESSURE, LEGACY_UPPER_BAND_DIAMETER,
                                        LEGACY_UPPER_BAND_STRENGTH, LEGACY_UPPER_BAND_QUALIFIED_FLOW)]
    if any(set(m) != {"DC", "REL", "GI", "CH"} for m in upper_maps):
        raise RuntimeError(ERROR + ": source upper-band mismatch")
    upper = [{"domain": domain, **_band_entry(*(m[domain] for m in upper_maps))}
             for domain in ("DC", "REL", "GI", "CH")]
    return daily, upper


def _uncertainty_envelope_payload() -> dict[str, Any]:
    daily = [
        {
            "date": date,
            "R_uncertainty_envelope": r_uncertainty_envelope,
            "S_uncertainty_envelope": s_uncertainty_envelope,
        }
        for date, r_uncertainty_envelope, s_uncertainty_envelope in LEGACY_DAILY_UNCERTAINTY_ENVELOPE
    ]
    upper = [
        {"domain": domain, "uncertainty_envelope": uncertainty_envelope}
        for domain, uncertainty_envelope in LEGACY_UPPER_BAND_UNCERTAINTY_ENVELOPE
    ]
    sensor_bands, upper_bands = _source_bands()
    return {
        "source_project": SOURCE_PROJECT,
        "source_ref": SOURCE_REF,
        "source_build": SOURCE_BUILD,
        "source_status": SOURCE_STATUS,
        "sensor": "Uncertainty Envelope",
        "sensor_definition": SENSOR_DEFINITION,
        "scale": {"minimum": SCALE_MIN, "maximum": SCALE_MAX},
        "working_calibration": {
            "type": "TAPED_SENSOR",
            "approximate_plus_minus": UNCERTAINTY_PLUS_MINUS,
            "units": "hydraulic_uncertainty_envelope_points",
        },
        "coefficient_status": "STATISTICAL_DISTRIBUTION_NOT_RECOVERED",
        "source_uncertainty_type": UNCERTAINTY_TYPE,
        "derived_scenario_type": SCENARIO_TYPE,
        "scenario_formula": SOURCE_FORMULA,
        "confidence_coverage_probability": None,
        "confidence_interval_claimed": False,
        "per_date_half_width_is_annotation_not_observation": True,
        "formula_corners_are_derived_nonstatistical_scenarios": True,
        "sensor_bands_by_date": sensor_bands,
        "upper_band_sensor_bands": upper_bands,
        "live_recomputation_status": "NO_LIVE_UNCERTAINTY_CALIBRATION",
        "daily_replay": daily,
        "upper_band_replay": upper,
        "upper_band_diagnostic_only": True,
        "historical_lane": True,
        "read_only": True,
        "master_wall_authoritative": True,
        "master_wall_mutated": False,
        "live_wall_mutated": False,
        "selection_enactment_gates_separate": True,
        "uncertainty_envelope_can_burst_selection_gate": False,
        "uncertainty_envelope_is_not_formal_wall_state": True,
        "model_output_is_source_evidence": False,
    }


CANONICAL_UNCERTAINTY_ENVELOPE_PAYLOAD_SHA256 = _sha(_uncertainty_envelope_payload())


class HydraulicUncertaintyEnvelopeEngine:
    """Persist and verify the recovered CAP-213 hydraulic uncertainty_envelope replay."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS hydraulic_uncertainty_envelope_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    source_project TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_build TEXT NOT NULL,
                    source_status TEXT NOT NULL,
                    uncertainty_envelope_payload_json TEXT NOT NULL,
                    uncertainty_envelope_payload_sha256 TEXT NOT NULL,
                    uncertainty_plus_minus INTEGER NOT NULL,
                    replay_start_date TEXT NOT NULL,
                    replay_end_date TEXT NOT NULL,
                    r_start_uncertainty_envelope INTEGER NOT NULL,
                    r_end_uncertainty_envelope INTEGER NOT NULL,
                    s_start_uncertainty_envelope INTEGER NOT NULL,
                    s_end_uncertainty_envelope INTEGER NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    receipt_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,request_id)
                );
                CREATE INDEX IF NOT EXISTS idx_hydraulic_uncertainty_envelope_scope
                    ON hydraulic_uncertainty_envelope_receipts(
                        relation_id,created_at DESC,source_ref
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-213",
            "audit_unit": "LT-AUDIT-MIG-213",
            "source_status": "HISTORICAL",
            "source_discovery_state": "KNOWN",
            "source_evidence": [SOURCE_REF],
            "owner": "Simulator/Hydraulic Sandbox",
            "work_type": "SIMULATOR",
            "migration_destination": "MSC Simulator Sandbox",
            "source_project": SOURCE_PROJECT,
            "source_build": SOURCE_BUILD,
            "sensor_definition": SENSOR_DEFINITION,
            "scale": [SCALE_MIN, SCALE_MAX],
            "working_uncertainty_plus_minus": UNCERTAINTY_PLUS_MINUS,
            "source_axial_80_recovered": True,
            "daily_half_width_is_source_annotation_only": True,
            "flow_scenario_not_source_reported": True,
            "distribution_or_coverage_recovered": False,
            "new_live_coefficient_installed": False,
            "historical_replay_only": True,
            "cap_209_pressure_claimed_here": False,
            "cap_210_diameter_claimed_here": False,
            "cap_211_strength_claimed_here": False,
            "cap_212_qualified_flow_claimed_here": False,
            "automatic_parent_simulation_materialization": False,
        }

    @staticmethod
    def _authority() -> dict[str, Any]:
        return {
            "output_source_tier": OUTPUT_SOURCE_TIER,
            "uncertainty_envelope_output_is_source_evidence": False,
            "uncertainty_envelope_moves_formal_state": False,
            "uncertainty_envelope_mutates_source_state": False,
            "uncertainty_envelope_mutates_live_state": False,
            "uncertainty_envelope_mutates_counterpart_state": False,
            "uncertainty_envelope_mutates_relationship_state": False,
            "uncertainty_envelope_mutates_master_wall": False,
            "uncertainty_envelope_mutates_live_wall": False,
            "uncertainty_envelope_mutates_gates": False,
            "uncertainty_envelope_mutates_consent": False,
            "uncertainty_envelope_promotes_profile": False,
            "uncertainty_envelope_executes_behavior": False,
            "uncertainty_envelope_can_override_selection_gate": False,
            "uncertainty_envelope_can_override_enactment_gate": False,
        }

    @staticmethod
    def _decode(raw: str | None, default: Any) -> Any:
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except Exception:
            return default

    def _item(self, row: Any) -> dict[str, Any]:
        item = dict(row)
        item["uncertainty_envelope_payload"] = self._decode(
            item.pop("uncertainty_envelope_payload_json"), {}
        )
        item["source_manifest"] = self._decode(
            item.pop("source_manifest_json"), {}
        )
        item["schema"] = SCHEMA
        item["owner"] = "Simulator/Hydraulic Sandbox"
        item["output_source_tier"] = OUTPUT_SOURCE_TIER
        item["metadata"] = self._metadata()
        item["authority"] = self._authority()
        item["historical_replay_only"] = True
        item["live_uncertainty_envelope_recomputed"] = False
        item["formula_status"] = "SOURCE AXIAL +/-80 ONLY; STATISTICAL CONFIDENCE UNKNOWN"
        item["formal_state_mutated"] = False
        item["live_state_mutated"] = False
        item["profile_promoted"] = False
        item["automatic_behavior_executed"] = False
        return item

    @staticmethod
    def _validate_payload(value: Any) -> list[str]:
        errors: list[str] = []
        if not isinstance(value, dict):
            return ["uncertainty_envelope_payload_not_object"]
        if value.get("source_project") != SOURCE_PROJECT:
            errors.append("source_project_mismatch")
        if value.get("source_ref") != SOURCE_REF:
            errors.append("source_ref_mismatch")
        if value.get("source_build") != SOURCE_BUILD:
            errors.append("source_build_mismatch")
        if value.get("source_status") != SOURCE_STATUS:
            errors.append("source_status_mismatch")
        if value.get("sensor") != "Uncertainty Envelope":
            errors.append("sensor_name_mismatch")
        if value.get("sensor_definition") != SENSOR_DEFINITION:
            errors.append("sensor_definition_mismatch")
        if value.get("scale") != {
            "minimum": SCALE_MIN,
            "maximum": SCALE_MAX,
        }:
            errors.append("uncertainty_envelope_scale_mismatch")
        calibration = value.get("working_calibration") or {}
        if calibration.get("type") != "TAPED_SENSOR":
            errors.append("working_calibration_type_mismatch")
        if (
            calibration.get("approximate_plus_minus")
            != UNCERTAINTY_PLUS_MINUS
        ):
            errors.append("working_uncertainty_mismatch")
        if value.get("coefficient_status") != "STATISTICAL_DISTRIBUTION_NOT_RECOVERED":
            errors.append("coefficient_status_mismatch")
        if (
            value.get("live_recomputation_status")
            != "NO_LIVE_UNCERTAINTY_CALIBRATION"
        ):
            errors.append("live_recomputation_status_mismatch")

        if value.get("source_uncertainty_type") != UNCERTAINTY_TYPE:
            errors.append("uncertainty_type_mismatch")
        if value.get("derived_scenario_type") != SCENARIO_TYPE:
            errors.append("scenario_interpretation_mismatch")
        if value.get("scenario_formula") != SOURCE_FORMULA:
            errors.append("scenario_formula_mismatch")
        if value.get("confidence_coverage_probability") is not None or value.get("confidence_interval_claimed") is not False:
            errors.append("unsupported_confidence_overclaim")
        expected_daily, expected_upper = _source_bands()
        if value.get("per_date_half_width_is_annotation_not_observation") is not True:
            errors.append("half_width_annotation_misrepresented")
        if value.get("formula_corners_are_derived_nonstatistical_scenarios") is not True:
            errors.append("formula_scenario_misrepresented")
        if value.get("sensor_bands_by_date") != expected_daily:
            errors.append("sensor_bands_by_date_mismatch")
        if value.get("upper_band_sensor_bands") != expected_upper:
            errors.append("upper_band_sensor_bands_mismatch")

        daily = value.get("daily_replay")
        expected_daily = _uncertainty_envelope_payload()["daily_replay"]
        if daily != expected_daily:
            errors.append("daily_uncertainty_envelope_replay_mismatch")
        if isinstance(daily, list):
            if len(daily) != 25:
                errors.append("daily_uncertainty_envelope_replay_requires_25_rows")
            for row in daily:
                if not isinstance(row, dict):
                    errors.append("daily_uncertainty_envelope_row_not_object")
                    continue
                for key in ("R_uncertainty_envelope", "S_uncertainty_envelope"):
                    raw = row.get(key)
                    if (
                        isinstance(raw, bool)
                        or not isinstance(raw, int)
                        or not SCALE_MIN <= raw <= SCALE_MAX
                    ):
                        errors.append(key + "_out_of_range")

        upper = value.get("upper_band_replay")
        expected_upper = _uncertainty_envelope_payload()["upper_band_replay"]
        if upper != expected_upper:
            errors.append("upper_band_uncertainty_envelope_replay_mismatch")
        if isinstance(upper, list):
            if len(upper) != 4:
                errors.append("upper_band_uncertainty_envelope_requires_4_rows")
            for row in upper:
                if not isinstance(row, dict):
                    errors.append("upper_band_uncertainty_envelope_row_not_object")
                    continue
                raw = row.get("uncertainty_envelope")
                if (
                    isinstance(raw, bool)
                    or not isinstance(raw, int)
                    or not SCALE_MIN <= raw <= SCALE_MAX
                ):
                    errors.append("upper_band_uncertainty_envelope_out_of_range")

        required_flags = {
            "historical_lane": True,
            "read_only": True,
            "master_wall_authoritative": True,
            "master_wall_mutated": False,
            "live_wall_mutated": False,
            "selection_enactment_gates_separate": True,
            "uncertainty_envelope_can_burst_selection_gate": False,
            "uncertainty_envelope_is_not_formal_wall_state": True,
            "model_output_is_source_evidence": False,
            "upper_band_diagnostic_only": True,
        }
        for key, expected in required_flags.items():
            if value.get(key) is not expected:
                errors.append(key + "_contract_mismatch")
        return errors

    def run(
        self,
        *,
        relation_id: str,
        request_id: str,
        source_ref: str = SOURCE_REF,
        note: str = "",
        actor: str = "simulator",
    ) -> dict[str, Any]:
        relation_id = self._clean(relation_id, 300)
        request_id = self._clean(request_id, 300)
        source_ref = self._clean(source_ref, 500)
        note = self._clean(note, 8000)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        if not request_id:
            raise ValueError(ERROR + ": request_id is required")
        if source_ref != SOURCE_REF:
            raise ValueError(
                ERROR
                + ": recovered Hydraulic Uncertainty Envelope source unavailable; "
                + "do not fabricate a replacement replay"
            )
        self.store.get_relation(relation_id)

        payload = _uncertainty_envelope_payload()
        errors = self._validate_payload(payload)
        if errors:
            raise RuntimeError(
                ERROR + ": recovered uncertainty_envelope payload invalid: "
                + ",".join(errors)
            )
        payload_hash = _sha(payload)
        if payload_hash != CANONICAL_UNCERTAINTY_ENVELOPE_PAYLOAD_SHA256:
            raise RuntimeError(ERROR + ": canonical uncertainty_envelope payload drift")

        daily = payload["daily_replay"]
        source_manifest = {
            "relation_id": relation_id,
            "request_id": request_id,
            "source_project": SOURCE_PROJECT,
            "source_ref": SOURCE_REF,
            "source_build": SOURCE_BUILD,
            "source_status": SOURCE_STATUS,
            "uncertainty_envelope_payload_sha256": payload_hash,
            "uncertainty_plus_minus": UNCERTAINTY_PLUS_MINUS,
            "replay_start_date": daily[0]["date"],
            "replay_end_date": daily[-1]["date"],
            "r_start_uncertainty_envelope": daily[0]["R_uncertainty_envelope"],
            "r_end_uncertainty_envelope": daily[-1]["R_uncertainty_envelope"],
            "s_start_uncertainty_envelope": daily[0]["S_uncertainty_envelope"],
            "s_end_uncertainty_envelope": daily[-1]["S_uncertainty_envelope"],
            "execution_contract": {
                "sensor_definition_preserved": True,
                "recovered_replay_values_preserved_exactly": True,
                "scale_0_1000_preserved": True,
                "working_uncertainty_plus_minus_80_preserved": True,
                "source_axial_80_recovered": True,
                "daily_half_width_is_source_annotation_only": True,
                "flow_scenario_not_source_reported": True,
                "confidence_distribution_recovered": False,
                "derived_scenarios_are_statistical_intervals": False,
                "historical_display_values_preserved": True,
                "new_live_coefficient_installed": False,
                "uncertainty_envelope_is_not_formal_wall_state": True,
                "master_wall_remains_authoritative": True,
                "master_wall_mutated": False,
                "live_wall_mutated": False,
                "selection_enactment_gates_separate": True,
                "uncertainty_envelope_can_burst_selection_gate": False,
                "model_output_is_source_evidence": False,
                "historical_lane_only": True,
                "cap209_pressure_claimed": False,
                "cap210_diameter_claimed": False,
                "cap211_strength_claimed": False,
                "cap212_qualified_flow_claimed": False,
            },
            "note": note,
        }
        manifest_hash = _sha(source_manifest)
        fingerprint = _sha(
            {
                "source_manifest_sha256": manifest_hash,
                "metadata": self._metadata(),
            }
        )

        with self.store.connect() as con:
            existing_row = con.execute(
                """
                SELECT * FROM hydraulic_uncertainty_envelope_receipts
                WHERE relation_id=? AND request_id=?
                """,
                (relation_id, request_id),
            ).fetchone()
        if existing_row is not None:
            existing = self._item(existing_row)
            if existing["receipt_fingerprint"] != fingerprint:
                raise ValueError(
                    ERROR
                    + ": request_id already has a different "
                    + "Hydraulic Uncertainty Envelope replay"
                )
            check = self.verify_receipt(existing["receipt_id"])
            if not check["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing Hydraulic Uncertainty Envelope receipt failed "
                    + "verification"
                )
            existing["verification"] = check
            existing["deduplicated"] = True
            return existing

        receipt_id = "hyd-uncertainty_envelope-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO hydraulic_uncertainty_envelope_receipts(
                    receipt_id,relation_id,request_id,source_project,
                    source_ref,source_build,source_status,
                    uncertainty_envelope_payload_json,uncertainty_envelope_payload_sha256,
                    uncertainty_plus_minus,replay_start_date,replay_end_date,
                    r_start_uncertainty_envelope,r_end_uncertainty_envelope,
                    s_start_uncertainty_envelope,s_end_uncertainty_envelope,
                    source_manifest_json,source_manifest_sha256,
                    receipt_fingerprint,note,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    receipt_id,
                    relation_id,
                    request_id,
                    SOURCE_PROJECT,
                    SOURCE_REF,
                    SOURCE_BUILD,
                    SOURCE_STATUS,
                    _json(payload),
                    payload_hash,
                    UNCERTAINTY_PLUS_MINUS,
                    daily[0]["date"],
                    daily[-1]["date"],
                    daily[0]["R_uncertainty_envelope"],
                    daily[-1]["R_uncertainty_envelope"],
                    daily[0]["S_uncertainty_envelope"],
                    daily[-1]["S_uncertainty_envelope"],
                    _json(source_manifest),
                    manifest_hash,
                    fingerprint,
                    note,
                    _now(),
                ),
            )
            self.store._audit(
                con,
                relation_id,
                "HYDRAULIC_UNCERTAINTY_ENVELOPE_CAP213",
                "hydraulic_uncertainty_envelope_receipt",
                receipt_id,
                actor=actor,
                payload={
                    "request_id": request_id,
                    "source_ref": SOURCE_REF,
                    "source_build": SOURCE_BUILD,
                    "source_status": SOURCE_STATUS,
                    "replay_start_date": daily[0]["date"],
                    "replay_end_date": daily[-1]["date"],
                    "uncertainty_plus_minus": UNCERTAINTY_PLUS_MINUS,
                    "historical_replay_only": True,
                    "live_uncertainty_envelope_recomputed": False,
                    "model_output_is_evidence": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM hydraulic_uncertainty_envelope_receipts
                WHERE receipt_id=?
                """,
                (receipt_id,),
            ).fetchone()
        item = self._item(row)
        item["deduplicated"] = False
        item["verification"] = self.verify_receipt(receipt_id)
        return item

    def list_receipts(
        self,
        relation_id: str,
        *,
        source_ref: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        source = self._clean(source_ref, 500) or None
        limit = max(1, min(500, int(limit)))
        sql = """
            SELECT * FROM hydraulic_uncertainty_envelope_receipts
            WHERE relation_id=?
        """
        params: list[Any] = [relation_id]
        if source is not None:
            sql += " AND source_ref=?"
            params.append(source)
        sql += " ORDER BY created_at DESC,receipt_id DESC LIMIT ?"
        params.append(limit)
        with self.store.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._item(row) for row in rows]

    def latest_receipt(
        self,
        relation_id: str,
        *,
        source_ref: str | None = None,
    ) -> dict[str, Any] | None:
        items = self.list_receipts(
            relation_id,
            source_ref=source_ref,
            limit=1,
        )
        return items[0] if items else None

    def verify_receipt(self, receipt_id: str) -> dict[str, Any]:
        receipt_id = self._clean(receipt_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM hydraulic_uncertainty_envelope_receipts
                WHERE receipt_id=?
                """,
                (receipt_id,),
            ).fetchone()
        if row is None:
            raise KeyError(receipt_id)
        item = self._item(row)
        manifest = item["source_manifest"]
        errors: list[str] = []

        checks = {
            "relation_id_mismatch": (
                item["relation_id"],
                manifest.get("relation_id"),
            ),
            "request_id_mismatch": (
                item["request_id"],
                manifest.get("request_id"),
            ),
            "source_project_mismatch": (
                item["source_project"],
                manifest.get("source_project"),
            ),
            "source_ref_mismatch": (
                item["source_ref"],
                manifest.get("source_ref"),
            ),
            "source_build_mismatch": (
                item["source_build"],
                manifest.get("source_build"),
            ),
            "source_status_mismatch": (
                item["source_status"],
                manifest.get("source_status"),
            ),
            "uncertainty_envelope_payload_sha256_manifest_mismatch": (
                item["uncertainty_envelope_payload_sha256"],
                manifest.get("uncertainty_envelope_payload_sha256"),
            ),
            "uncertainty_plus_minus_mismatch": (
                item["uncertainty_plus_minus"],
                manifest.get("uncertainty_plus_minus"),
            ),
            "replay_start_date_mismatch": (
                item["replay_start_date"],
                manifest.get("replay_start_date"),
            ),
            "replay_end_date_mismatch": (
                item["replay_end_date"],
                manifest.get("replay_end_date"),
            ),
            "r_start_uncertainty_envelope_mismatch": (
                item["r_start_uncertainty_envelope"],
                manifest.get("r_start_uncertainty_envelope"),
            ),
            "r_end_uncertainty_envelope_mismatch": (
                item["r_end_uncertainty_envelope"],
                manifest.get("r_end_uncertainty_envelope"),
            ),
            "s_start_uncertainty_envelope_mismatch": (
                item["s_start_uncertainty_envelope"],
                manifest.get("s_start_uncertainty_envelope"),
            ),
            "s_end_uncertainty_envelope_mismatch": (
                item["s_end_uncertainty_envelope"],
                manifest.get("s_end_uncertainty_envelope"),
            ),
            "note_mismatch": (
                item["note"],
                manifest.get("note"),
            ),
        }
        for error, (actual, expected) in checks.items():
            if actual != expected:
                errors.append(error)

        errors.extend(self._validate_payload(item["uncertainty_envelope_payload"]))
        payload_hash = _sha(item["uncertainty_envelope_payload"])
        if payload_hash != item["uncertainty_envelope_payload_sha256"]:
            errors.append("uncertainty_envelope_payload_sha256_mismatch")
        if payload_hash != CANONICAL_UNCERTAINTY_ENVELOPE_PAYLOAD_SHA256:
            errors.append("canonical_uncertainty_envelope_payload_mismatch")
        if _sha(manifest) != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")

        execution = manifest.get("execution_contract") or {}
        false_required = (
            "new_live_coefficient_installed",
            "confidence_distribution_recovered",
            "derived_scenarios_are_statistical_intervals",
            "master_wall_mutated",
            "live_wall_mutated",
            "uncertainty_envelope_can_burst_selection_gate",
            "model_output_is_source_evidence",
            "cap209_pressure_claimed",
            "cap210_diameter_claimed",
            "cap211_strength_claimed",
            "cap212_qualified_flow_claimed",
        )
        for key in false_required:
            if execution.get(key) is not False:
                errors.append(key + "_execution_contract_invalid")
        true_required = (
            "sensor_definition_preserved",
            "source_axial_80_recovered",
            "daily_half_width_is_source_annotation_only",
            "flow_scenario_not_source_reported",
            "historical_display_values_preserved",
            "recovered_replay_values_preserved_exactly",
            "scale_0_1000_preserved",
            "working_uncertainty_plus_minus_80_preserved",
            "uncertainty_envelope_is_not_formal_wall_state",
            "master_wall_remains_authoritative",
            "selection_enactment_gates_separate",
            "historical_lane_only",
        )
        for key in true_required:
            if execution.get(key) is not True:
                errors.append(key + "_execution_contract_invalid")

        expected_fingerprint = _sha(
            {
                "source_manifest_sha256": _sha(manifest),
                "metadata": self._metadata(),
            }
        )
        if expected_fingerprint != item["receipt_fingerprint"]:
            errors.append("receipt_fingerprint_mismatch")

        return {
            "ok": not errors,
            "schema": SCHEMA,
            "receipt_id": receipt_id,
            "errors": errors,
        }
