"""GAP-022: offline acceptance evidence inventory, never an acceptance authority.

This module does not execute tests, authenticate receipts, invoke native
runtime, read private source data, or grant release/cutover.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

SCHEMA = "MSC-PR33-ACCEPTANCE-EVIDENCE-ASSESSMENT-1.0"
MANIFEST_SCHEMA = "MSC-PR33-ACCEPTANCE-EVIDENCE-MANIFEST-1.0"
_SHA = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")
GATES = {
    "TX297_COVERAGE": "Migration coverage and explicit dispositions",
    **{f"TX{298 + i}_PAT_{letter}": f"PAT {letter} conversation/source parity domain"
       for i, letter in enumerate("ABCDEFGHIJKL")},
    "UNIT_PARITY": "Current capability-level parity or permitted explicit disposition",
    "TX312_NATIVE_BOOT": "Native boot and verified writeback",
    "TX313_REAL_CORPUS": "Real-corpus ingest to native owners to runtime receipts",
    "TX314_PARALLEL_RUN": "Behavioral parallel-run acceptance",
    "TX316_RELEASE": "Final release validation receipt",
}
_RESULTS = {"PASS", "FAIL", "PARTIAL", "BLOCKED", "UNKNOWN", "NOT_RUN"}


def _label(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 500
            or value != value.strip() or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError("GAP-022 invalid " + field)
    return value


def _digest(value: Any, field: str, *, commit: bool = False) -> str:
    pattern = _COMMIT if commit else _SHA
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError("GAP-022 invalid " + field)
    return value


def assess_pr33_acceptance_evidence(*, expected_build_commit: str,
                                    expected_source_lock_sha256: str,
                                    manifest: dict | None = None) -> dict[str, Any]:
    """Inventory declared gate receipts against explicitly pinned target inputs.

    The source lock is an inventory identity digest, not a corpus byte digest.
    A declared PASS is only a candidate for independent verification. This
    helper does not enforce the PAT/unit-level fixture content or approve a
    release. TX316 is an evidence slot, not a prerequisite to its own execution.
    """
    build = _digest(expected_build_commit, "expected_build_commit", commit=True)
    lock = _digest(expected_source_lock_sha256, "expected_source_lock_sha256")
    supplied = {}
    identity = None
    if manifest is not None:
        if not isinstance(manifest, dict) or set(manifest) != {
            "schema", "project_id", "records"
        } or manifest["schema"] != MANIFEST_SCHEMA:
            raise ValueError("GAP-022 invalid manifest envelope")
        project = _label(manifest["project_id"], "project_id")
        if project != "Learning Thor":
            raise ValueError("GAP-022 wrong project scope")
        rows = manifest["records"]
        if not isinstance(rows, list) or len(rows) > len(GATES):
            raise ValueError("GAP-022 invalid bounded gate records")
        for row in rows:
            if not isinstance(row, dict) or set(row) != {
                "gate_id", "tested_build_commit", "source_lock_sha256",
                "reported_result", "receipt_ref", "receipt_sha256"
            }:
                raise ValueError("GAP-022 invalid gate record")
            gate = _label(row["gate_id"], "gate_id")
            if gate not in GATES:
                raise ValueError("GAP-022 unknown gate ID")
            if gate in supplied:
                raise ValueError("GAP-022 duplicate gate ID")
            outcome = row["reported_result"]
            if not isinstance(outcome, str) or outcome not in _RESULTS:
                raise ValueError("GAP-022 invalid reported result")
            ref, digest = row["receipt_ref"], row["receipt_sha256"]
            if (ref is None) != (digest is None):
                raise ValueError("GAP-022 receipt reference and digest must be paired")
            if ref is not None:
                ref = _label(ref, "receipt_ref")
                digest = _digest(digest, "receipt_sha256")
            supplied[gate] = {
                "gate_id": gate,
                "tested_build_commit": _digest(row["tested_build_commit"], "tested_build_commit", commit=True),
                "source_lock_sha256": _digest(row["source_lock_sha256"], "source_lock_sha256"),
                "reported_result": outcome, "receipt_ref": ref, "receipt_sha256": digest,
            }
        identity = hashlib.sha256(json.dumps(manifest, sort_keys=True,
            separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()

    gates = []
    for gate, description in GATES.items():
        row = supplied.get(gate)
        issues = []
        if row is None:
            issues.append("NO_GATE_EVIDENCE_SUPPLIED")
        else:
            if row["tested_build_commit"] != build:
                issues.append("TESTED_BUILD_MISMATCH")
            if row["source_lock_sha256"] != lock:
                issues.append("SOURCE_LOCK_MISMATCH")
            if row["reported_result"] != "PASS":
                issues.append("REPORTED_" + row["reported_result"])
            if row["receipt_ref"] is None:
                issues.append("NO_RECEIPT_REFERENCE_AND_DIGEST")
        status = ("EVIDENCE_MISSING_OR_UNSUITABLE" if issues
                  else "MATCHING_PASS_CLAIM_REQUIRES_INDEPENDENT_REVIEW")
        gates.append({"gate_id": gate, "description": description, "claim": row,
                      "issues": issues, "status": status,
                      "receipt_bytes_verified": False, "test_execution_verified": False,
                      "acceptance_granted": False})
    matching = sum(not item["issues"] for item in gates)
    return {
        "schema": SCHEMA, "transaction": 296, "gap_id": "GAP-022",
        "gap_status": "OPEN_END_TO_END_EXECUTION_BLOCKER", "severity": "CRITICAL_CUTOVER",
        "expected_build_commit": build, "expected_source_lock_sha256": lock,
        "source_lock_scope": "INVENTORY_IDENTITY_NOT_CORPUS_BYTE_VERIFICATION",
        "manifest_sha256": identity, "supplied_gate_count": len(supplied) if manifest is not None else None,
        "matching_pass_claim_count": matching, "required_gate_slot_count": len(GATES),
        "all_gate_slots_have_matching_pass_claims": matching == len(GATES),
        "unit_level_fixture_coverage_verified": False, "pat_execution_verified": False,
        "native_end_to_end_execution_verified": False, "real_corpus_bytes_verified": False,
        "owner_acceptance_granted": False, "release_authorized": False,
        "runtime_execution_performed": False, "source_state_mutated": False,
        "status": "BLOCKED_PENDING_INDEPENDENT_EXECUTION_AND_ACCEPTANCE",
        "gates": gates,
    }
