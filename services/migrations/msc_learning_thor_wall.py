"""Learning Thor exact wall/recalculation to immutable MSC migration snapshot."""
from __future__ import annotations

import re
from typing import Any

SCHEMA = "MSC-LEARNING-THOR-WALL-MATERIALIZATION-1.0"
CANDIDATE_SCHEMA = "MSC-LT-WALL-SNAPSHOT-CANDIDATE-1.0"
REPLAY_SCHEMA = "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0"

ARCHITECTURE_MAP = {
    "LT-MUAC-0.2": "MSC-MUAC-0.2",
    "LT-MUAC-0.3_R6": "MSC-MUAC-0.3_R6",
}
R_S_COORDS = ("traffic", "availability", "openness", "willingness", "selection")
RC_COORDS = ("cost", "reciprocity", "sustain", "initiation", "escalation")
UPPER_LEGACY = ("traffic", "availability", "openness", "willingness", "selection")
UPPER_R6 = (
    "traffic",
    "availability",
    "openness",
    "willingness",
    "behavioral_selection",
    "formal_selection",
)


def _clean(value: Any) -> str:
    return str(value or "").replace("\x60", "").strip()


def _number(value: str) -> int | float:
    n = float(value)
    return int(n) if n.is_integer() else n


def _vector(value: str) -> list[int | float] | None:
    parts = [item.strip() for item in str(value).split(",")]
    if not parts or any(not re.fullmatch(r"-?\d+(?:\.\d+)?", item) for item in parts):
        return None
    return [_number(item) for item in parts]


def _instant(value: str, fallback_date: str) -> str:
    text = _clean(value)
    found = re.search(
        r"(20\d\d-\d\d-\d\d)[ T](\d{1,2}):(\d{2})\s*(CDT|CST|[+-]\d\d:\d\d)?",
        text,
        flags=re.IGNORECASE,
    )
    if found:
        date, hour, minute, zone = found.groups()
        zone = (zone or "").upper()
        if zone == "CDT":
            suffix = "-05:00"
        elif zone == "CST":
            suffix = "-06:00"
        elif zone.startswith(("+", "-")):
            suffix = zone
        else:
            suffix = ""
        return f"{date}T{int(hour):02d}:{minute}:00{suffix}"
    found = re.search(r"20\d\d-\d\d-\d\d", text)
    return found.group(0) if found else fallback_date


def _state_region(text: str, role: str) -> str:
    if "## 1. Official current state" in text:
        value = text.split("## 1. Official current state", 1)[1]
        return value.split("## 2.", 1)[0]
    if role == "current_authoritative_seed" and "## 1. Current lower wall" in text:
        value = text.split("## 1. Current lower wall", 1)[1]
        return value.split("## 4.", 1)[0]
    if "## 16. Current full progression display" in text:
        value = text.split("## 16. Current full progression display", 1)[1]
        return value.split("## 17.", 1)[0]
    return text[:16000]


def _scalar(node: str, raw: str, role: str) -> dict[str, Any] | None:
    exact = _clean(raw)
    center = re.match(r"^(-?\d+(?:\.\d+)?)", exact)
    if not center:
        return None
    center_value = _number(center.group(1))
    tolerance_match = re.search(r"±\s*(\d+(?:\.\d+)?)", exact)
    tolerance = _number(tolerance_match.group(1)) if tolerance_match else None
    status = exact.split("/", 1)[1].strip() if "/" in exact else role
    return {
        "node_key": node,
        "coordinate_key": "value",
        "value": exact if node == "F" else center_value,
        "live_value": center_value,
        "tolerance": tolerance,
        "confidence": 1.0,
        "observability": "known",
        "source_type": "migration_frozen",
        "status": status[:100],
        "metadata": {
            "legacy_exact_value": exact,
            "numeric_mapping_guessed": False,
        },
    }


