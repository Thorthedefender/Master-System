"""CAP-212 source-exact historical Qualified Flow sandbox replay.

Learning Thor Hydraulic 1000 Sandbox Replay 2026-09-20, build LT-HYD-1000-SBX-0.1.
Preserves all published read-only experimental 0–1000 flow values. The source's
explicit formula is Pressure * sqrt(Diameter * Strength) / 1000; no live-wall
or consent/selection change is authorized by this adapter. Source rounding
can differ slightly from nearest-integer evaluation of published sensor inputs.
CAP-209/210/211 input sensors and CAP-213 uncertainty remain distinct.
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


SCHEMA = "MSC-HYDRAULIC-QUALIFIED-FLOW-1.0"
ERROR = "MSC-HYDRAULIC-QUALIFIED-FLOW-001"
OUTPUT_SOURCE_TIER = "TIER3 / MODEL-DERIVED"
SOURCE_REF = "Hydraulic 1000 Sandbox Replay 2026-09-20"
SOURCE_BUILD = "LT-HYD-1000-SBX-0.1"
SOURCE_PROJECT = "Learning Thor"
SOURCE_STATUS = "HISTORICAL / EXPERIMENTAL / READ-ONLY"
SENSOR_DEFINITION = (
    "Qualified Flow = Pressure × sqrt(Diameter × Strength) / 1000."
)
UNCERTAINTY_PLUS_MINUS = 80
SCALE_MIN = 0
SCALE_MAX = 1000
SOURCE_FORMULA = "Pressure * sqrt(Diameter * Strength) / 1000"
FORMULA_DISPLAY_TOLERANCE = 1.0  # published integer display precision, not CAP-213 uncertainty

# Exact source Qualified Flow outputs. CAP-209/210/211 own input sensors;
# uncertainty-envelope interpretation belongs to CAP-213.
LEGACY_DAILY_QUALIFIED_FLOW: tuple[tuple[str, int, int], ...] = (
    ("2026-08-27", 134, 68),
    ("2026-08-28", 105, 50),
    ("2026-08-29", 87, 38),
    ("2026-08-30", 78, 30),
    ("2026-08-31", 51, 20),
    ("2026-09-01", 50, 18),
    ("2026-09-02", 50, 17),
    ("2026-09-03", 50, 16),
    ("2026-09-04", 50, 16),
    ("2026-09-05", 58, 18),
    ("2026-09-06", 120, 30),
    ("2026-09-07", 148, 47),
    ("2026-09-08", 146, 56),
    ("2026-09-09", 95, 37),
    ("2026-09-10", 127, 44),
    ("2026-09-11", 148, 47),
    ("2026-09-12", 219, 76),
    ("2026-09-13", 279, 103),
    ("2026-09-14", 331, 127),
    ("2026-09-15", 387, 152),
    ("2026-09-16", 418, 167),
    ("2026-09-17", 454, 185),
    ("2026-09-18", 502, 212),
    ("2026-09-19", 532, 230),
    ("2026-09-20", 565, 249),
)

LEGACY_UPPER_BAND_QUALIFIED_FLOW: tuple[tuple[str, int], ...] = (
    ("DC", 411),
    ("REL", 380),
    ("GI", 471),
    ("CH", 195),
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


def calculate_qualified_flow(pressure: float, diameter: float, strength: float) -> float:
    """Recovered equation, for explicit sandbox inputs only; no wall access."""
    for name, value in (("pressure", pressure), ("diameter", diameter), ("strength", strength)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(ERROR + ": " + name + " must be finite numeric")
        if not SCALE_MIN <= value <= SCALE_MAX:
            raise ValueError(ERROR + ": " + name + " outside recovered sensor axis")
    return pressure * math.sqrt(diameter * strength) / 1000.0


def _source_formula_discrepancies() -> list[dict[str, Any]]:
    """Check all 54 input/output pairs without altering original display values."""
    columns = (LEGACY_DAILY_PRESSURE, LEGACY_DAILY_DIAMETER, LEGACY_DAILY_STRENGTH, LEGACY_DAILY_QUALIFIED_FLOW)
    if any(len(column) != 25 for column in columns):
        raise RuntimeError(ERROR + ": incomplete hydraulic daily sensor evidence")
    mismatches: list[dict[str, Any]] = []
    for pressure, diameter, strength, flow in zip(*columns):
        if not (pressure[0] == diameter[0] == strength[0] == flow[0]):
            raise RuntimeError(ERROR + ": misaligned hydraulic replay dates")
        for i, lane in ((1, "R"), (2, "S")):
            computed = calculate_qualified_flow(pressure[i], diameter[i], strength[i])
            if abs(computed - flow[i]) > FORMULA_DISPLAY_TOLERANCE:
                raise RuntimeError(ERROR + ": daily replay exceeds source formula display tolerance")
            if round(computed) != flow[i]:
                mismatches.append({"date": flow[0], "lane": lane, "displayed": flow[i], "nearest_integer_formula": round(computed)})
    upper_maps = [dict(col) for col in (LEGACY_UPPER_BAND_PRESSURE, LEGACY_UPPER_BAND_DIAMETER, LEGACY_UPPER_BAND_STRENGTH, LEGACY_UPPER_BAND_QUALIFIED_FLOW)]
    if any(set(m) != {"DC", "REL", "GI", "CH"} for m in upper_maps):
        raise RuntimeError(ERROR + ": misaligned hydraulic upper-band source domains")
    for domain in ("DC", "REL", "GI", "CH"):
        computed = calculate_qualified_flow(upper_maps[0][domain], upper_maps[1][domain], upper_maps[2][domain])
        if abs(computed - upper_maps[3][domain]) > FORMULA_DISPLAY_TOLERANCE:
            raise RuntimeError(ERROR + ": upper-band replay exceeds source formula display tolerance")
        if round(computed) != upper_maps[3][domain]:
            mismatches.append({"domain": domain, "displayed": upper_maps[3][domain], "nearest_integer_formula": round(computed)})
    return mismatches


def _qualified_flow_payload() -> dict[str, Any]:
    daily = [
        {
            "date": date,
            "R_qualified_flow": r_qualified_flow,
            "S_qualified_flow": s_qualified_flow,
        }
        for date, r_qualified_flow, s_qualified_flow in LEGACY_DAILY_QUALIFIED_FLOW
    ]
    upper = [
        {"domain": domain, "qualified_flow": qualified_flow}
        for domain, qualified_flow in LEGACY_UPPER_BAND_QUALIFIED_FLOW
    ]
    return {
        "source_project": SOURCE_PROJECT,
        "source_ref": SOURCE_REF,
        "source_build": SOURCE_BUILD,
        "source_status": SOURCE_STATUS,
        "sensor": "Qualified Flow",
        "sensor_definition": SENSOR_DEFINITION,
        "scale": {"minimum": SCALE_MIN, "maximum": SCALE_MAX},
        "working_calibration": {
            "type": "TAPED_SENSOR",
            "approximate_plus_minus": UNCERTAINTY_PLUS_MINUS,
            "units": "hydraulic_qualified_flow_points",
        },
        "coefficient_status": "EXPLICIT_FORMULA_RECOVERED",
        "source_formula": SOURCE_FORMULA,
        "display_tolerance_not_uncertainty": FORMULA_DISPLAY_TOLERANCE,
        "nearest_integer_formula_discrepancies": _source_formula_discrepancies(),
        "live_recomputation_status": "SANDBOX_INPUTS_ONLY_NO_LIVE_PROJECTION",
        "daily_replay": daily,
        "upper_band_replay": upper,
        "upper_band_flow_is_upstream_diagnostic": True,
        "historical_lane": True,
        "read_only": True,
        "master_wall_authoritative": True,
        "master_wall_mutated": False,
        "live_wall_mutated": False,
        "selection_enactment_gates_separate": True,
        "qualified_flow_can_burst_selection_gate": False,
        "qualified_flow_can_increase_while_center_holds": True,
        "model_output_is_source_evidence": False,
    }


CANONICAL_QUALIFIED_FLOW_PAYLOAD_SHA256 = _sha(_qualified_flow_payload())


class HydraulicQualifiedFlowEngine:
    """Persist and verify the recovered CAP-212 hydraulic qualified_flow replay."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS hydraulic_qualified_flow_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    source_project TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_build TEXT NOT NULL,
                    source_status TEXT NOT NULL,
                    qualified_flow_payload_json TEXT NOT NULL,
                    qualified_flow_payload_sha256 TEXT NOT NULL,
                    uncertainty_plus_minus INTEGER NOT NULL,
                    replay_start_date TEXT NOT NULL,
                    replay_end_date TEXT NOT NULL,
                    r_start_qualified_flow INTEGER NOT NULL,
                    r_end_qualified_flow INTEGER NOT NULL,
                    s_start_qualified_flow INTEGER NOT NULL,
                    s_end_qualified_flow INTEGER NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    receipt_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,request_id)
                );
                CREATE INDEX IF NOT EXISTS idx_hydraulic_qualified_flow_scope
                    ON hydraulic_qualified_flow_receipts(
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
            "source_capability": "CAP-212",
            "audit_unit": "LT-AUDIT-MIG-212",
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
            "coefficient_formula_recovered": True,
            "explicit_source_formula": SOURCE_FORMULA,
            "display_tolerance_not_uncertainty": FORMULA_DISPLAY_TOLERANCE,
            "new_live_coefficient_installed": False,
            "historical_replay_only": True,
            "cap_209_pressure_claimed_here": False,
            "cap_210_diameter_claimed_here": False,
            "cap_211_strength_claimed_here": False,
            "cap_213_uncertainty_envelope_claimed_here": False,
            "automatic_parent_simulation_materialization": False,
        }

    @staticmethod
    def _authority() -> dict[str, Any]:
        return {
            "output_source_tier": OUTPUT_SOURCE_TIER,
            "qualified_flow_output_is_source_evidence": False,
            "qualified_flow_moves_formal_state": False,
            "qualified_flow_mutates_source_state": False,
            "qualified_flow_mutates_live_state": False,
            "qualified_flow_mutates_counterpart_state": False,
            "qualified_flow_mutates_relationship_state": False,
            "qualified_flow_mutates_master_wall": False,
            "qualified_flow_mutates_live_wall": False,
            "qualified_flow_mutates_gates": False,
            "qualified_flow_mutates_consent": False,
            "qualified_flow_promotes_profile": False,
            "qualified_flow_executes_behavior": False,
            "qualified_flow_can_override_selection_gate": False,
            "qualified_flow_can_override_enactment_gate": False,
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
        item["qualified_flow_payload"] = self._decode(
            item.pop("qualified_flow_payload_json"), {}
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
        item["live_qualified_flow_recomputed"] = False
        item["formula_status"] = "EXPLICIT FORMULA RECOVERED / HISTORICAL SANDBOX ONLY"
        item["formal_state_mutated"] = False
        item["live_state_mutated"] = False
        item["profile_promoted"] = False
        item["automatic_behavior_executed"] = False
        return item

    @staticmethod
    def _validate_payload(value: Any) -> list[str]:
        errors: list[str] = []
        if not isinstance(value, dict):
            return ["qualified_flow_payload_not_object"]
        if value.get("source_project") != SOURCE_PROJECT:
            errors.append("source_project_mismatch")
        if value.get("source_ref") != SOURCE_REF:
            errors.append("source_ref_mismatch")
        if value.get("source_build") != SOURCE_BUILD:
            errors.append("source_build_mismatch")
        if value.get("source_status") != SOURCE_STATUS:
            errors.append("source_status_mismatch")
        if value.get("sensor") != "Qualified Flow":
            errors.append("sensor_name_mismatch")
        if value.get("sensor_definition") != SENSOR_DEFINITION:
            errors.append("sensor_definition_mismatch")
        if value.get("scale") != {
            "minimum": SCALE_MIN,
            "maximum": SCALE_MAX,
        }:
            errors.append("qualified_flow_scale_mismatch")
        calibration = value.get("working_calibration") or {}
        if calibration.get("type") != "TAPED_SENSOR":
            errors.append("working_calibration_type_mismatch")
        if (
            calibration.get("approximate_plus_minus")
            != UNCERTAINTY_PLUS_MINUS
        ):
            errors.append("working_uncertainty_mismatch")
        if value.get("coefficient_status") != "EXPLICIT_FORMULA_RECOVERED":
            errors.append("coefficient_status_mismatch")
        if (
            value.get("live_recomputation_status")
            != "SANDBOX_INPUTS_ONLY_NO_LIVE_PROJECTION"
        ):
            errors.append("live_recomputation_status_mismatch")

        if value.get("source_formula") != SOURCE_FORMULA:
            errors.append("source_formula_mismatch")
        if value.get("display_tolerance_not_uncertainty") != FORMULA_DISPLAY_TOLERANCE:
            errors.append("formula_display_tolerance_mismatch")
        if value.get("nearest_integer_formula_discrepancies") != _source_formula_discrepancies():
            errors.append("source_formula_discrepancies_mismatch")

        daily = value.get("daily_replay")
        expected_daily = _qualified_flow_payload()["daily_replay"]
        if daily != expected_daily:
            errors.append("daily_qualified_flow_replay_mismatch")
        if isinstance(daily, list):
            if len(daily) != 25:
                errors.append("daily_qualified_flow_replay_requires_25_rows")
            for row in daily:
                if not isinstance(row, dict):
                    errors.append("daily_qualified_flow_row_not_object")
                    continue
                for key in ("R_qualified_flow", "S_qualified_flow"):
                    raw = row.get(key)
                    if (
                        isinstance(raw, bool)
                        or not isinstance(raw, int)
                        or not SCALE_MIN <= raw <= SCALE_MAX
                    ):
                        errors.append(key + "_out_of_range")

        upper = value.get("upper_band_replay")
        expected_upper = _qualified_flow_payload()["upper_band_replay"]
        if upper != expected_upper:
            errors.append("upper_band_qualified_flow_replay_mismatch")
        if isinstance(upper, list):
            if len(upper) != 4:
                errors.append("upper_band_qualified_flow_requires_4_rows")
            for row in upper:
                if not isinstance(row, dict):
                    errors.append("upper_band_qualified_flow_row_not_object")
                    continue
                raw = row.get("qualified_flow")
                if (
                    isinstance(raw, bool)
                    or not isinstance(raw, int)
                    or not SCALE_MIN <= raw <= SCALE_MAX
                ):
                    errors.append("upper_band_qualified_flow_out_of_range")

        required_flags = {
            "historical_lane": True,
            "read_only": True,
            "master_wall_authoritative": True,
            "master_wall_mutated": False,
            "live_wall_mutated": False,
            "selection_enactment_gates_separate": True,
            "qualified_flow_can_burst_selection_gate": False,
            "qualified_flow_can_increase_while_center_holds": True,
            "model_output_is_source_evidence": False,
            "upper_band_flow_is_upstream_diagnostic": True,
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
                + ": recovered Hydraulic Qualified Flow source unavailable; "
                + "do not fabricate a replacement replay"
            )
        self.store.get_relation(relation_id)

        payload = _qualified_flow_payload()
        errors = self._validate_payload(payload)
        if errors:
            raise RuntimeError(
                ERROR + ": recovered qualified_flow payload invalid: "
                + ",".join(errors)
            )
        payload_hash = _sha(payload)
        if payload_hash != CANONICAL_QUALIFIED_FLOW_PAYLOAD_SHA256:
            raise RuntimeError(ERROR + ": canonical qualified_flow payload drift")

        daily = payload["daily_replay"]
        source_manifest = {
            "relation_id": relation_id,
            "request_id": request_id,
            "source_project": SOURCE_PROJECT,
            "source_ref": SOURCE_REF,
            "source_build": SOURCE_BUILD,
            "source_status": SOURCE_STATUS,
            "qualified_flow_payload_sha256": payload_hash,
            "uncertainty_plus_minus": UNCERTAINTY_PLUS_MINUS,
            "replay_start_date": daily[0]["date"],
            "replay_end_date": daily[-1]["date"],
            "r_start_qualified_flow": daily[0]["R_qualified_flow"],
            "r_end_qualified_flow": daily[-1]["R_qualified_flow"],
            "s_start_qualified_flow": daily[0]["S_qualified_flow"],
            "s_end_qualified_flow": daily[-1]["S_qualified_flow"],
            "execution_contract": {
                "sensor_definition_preserved": True,
                "recovered_replay_values_preserved_exactly": True,
                "scale_0_1000_preserved": True,
                "working_uncertainty_plus_minus_80_preserved": True,
                "coefficient_formula_recovered": True,
                "explicit_source_formula_preserved": True,
                "historical_display_values_preserved": True,
                "new_live_coefficient_installed": False,
                "qualified_flow_can_increase_while_center_holds": True,
                "master_wall_remains_authoritative": True,
                "master_wall_mutated": False,
                "live_wall_mutated": False,
                "selection_enactment_gates_separate": True,
                "qualified_flow_can_burst_selection_gate": False,
                "model_output_is_source_evidence": False,
                "historical_lane_only": True,
                "cap209_pressure_claimed": False,
                "cap210_diameter_claimed": False,
                "cap211_strength_claimed": False,
                "cap213_uncertainty_envelope_claimed": False,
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
                SELECT * FROM hydraulic_qualified_flow_receipts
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
                    + "Hydraulic Qualified Flow replay"
                )
            check = self.verify_receipt(existing["receipt_id"])
            if not check["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing Hydraulic Qualified Flow receipt failed "
                    + "verification"
                )
            existing["verification"] = check
            existing["deduplicated"] = True
            return existing

        receipt_id = "hyd-qualified_flow-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO hydraulic_qualified_flow_receipts(
                    receipt_id,relation_id,request_id,source_project,
                    source_ref,source_build,source_status,
                    qualified_flow_payload_json,qualified_flow_payload_sha256,
                    uncertainty_plus_minus,replay_start_date,replay_end_date,
                    r_start_qualified_flow,r_end_qualified_flow,
                    s_start_qualified_flow,s_end_qualified_flow,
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
                    daily[0]["R_qualified_flow"],
                    daily[-1]["R_qualified_flow"],
                    daily[0]["S_qualified_flow"],
                    daily[-1]["S_qualified_flow"],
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
                "HYDRAULIC_QUALIFIED_FLOW_CAP212",
                "hydraulic_qualified_flow_receipt",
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
                    "live_qualified_flow_recomputed": False,
                    "model_output_is_evidence": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM hydraulic_qualified_flow_receipts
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
            SELECT * FROM hydraulic_qualified_flow_receipts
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
                SELECT * FROM hydraulic_qualified_flow_receipts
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
            "qualified_flow_payload_sha256_manifest_mismatch": (
                item["qualified_flow_payload_sha256"],
                manifest.get("qualified_flow_payload_sha256"),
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
            "r_start_qualified_flow_mismatch": (
                item["r_start_qualified_flow"],
                manifest.get("r_start_qualified_flow"),
            ),
            "r_end_qualified_flow_mismatch": (
                item["r_end_qualified_flow"],
                manifest.get("r_end_qualified_flow"),
            ),
            "s_start_qualified_flow_mismatch": (
                item["s_start_qualified_flow"],
                manifest.get("s_start_qualified_flow"),
            ),
            "s_end_qualified_flow_mismatch": (
                item["s_end_qualified_flow"],
                manifest.get("s_end_qualified_flow"),
            ),
            "note_mismatch": (
                item["note"],
                manifest.get("note"),
            ),
        }
        for error, (actual, expected) in checks.items():
            if actual != expected:
                errors.append(error)

        errors.extend(self._validate_payload(item["qualified_flow_payload"]))
        payload_hash = _sha(item["qualified_flow_payload"])
        if payload_hash != item["qualified_flow_payload_sha256"]:
            errors.append("qualified_flow_payload_sha256_mismatch")
        if payload_hash != CANONICAL_QUALIFIED_FLOW_PAYLOAD_SHA256:
            errors.append("canonical_qualified_flow_payload_mismatch")
        if _sha(manifest) != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")

        execution = manifest.get("execution_contract") or {}
        false_required = (
            "new_live_coefficient_installed",
            "master_wall_mutated",
            "live_wall_mutated",
            "qualified_flow_can_burst_selection_gate",
            "model_output_is_source_evidence",
            "cap209_pressure_claimed",
            "cap210_diameter_claimed",
            "cap211_strength_claimed",
            "cap213_uncertainty_envelope_claimed",
        )
        for key in false_required:
            if execution.get(key) is not False:
                errors.append(key + "_execution_contract_invalid")
        true_required = (
            "sensor_definition_preserved",
            "coefficient_formula_recovered",
            "explicit_source_formula_preserved",
            "historical_display_values_preserved",
            "recovered_replay_values_preserved_exactly",
            "scale_0_1000_preserved",
            "working_uncertainty_plus_minus_80_preserved",
            "qualified_flow_can_increase_while_center_holds",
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
