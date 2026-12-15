"""GAP-019: offline comparison of owner-declared conversation fixture traces.

No runtime dispatch, source retrieval, evidence ingestion or acceptance decision.
Step keys are owner-reviewed comparable labels, not inferred engine identities.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

MANIFEST_SCHEMA = "MSC-INTERACTIVE-WORKFLOW-TRACE-1.0"
SCHEMA = "MSC-INTERACTIVE-WORKFLOW-TRACE-ASSESSMENT-1.0"
_SHA = re.compile(r"[0-9a-f]{64}")
_MAX_STEPS = 1000
_TRIGGERS = {"USER_EXPLICIT", "AUTOMATIC_CHAIN", "CONTEXTUAL_CONTINUATION", "UNKNOWN"}
_OUTCOMES = {"COMPLETED", "BLOCKED", "FAILED", "PARTIAL", "UNKNOWN"}
_FIELDS = ("trigger_mode", "depends_on", "context_sha256", "outcome", "receipt_contract_sha256")


def _label(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 256
            or value != value.strip() or any(ord(c) < 32 for c in value)):
        raise ValueError("GAP-019 invalid " + field)
    return value


def _digest(value: Any, field: str, optional: bool = False) -> str | None:
    if optional and value is None:
        return None
    if not isinstance(value, str) or not _SHA.fullmatch(value):
        raise ValueError("GAP-019 invalid " + field)
    return value


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()


def _trace(value: Any, role: str) -> dict:
    if not isinstance(value, dict) or set(value) != {
        "schema", "role", "project_id", "fixture_id", "build_id",
        "capture_ref", "capture_sha256", "fixture_input_sha256", "steps"
    } or value["schema"] != MANIFEST_SCHEMA or value["role"] != role:
        raise ValueError("GAP-019 invalid trace envelope")
    header = {key: _label(value[key], key) for key in
              ("project_id", "fixture_id", "build_id", "capture_ref")}
    for key in ("capture_sha256", "fixture_input_sha256"):
        header[key] = _digest(value[key], key)
    rows = value["steps"]
    if not isinstance(rows, list) or len(rows) > _MAX_STEPS:
        raise ValueError("GAP-019 bounded step list required")
    steps = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"step_key", *_FIELDS}:
            raise ValueError("GAP-019 invalid step metadata")
        key = _label(row["step_key"], "step_key")
        if key in steps:
            raise ValueError("GAP-019 duplicate step key")
        trigger, outcome = row["trigger_mode"], row["outcome"]
        if not isinstance(trigger, str) or trigger not in _TRIGGERS:
            raise ValueError("GAP-019 invalid trigger mode")
        if not isinstance(outcome, str) or outcome not in _OUTCOMES:
            raise ValueError("GAP-019 invalid outcome")
        parents = row["depends_on"]
        if parents is not None:
            if not isinstance(parents, list) or len(parents) > _MAX_STEPS:
                raise ValueError("GAP-019 invalid dependency list")
            parents = [_label(parent, "dependency key") for parent in parents]
            if len(set(parents)) != len(parents):
                raise ValueError("GAP-019 duplicate dependency")
            parents = sorted(parents)
        steps[key] = {
            "trigger_mode": trigger, "depends_on": parents,
            "context_sha256": _digest(row["context_sha256"], "context_sha256", True),
            "outcome": outcome,
            "receipt_contract_sha256": _digest(row["receipt_contract_sha256"],
                                               "receipt_contract_sha256", True),
        }
    # Explicit parent graph only. Do not infer order from array position.
    # Kahn's algorithm rejects cycles while retaining missing external links.
    from collections import deque
    children = {key: [] for key in steps}
    degrees = {key: 0 for key in steps}
    missing = []
    for key, row in steps.items():
        for parent in row["depends_on"] or []:
            if parent not in steps:
                missing.append({"step_key": key, "missing_dependency": parent})
            else:
                children[parent].append(key)
                degrees[key] += 1
    ready = deque(key for key, count in degrees.items() if count == 0)
    visited = 0
    while ready:
        key = ready.popleft()
        visited += 1
        for child in children[key]:
            degrees[child] -= 1
            if degrees[child] == 0:
                ready.append(child)
    if visited != len(steps):
        raise ValueError("GAP-019 cycle in declared dependency graph")
    return {
        **header, "manifest_sha256": _hash(value), "steps": steps,
        "missing_dependencies": sorted(missing, key=lambda item: (item["step_key"], item["missing_dependency"])),
        "unknown_dependency_step_keys": sorted(key for key, row in steps.items() if row["depends_on"] is None),
    }


def assess_interactive_workflow_traces(*, source_trace: dict | None = None,
                                      destination_trace: dict | None = None) -> dict[str, Any]:
    """Compare supplied metadata, never infer an unobserved interaction.

    Both captures must use the same fixture input representation, stable
    step-key mapping and comparable context/receipt-contract digest convention.
    Digest equality does not verify the underlying bytes or semantics.
    """
    source = _trace(source_trace, "SOURCE_PROJECT") if source_trace is not None else None
    dest = _trace(destination_trace, "DESTINATION_MSC") if destination_trace is not None else None
    result = {
        "schema": SCHEMA, "gap_id": "GAP-019", "transaction": 293,
        "gap_status": "OPEN_INTERACTIVE_WORKFLOW_RECOVERY_LIMITATION", "severity": "HIGH",
        "historical_workflow_total": None, "workflow_coverage_percent": None,
        "exhaustive_workflow_recovery_verified": False,
        "source_bytes_verified": False, "capture_authenticity_verified": False,
        "native_receipts_independently_verified": False, "semantic_parity_verified": False,
        "behavioral_acceptance_granted": False, "workflow_execution_performed": False,
        "source_state_mutated": False, "owner_review_required": True,
        "comparison_scope": "SUPPLIED_PAIRED_TRACE_METADATA_ONLY",
        "source": {k:v for k,v in source.items() if k != "steps"} if source else None,
        "destination": {k:v for k,v in dest.items() if k != "steps"} if dest else None,
        "source_supplied_step_count": len(source["steps"]) if source else None,
        "destination_supplied_step_count": len(dest["steps"]) if dest else None,
        "comparison": None,
    }
    if source is None or dest is None:
        result["status"] = "WAITING_FOR_COMPARABLE_OWNER_SUPPLIED_TRACES"
        return result
    for key in ("project_id", "fixture_id", "fixture_input_sha256"):
        if source[key] != dest[key]:
            raise ValueError("GAP-019 mismatched paired trace " + key)
    left, right = source["steps"], dest["steps"]
    shared = sorted(left.keys() & right.keys())
    source_only = sorted(left.keys() - right.keys())
    dest_only = sorted(right.keys() - left.keys())
    rows = []
    for key in shared:
        different, unknown, matching = [], [], []
        for field in _FIELDS:
            a, b = left[key][field], right[key][field]
            if a is None or b is None or (
                field in ("trigger_mode", "outcome") and (a == "UNKNOWN" or b == "UNKNOWN")
            ):
                unknown.append(field)
            elif a != b:
                different.append(field)
            else:
                matching.append(field)
        rows.append({"step_key": key, "different_fields": different,
                     "unknown_fields": unknown, "matching_fields": matching})
    source_auto = {"AUTOMATIC_CHAIN", "CONTEXTUAL_CONTINUATION"}
    result["comparison"] = {
        "source_only_step_keys": source_only, "destination_only_step_keys": dest_only,
        "shared_steps": rows,
        "source_automatic_or_contextual_steps_missing_in_destination": [
            key for key in source_only if left[key]["trigger_mode"] in source_auto],
        "source_automatic_or_contextual_steps_replaced_by_manual": [
            key for key in shared if left[key]["trigger_mode"] in source_auto
            and right[key]["trigger_mode"] == "USER_EXPLICIT"],
        "destination_only_explicit_user_step_keys": [
            key for key in dest_only if right[key]["trigger_mode"] == "USER_EXPLICIT"],
        "all_supplied_step_metadata_matches": bool(shared) and not source_only and not dest_only
            and all(not row["different_fields"] and not row["unknown_fields"] for row in rows)
            and not source["missing_dependencies"] and not dest["missing_dependencies"],
        "missing_step_proves_workflow_absent": False,
    }
    result["status"] = "BOUNDED_TRACE_COMPARISON_COMPLETE_GAP_REMAINS_OPEN"
    return result