def extract_learning_thor_wall_candidate(
    text: str,
    *,
    relative_path: str,
) -> dict[str, Any] | None:
    path = str(relative_path or "").replace("\\", "/")
    if not any(token in path.lower() for token in ("wall", "recalculation")):
        return None
    if not isinstance(text, str) or not text.strip():
        return None

    status_match = re.search(
        r"(?mi)^\*\*Status:\*\*\s*(.+?)\s*$",
        text[:6000],
    )
    source_status = _clean(status_match.group(1)) if status_match else ""
    upper_status = source_status.upper()
    if "OFFICIAL CURRENT LIVE MASTER WALL" in upper_status:
        role = "current_authoritative_seed"
    elif "FORMAL RECALCULATION" in upper_status:
        role = "historical_recalculation"
    else:
        role = "historical_frozen"

    architecture_match = re.search(r"LT-MUAC-0\.3_R6|LT-MUAC-0\.2", text[:10000])
    legacy_architecture = architecture_match.group(0) if architecture_match else None
    architecture = ARCHITECTURE_MAP.get(legacy_architecture or "")

    date_match = re.search(r"20\d\d-\d\d-\d\d", path)
    if date_match is None:
        date_match = re.search(r"20\d\d-\d\d-\d\d", text[:2500])
    local_date = date_match.group(0) if date_match else ""

    horizon_match = re.search(
        r"(?mi)^\*\*(?:Effective source horizon|Formal source horizon|Source horizon):\*\*\s*(.+?)\s*$",
        text[:8000],
    )
    horizon_raw = _clean(horizon_match.group(1)) if horizon_match else ""
    horizon = _instant(horizon_raw, local_date) if horizon_raw else local_date

    missing: list[str] = []
    if not source_status:
        missing.append("source_status")
    if not local_date:
        missing.append("source_local_date")
    if not horizon:
        missing.append("source_horizon")
    if not architecture:
        missing.append("measurement_architecture")

    region = _state_region(text, role)
    coordinates: list[dict[str, Any]] = []
    invalid: list[str] = []
    seen: set[tuple[str, str]] = set()

    def add(item: dict[str, Any] | None) -> None:
        if not item:
            return
        key = (str(item["node_key"]).upper(), str(item["coordinate_key"]).lower())
        if key not in seen:
            seen.add(key)
            coordinates.append(item)

    for node in ("C", "F", "I", "CP", "Aff"):
        found = re.search(rf"(?mi)^\s*{re.escape(node)}\s+([^\n]+)$", region)
        if found:
            add(_scalar(node, found.group(1), role))

    vectors = re.findall(
        r"(?mi)^\s*(R|S|RC|DC_R6|REL_R6|GI_R6|CH_R6|DC_obs10|REL_obs10|GI_obs10|CH_obs10)"
        r"\s*(?:=)?\s*\[([^\]]+)\]",
        region,
    )
    for source_node, raw in vectors:
        values = _vector(raw)
        if values is None:
            invalid.append(source_node)
            continue
        upper = source_node.upper()
        if upper in {"R", "S"}:
            node, names = upper, R_S_COORDS
        elif upper == "RC":
            node, names = "RC", RC_COORDS
        else:
            node = upper.replace("_R6", "").replace("_OBS10", "")
            names = UPPER_R6 if architecture == "MSC-MUAC-0.3_R6" else UPPER_LEGACY
        if len(values) != len(names):
            invalid.append(source_node + ":shape")
            continue
        for name, value in zip(names, values):
            add({
                "node_key": node,
                "coordinate_key": name,
                "value": value,
                "live_value": value,
                "confidence": 1.0,
                "observability": "known",
                "source_type": "migration_frozen",
                "status": role,
                "metadata": {
                    "legacy_vector_label": source_node,
                    "numeric_mapping_guessed": False,
                },
            })

    for domain, raw in re.findall(
        r"\bE_(DC|REL|CH|R|S)\s*=\s*(-?\d+(?:\.\d+)?)",
        region,
        flags=re.IGNORECASE,
    ):
        value = _number(raw)
        add({
            "node_key": "E",
            "coordinate_key": domain.lower(),
            "value": value,
            "live_value": value,
            "confidence": 1.0,
            "observability": "known",
            "source_type": "migration_frozen",
            "status": role,
            "metadata": {
                "legacy_exact_field": "E_" + domain.upper(),
                "numeric_mapping_guessed": False,
            },
        })

    if not coordinates:
        missing.append("exact_coordinates")
    complete = not missing and not invalid
    return {
        "schema": CANDIDATE_SCHEMA,
        "status": "candidate_ready" if complete else "candidate_incomplete",
        "source_kind": "learning_thor_wall_or_recalculation",
        "relative_path": path,
        "source_status": source_status or None,
        "source_local_date": local_date or None,
        "source_horizon": horizon or None,
        "legacy_measurement_architecture": legacy_architecture,
        "measurement_architecture": architecture,
        "state_role": role,
        "usable_as_current_seed": bool(
            complete and role == "current_authoritative_seed"
        ),
        "coordinate_count": len(coordinates),
        "coordinates": coordinates,
        "missing_required": sorted(set(missing)),
        "invalid_required": sorted(set(invalid)),
        "owner_review_required": True,
        "immutable_after_import": True,
        "legacy_wall_claimed_native": False,
        "numeric_mapping_guessed": False,
        "candidate_or_floor_values_auto_installed": False,
        "calibration_decision_created": False,
    }


