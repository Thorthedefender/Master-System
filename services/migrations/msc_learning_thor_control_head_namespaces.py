"""LT-FS02-REBASE-005: source-declared head namespaces, not native promotion.

The GE EOD/measurement lane and the simulator's controlling protocol and
action-calibration lanes are independent. This offline assessor never calls a
native resolver, imports a profile, runs a simulator or writes a head.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime
from typing import Any, Mapping

SCHEMA = "MSC-LT-CONTROL-HEAD-NAMESPACES-1.0"
ERROR = "MSC-LT-REBASE-005"
ROOT = "/Learning Thor/"
PATHS = {
    "ge": ROOT + "Growth Engine Runtime/State/GE_Current_Heads.json",
    "protocol": ROOT + "Protocols/Learning_Thor_Naughty_Test_Protocol_v3.1_COMPLETE.md",
    "simulator": ROOT + "Protocols/Learning_Thor_Simulator_V3.1_COMPLETE_2026-09-30.md",
    "calibration": ROOT + "Protocols/Learning_Thor_RS_Action_Threshold_Calibration_v1.1_DUAL_TIMELINE.md",
    "replay": ROOT + "Protocols/Learning_Thor_Naughty_Test_Timeline_Replay_Integration_v3.1.md",
}
MAX_BYTES = 2 * 1024 * 1024
FIELDS = {
    "protocol": ("Protocol ID", "Calibration", "Supersedes", "Status"),
    "simulator": ("Build", "Protocol", "Calibration", "Timeline replay", "Status"),
    "calibration": ("Calibration ID", "Status"),
    "replay": ("Integration ID", "Protocol target", "Simulator target",
               "Calibration target", "Status"),
}
EXPECTED = {
    "protocol": {"Protocol ID": "LT-NT-3.1",
                 "Calibration": "LT-RS-CAL-1.1-DUAL-TIMELINE",
                 "Supersedes": "LT-NT-3.0 for future full runs",
                 "Status": "COMPLETE / DUAL-TIMELINE-REPLAY REQUIRED"},
    "simulator": {"Build": "V3.1-COMPLETE", "Protocol": "LT-NT-3.1",
                  "Calibration": "LT-RS-CAL-1.1-DUAL-TIMELINE",
                  "Timeline replay": "LT-NT-TIMELINE-REPLAY-1.0",
                  "Status": "READY / DUAL-TIMELINE INTEGRATED / NOT YET RUN"},
    "calibration": {"Calibration ID": "LT-RS-CAL-1.1-DUAL-TIMELINE",
                    "Status": "TIMELINE-INTEGRATED / POSTERIOR NOT YET COMPILED"},
    "replay": {"Integration ID": "LT-NT-TIMELINE-REPLAY-1.0",
               "Protocol target": "LT-NT-3.1", "Simulator target": "V3.1-COMPLETE",
               "Calibration target": "LT-RS-CAL-1.1-DUAL-TIMELINE",
               "Status": "ACTIVE / DUAL-TIMELINE REQUIRED BEFORE MONTE CARLO"},
}
# These are distinct owners even where source filenames or dates coincide.
NAMESPACES = {
    "ge.runtime": "Growth Engine / native CurrentHeadResolver",
    "ge.measurement_calibration": "Growth Engine / native measurement overlay",
    "simulator.protocol": "Simulator / protocol lineage",
    "simulator.build": "Simulator / build lineage",
    "simulator.action_calibration": "Calibration / R-S action threshold lineage",
    "simulator.timeline_replay": "Simulator / timeline replay lineage",
}


def _fail(message: str) -> ValueError:
    return ValueError(ERROR + ": " + message)


def _unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise _fail("duplicate JSON key")
        out[key] = value
    return out


def _bounded(value: Any) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 300:
        raise _fail("missing or invalid declaration")
    return value.strip()


def _ge(text: str) -> dict[str, Any]:
    try:
        data = json.loads(text, object_pairs_hook=_unique)
    except json.JSONDecodeError as exc:
        raise _fail("invalid GE JSON") from exc
    if not isinstance(data, dict) or data.get("schema") != "LT-GE-CURRENT-HEADS-1.1":
        raise _fail("unexpected GE source schema")
    def obj(key):
        value = data.get(key)
        if not isinstance(value, dict):
            raise _fail("missing GE head " + key)
        return value
    formal = obj("formal_eod_head")
    timeline = obj("current_timeline_head")
    eod_date = _bounded(formal.get("date"))
    as_of = _bounded(data.get("as_of_local_date"))
    horizon = _bounded(formal.get("source_horizon"))
    try:
        date.fromisoformat(as_of)
        date.fromisoformat(eod_date)
        dt = datetime.fromisoformat(horizon)
    except ValueError as exc:
        raise _fail("invalid GE date or horizon") from exc
    if (dt.utcoffset() is None or as_of != eod_date or
            dt.date().isoformat() != eod_date or timeline.get("date") != eod_date or
            timeline.get("ingested_horizon") != horizon):
        raise _fail("inconsistent GE EOD and timeline boundary")
    def version(key):
        item = obj(key)
        return {"version": _bounded(item.get("version")),
                "status": _bounded(item.get("status"))}
    return {
        "as_of_local_date": as_of, "formal_eod_date": eod_date,
        "source_horizon": horizon,
        "legacy_measurement_architecture": _bounded(formal.get("measurement_architecture")),
        "measurement_calibration": version("mid_upper_calibration_head"),
        "legacy_simulator_pointer": version("active_simulator"),
        "legacy_action_calibration_pointer": version("active_action_calibration"),
    }


def _markdown(kind: str, text: str) -> dict[str, str]:
    fields = {}
    # Read only exact labelled declarations, not narrative, run outputs or dates.
    for match in re.finditer(r"^\*\*([^:\n]+):\*\*[ \t]*(.+?)[ \t]*$", text, re.M):
        key, value = match.groups()
        if key not in FIELDS[kind]:
            continue
        if key in fields:
            raise _fail("duplicate " + kind + " declaration")
        value = value.strip()
        # A labelled value can contain a single inline code identifier plus
        # qualifier text. Remove only the Markdown code delimiters.
        fields[key] = _bounded(value.replace("\x60", ""))
    if set(fields) != set(FIELDS[kind]):
        raise _fail("incomplete " + kind + " declaration")
    return fields


def _record(lock: Mapping[str, Any], path: str) -> Mapping[str, Any]:
    rows = lock.get("records")
    if not isinstance(rows, list):
        raise _fail("invalid inventory")
    matches = [r for r in rows if isinstance(r, Mapping) and r.get("path") == path]
    if len(matches) != 1:
        raise _fail("ambiguous or missing inventory path")
    return matches[0]


def _observe(kind, document, record):
    if document is None:
        return {"available": False, "status": "SOURCE_MISSING", "claims": None}
    if not isinstance(document, Mapping):
        raise _fail("invalid source descriptor")
    if document.get("path") != PATHS[kind]:
        raise _fail("source path/namespace mismatch")
    file_id = _bounded(document.get("file_id"))
    version = document.get("version_id")
    if version is not None:
        _bounded(version)
    raw = document.get("bytes")
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_BYTES:
        raise _fail("source bytes missing or oversized")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise _fail("source is not UTF-8") from exc
    digest = hashlib.sha256(raw).hexdigest()
    expected_hash = record.get("sha256")
    if expected_hash is not None and (not isinstance(expected_hash, str) or
                                     not re.fullmatch(r"[0-9a-f]{64}", expected_hash)):
        raise _fail("invalid inventory content digest")
    identity_match = file_id == record.get("file_id")
    size_match = len(raw) == record.get("size_bytes")
    version_match = None if record.get("version_id") is None else version == record.get("version_id")
    digest_match = None if expected_hash is None else digest == expected_hash
    if not identity_match or not size_match or version_match is False:
        status = "LOCK_IDENTITY_VERSION_OR_SIZE_MISMATCH"
    elif digest_match is False:
        status = "LOCK_DIGEST_MISMATCH"
    elif digest_match is not True or version_match is not True:
        status = "LOCK_METADATA_ONLY_UNVERIFIED"
    else:
        status = "SUPPLIED_LOCK_BYTES_MATCH_REVIEW_REQUIRED"
    return {"available": True, "status": status, "claims": _ge(text) if kind == "ge" else _markdown(kind, text),
            "file_identity_match": identity_match, "size_match": size_match,
            "version_match": version_match, "digest_match": digest_match,
            "sha256": digest}


def assess_control_head_namespaces(*, inventory_lock: Mapping[str, Any],
                                   documents: Mapping[str, Any]) -> dict[str, Any]:
    """Compare this specific source checkpoint without changing native authority."""
    if not isinstance(inventory_lock, Mapping) or inventory_lock.get("source_project") != "Learning Thor":
        raise _fail("Learning Thor inventory required")
    if not isinstance(documents, Mapping) or set(documents) - set(PATHS):
        raise _fail("unknown source namespace")
    sources = {kind: _observe(kind, documents.get(kind), _record(inventory_lock, path))
               for kind, path in PATHS.items()}
    ge = sources["ge"]["claims"]
    controls = {k: sources[k]["claims"] for k in EXPECTED}
    all_controls_present = all(v is not None for v in controls.values())
    controls_match = all_controls_present and controls == EXPECTED
    if not all_controls_present or ge is None:
        status = "SOURCE_RECOVERY_PENDING"
    elif not controls_match:
        status = "CONTROL_DECLARATION_CONFLICT_REVIEW_REQUIRED"
    else:
        status = "NAMESPACED_DECLARATIONS_REVIEW_REQUIRED"
    # A source declaration is neither a native runtime head nor a run receipt.
    lanes = {
        "ge.runtime": None if ge is None else {
            "as_of_local_date": ge["as_of_local_date"], "source_horizon": ge["source_horizon"],
            "legacy_measurement_architecture": ge["legacy_measurement_architecture"]},
        "ge.measurement_calibration": None if ge is None else ge["measurement_calibration"],
        "simulator.protocol": controls["protocol"],
        "simulator.build": controls["simulator"],
        "simulator.action_calibration": controls["calibration"],
        "simulator.timeline_replay": controls["replay"],
    }
    return {
        "schema": SCHEMA, "status": status, "source_observations": sources,
        "namespaces": {key: {"owner": owner, "source_declaration": lanes[key],
                             "native_head_selected": None}
                       for key, owner in NAMESPACES.items()},
        "ge_legacy_simulator_pointer": None if ge is None else ge["legacy_simulator_pointer"],
        "ge_legacy_action_calibration_pointer": None if ge is None else ge["legacy_action_calibration_pointer"],
        "v31_control_declarations_consistent": bool(controls_match),
        "v31_run_verified": False, "v31_posterior_verified": False,
        "native_ge_head_promoted": False, "native_simulator_head_promoted": False,
        "native_calibration_profile_promoted": False,
        "cross_namespace_overwrite_permitted": False,
        "simulation_execution_permitted": False, "source_parity_verified": False,
        "owner_review_required": True,
    }
