"""GAP-011: compare captured numerical golden fixtures, not reconstruct formulas.

Caller supplies independently reviewed historical and native replay captures.
No execution, external I/O, state mutation or calibration promotion.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from decimal import Decimal, localcontext
from typing import Any

SCHEMA = "MSC-NUMERIC-GOLDEN-REPLAY-COMPARISON-1.0"
MANIFEST_SCHEMA = "MSC-NUMERIC-GOLDEN-REPLAY-MANIFEST-1.0"
_SHA = re.compile(r"[0-9a-f]{64}")
_DECIMAL = re.compile(r"-?[0-9]{1,24}(?:\.[0-9]{1,24})?")
_MAX_ROWS = 10000
_MAX_METRICS = 100
_BINDINGS = ("calibration_version", "semantic_schema", "input_sha256",
             "replay_horizon")


def _text(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value.strip() or value != value.strip()
            or len(value) > 1000 or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError("GAP-011 invalid " + field)
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA.fullmatch(value):
        raise ValueError("GAP-011 invalid " + field)
    return value


def _time(value: Any, field: str) -> datetime:
    value = _text(value, field)
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError("timezone required")
        return stamp.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise ValueError("GAP-011 invalid " + field) from exc


def _number(value: Any) -> Decimal:
    if not isinstance(value, str) or not _DECIMAL.fullmatch(value):
        raise ValueError("GAP-011 requires bounded finite decimal strings")
    return Decimal(value)


def _row(row: Any, golden: bool) -> dict[str, Any]:
    fields = {"fixture_id", "calibration_version", "semantic_schema",
              "input_sha256", "replay_horizon", "event_time",
              "available_at", "source_ref", "metrics"}
    if not golden:
        fields.add("native_build_sha256")
    if not isinstance(row, dict) or set(row) != fields:
        raise ValueError("GAP-011 invalid fixture envelope")
    out = {k: _text(row[k], k) for k in
           ("fixture_id", "calibration_version", "semantic_schema", "source_ref")}
    out["input_sha256"] = _digest(row["input_sha256"], "input digest")
    for k in ("replay_horizon", "event_time", "available_at"):
        out[k] = _time(row[k], k).isoformat()
    if _time(out["available_at"], "available_at") < _time(out["event_time"], "event_time"):
        raise ValueError("GAP-011 availability precedes event")
    if not golden:
        out["native_build_sha256"] = _digest(row["native_build_sha256"], "build digest")
    metrics = row["metrics"]
    if not isinstance(metrics, dict) or not metrics or len(metrics) > _MAX_METRICS:
        raise ValueError("GAP-011 requires bounded nonempty metrics")
    normalized = {}
    for key, metric in metrics.items():
        key = _text(key, "metric key")
        if golden:
            if not isinstance(metric, dict) or set(metric) != {
                "expected", "absolute_tolerance", "tolerance_ref"
            }:
                raise ValueError("GAP-011 requires explicit golden metric tolerance")
            expected = _number(metric["expected"])
            tolerance = _number(metric["absolute_tolerance"])
            if tolerance < 0:
                raise ValueError("GAP-011 negative tolerance")
            normalized[key] = {"expected": str(expected),
                               "absolute_tolerance": str(tolerance),
                               "tolerance_ref": _text(metric["tolerance_ref"], "tolerance reference")}
        else:
            normalized[key] = str(_number(metric))
    out["metrics"] = normalized
    return out


def _manifest(value: Any, golden: bool) -> tuple[dict | None, dict]:
    if value is None:
        return None, {}
    role = "HISTORICAL_GOLDEN" if golden else "NATIVE_REPLAY_CAPTURE"
    if not isinstance(value, dict) or set(value) != {
        "schema", "role", "project_id", "capture_ref", "fixtures"
    } or value["schema"] != MANIFEST_SCHEMA or value["role"] != role:
        raise ValueError("GAP-011 invalid manifest envelope")
    project = _text(value["project_id"], "project ID")
    ref = _text(value["capture_ref"], "capture reference")
    if not isinstance(value["fixtures"], list) or len(value["fixtures"]) > _MAX_ROWS:
        raise ValueError("GAP-011 invalid fixture count")
    rows = {}
    for item in value["fixtures"]:
        row = _row(item, golden)
        key = row["fixture_id"]
        if key in rows:
            raise ValueError("GAP-011 duplicate fixture ID")
        rows[key] = row
    canonical = {"schema": MANIFEST_SCHEMA, "role": role, "project_id": project,
                 "capture_ref": ref, "fixtures": [rows[k] for k in sorted(rows)]}
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=True, allow_nan=False).encode("utf-8")
    return {"project_id": project, "capture_ref": ref, "fixture_count": len(rows),
            "manifest_claim_sha256": hashlib.sha256(encoded).hexdigest()}, rows


def _compare(key: str, golden: dict | None, native: dict | None,
             build: str | None) -> dict[str, Any]:
    out = {"fixture_id": key, "status": "UNKNOWN_MISSING_CAPTURE", "metrics": []}
    if golden is None or native is None:
        return out
    out["calibration_version"] = golden["calibration_version"]
    if any(golden[k] != native[k] for k in (*_BINDINGS, "event_time", "available_at")):
        out["status"] = "SOURCE_BINDING_CONFLICT"
        return out
    if build is None or native["native_build_sha256"] != build:
        out["status"] = "NATIVE_BUILD_UNBOUND_OR_CONFLICT"
        return out
    horizon = _time(golden["replay_horizon"], "replay_horizon")
    if _time(golden["event_time"], "event_time") > horizon or _time(golden["available_at"], "available_at") > horizon:
        out["status"] = "OUTSIDE_HISTORICAL_HORIZON"
        return out
    if set(golden["metrics"]) != set(native["metrics"]):
        out["status"] = "METRIC_SCOPE_CONFLICT"
        return out
    # At most 24 digits on either side of the decimal point, plus carry.
    with localcontext() as ctx:
        ctx.prec = 64
        for metric, expectation in sorted(golden["metrics"].items()):
            expected = Decimal(expectation["expected"])
            observed = Decimal(native["metrics"][metric])
            tolerance = Decimal(expectation["absolute_tolerance"])
            drift = abs(observed - expected)
            out["metrics"].append({
                "metric_key": metric, "absolute_drift": str(drift),
                "absolute_tolerance": str(tolerance),
                "tolerance_ref": expectation["tolerance_ref"],
                "status": "WITHIN_TOLERANCE" if drift <= tolerance else "NUMERIC_DRIFT",
            })
    out["status"] = ("CAPTURED_METRICS_WITHIN_TOLERANCE" if all(
        m["status"] == "WITHIN_TOLERANCE" for m in out["metrics"])
        else "CAPTURED_NUMERIC_DRIFT")
    return out


def compare_numeric_golden_replay(*, golden_manifest: dict | None = None,
                                  native_manifest: dict | None = None,
                                  expected_native_build_sha256: str | None = None) -> dict[str, Any]:
    """Compare supplied metrics under explicit tolerances; do not run a replay."""
    build = None if expected_native_build_sha256 is None else _digest(
        expected_native_build_sha256, "expected native build")
    gmeta, golden = _manifest(golden_manifest, True)
    nmeta, native = _manifest(native_manifest, False)
    if gmeta and nmeta and gmeta["project_id"] != nmeta["project_id"]:
        raise ValueError("GAP-011 cross-project comparison forbidden")
    rows = [_compare(key, golden.get(key), native.get(key), build)
            for key in sorted(golden.keys() | native.keys())]
    passed = sum(r["status"] == "CAPTURED_METRICS_WITHIN_TOLERANCE" for r in rows)
    failed = sum(r["status"] == "CAPTURED_NUMERIC_DRIFT" for r in rows)
    return {
        "schema": SCHEMA, "gap_status": "OPEN_NUMERIC_FORMULA_PARITY_LIMITATION",
        "golden_inventory": gmeta, "native_inventory": nmeta,
        "expected_native_build_sha256": build,
        "comparisons": rows, "within_tolerance_fixture_count": passed,
        "numeric_drift_fixture_count": failed,
        "unresolved_fixture_count": len(rows) - passed - failed,
        "all_supplied_fixtures_within_tolerance": bool(rows) and passed == len(rows),
        "source_authenticity_verified": False,
        "input_identity_verified": False, "native_build_identity_verified": False,
        "tolerance_authority_verified": False, "historical_coverage_verified": False,
        "replay_executed": False, "formula_reconstructed": False,
        "numeric_formula_parity_verified": False,
        "calibration_promotion_eligible": False, "calibration_promoted": False,
    }