def materialize_learning_thor_wall_candidate(
    candidate: dict[str, Any],
    *,
    migration_store: Any,
    relational_store: Any,
    actor: str,
) -> dict[str, Any]:
    payload = candidate.get("payload") if isinstance(candidate.get("payload"), dict) else {}
    wall = payload.get("wall_candidate") if isinstance(payload.get("wall_candidate"), dict) else {}
    if payload.get("schema") != REPLAY_SCHEMA or wall.get("schema") != CANDIDATE_SCHEMA:
        return {"ok": True, "schema": SCHEMA, "status": "not_applicable", "materialized": False}
    if str(candidate.get("status") or "").strip().lower() != "approved":
        return {"ok": True, "schema": SCHEMA, "status": "waiting_owner_approval", "materialized": False}
    if wall.get("status") != "candidate_ready":
        return {
            "ok": False,
            "schema": SCHEMA,
            "status": "rejected_incomplete_wall",
            "materialized": False,
            "missing_required": wall.get("missing_required") or [],
            "invalid_required": wall.get("invalid_required") or [],
            "reason": "wall source lacks exact architecture/state semantics",
        }

    job_id = str(candidate.get("job_id") or "").strip()
    binding = migration_store.learning_thor_project_binding_for_job(job_id) or {}
    relation_id = str(binding.get("relation_id") or "").strip()
    if not relation_id:
        return {"ok": True, "schema": SCHEMA, "status": "waiting_project_binding", "materialized": False}

    artifact_id = str(candidate.get("artifact_id") or "").strip()
    revision = str(candidate.get("artifact_sha256") or "").strip().lower()
    if not artifact_id or len(revision) != 64:
        raise ValueError("wall candidate lacks artifact identity")

    item = relational_store.import_migration_wall_snapshot(
        relation_id=relation_id,
        source_ref=artifact_id,
        source_revision_id=revision,
        source_kind=str(wall.get("source_kind") or ""),
        source_status=str(wall.get("source_status") or ""),
        source_horizon=str(wall.get("source_horizon") or ""),
        source_local_date=str(wall.get("source_local_date") or ""),
        measurement_architecture=str(wall.get("measurement_architecture") or ""),
        state_role=str(wall.get("state_role") or ""),
        usable_as_current_seed=bool(wall.get("usable_as_current_seed")),
        coordinates=wall.get("coordinates") or [],
        metadata={
            "source_project": "Learning Thor",
            "source_name": candidate.get("source_name"),
            "relative_path": candidate.get("relative_path"),
            "job_id": job_id,
            "migration_plan_id": binding.get("plan_id"),
            "legacy_measurement_architecture": wall.get("legacy_measurement_architecture"),
            "owner_reviewed": True,
            "frozen_source_retained": True,
            "legacy_wall_claimed_native": False,
            "numeric_mapping_guessed": False,
            "candidate_or_floor_values_auto_installed": False,
            "calibration_decision_created": False,
        },
        actor=str(actor or "owner-admin"),
    )
    return {
        "ok": True,
        "schema": SCHEMA,
        "status": "materialized_migration_wall_snapshot",
        "materialized": True,
        "relation_id": relation_id,
        "snapshot_id": item.get("snapshot_id"),
        "migration_wall_import_id": item.get("import_id"),
        "state_role": item.get("state_role"),
        "usable_as_current_seed": bool(item.get("usable_as_current_seed")),
        "coordinate_count": len((item.get("snapshot") or {}).get("coordinates") or []),
        "deduplicated": bool(item.get("deduplicated")),
        "writes": {
            "migration_wall_snapshot": True,
            "native_snapshot_coordinates": True,
            "native_live_wall_claim": False,
            "calibration_decision": False,
            "gate_state": False,
        },
    }
