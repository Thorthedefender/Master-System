"""Transaction 316: offline release-evidence preflight, not release authorization."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from services.migrations.msc_pr33_coverage_audit import audit_coverage
from services.migrations.msc_pr33_parallel_run import _capture_match

SCHEMA = "MSC-PR33-RELEASE-PREFLIGHT-1.0"
MANIFEST_SCHEMA = "MSC-PR33-RELEASE-EVIDENCE-1.0"
GATES = (
    "TX001_CURRENT_RUNTIME_REGRESSION",
    *(f"TX{i:03d}_ACCEPTANCE" for i in range(297, 316)),
    "CAPABILITY_PARITY_OR_EXPLICIT_DISPOSITION",
    "SOURCE_EVOLUTION_AND_OVERLAY_RECONCILIATION",
    "FORENSIC_GAP_DISPOSITION",
    "EVIDENCE_AND_AUTHORITY_BOUNDARIES",
    "CURRENT_EXECUTABLE_SHARDS",
    "PR_MERGEABILITY_REVIEW",
)
_SHA = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_OUTCOMES = {"PASS", "FAIL", "PARTIAL", "BLOCKED", "UNKNOWN", "NOT_RUN"}


def review_release(*, build_ledger, coverage_ledger, inventory_bytes, pat_rows,
                   expected_build_commit, evidence_root, manifest=None):
    """Check prerequisites without treating transaction 316 as its own prerequisite.

    A matching digest establishes local file integrity, not receipt authenticity,
    actual execution, acceptable disposition, or owner approval.
    """
    if not isinstance(expected_build_commit, str) or not _COMMIT.fullmatch(expected_build_commit):
        raise ValueError("explicit tested build commit required")
    lock = hashlib.sha256(inventory_bytes).hexdigest()
    structure = audit_coverage(build_ledger, coverage_ledger,
                               json.loads(inventory_bytes), pat_rows)
    root = Path(evidence_root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("existing non-symlink evidence directory required")
    root = root.resolve(strict=True)
    claims = {}
    if manifest is not None:
        if (not isinstance(manifest, dict) or set(manifest) != {"schema", "project_id", "records"}
                or manifest["schema"] != MANIFEST_SCHEMA or manifest["project_id"] != "Learning Thor"
                or not isinstance(manifest["records"], list) or len(manifest["records"]) > len(GATES)):
            raise ValueError("invalid bounded release evidence manifest")
        for row in manifest["records"]:
            if not isinstance(row, dict) or set(row) != {
                "gate_id", "tested_build_commit", "source_lock_sha256",
                "reported_result", "receipt_ref", "receipt_sha256"
            }:
                raise ValueError("invalid release evidence record")
            gate = row["gate_id"]
            if not isinstance(gate, str) or gate not in GATES or gate in claims:
                raise ValueError("unknown or duplicate release gate")
            if (not isinstance(row["tested_build_commit"], str)
                    or not _COMMIT.fullmatch(row["tested_build_commit"])
                    or not isinstance(row["source_lock_sha256"], str)
                    or not _SHA.fullmatch(row["source_lock_sha256"])
                    or not isinstance(row["reported_result"], str)
                    or row["reported_result"] not in _OUTCOMES
                    or not isinstance(row["receipt_ref"], str)
                    or not isinstance(row["receipt_sha256"], str)
                    or not _SHA.fullmatch(row["receipt_sha256"])):
                raise ValueError("invalid release evidence identity")
            claims[gate] = row
    gates = []
    for gate in GATES:
        claim = claims.get(gate)
        issues = []
        bytes_match = False
        if claim is None:
            issues.append("MISSING_GATE_EVIDENCE")
        else:
            if claim["tested_build_commit"] != expected_build_commit:
                issues.append("TESTED_BUILD_MISMATCH")
            if claim["source_lock_sha256"] != lock:
                issues.append("SOURCE_LOCK_MISMATCH")
            if claim["reported_result"] != "PASS":
                issues.append("REPORTED_" + claim["reported_result"])
            bytes_match = _capture_match(root, claim["receipt_ref"], claim["receipt_sha256"])
            if not bytes_match:
                issues.append("RECEIPT_BYTES_NOT_VERIFIED")
        gates.append({"gate_id": gate, "issues": issues, "receipt_bytes_match": bytes_match,
                      "receipt_authenticity_verified": False, "acceptance_granted": False})
    open_rows = structure["open_transactions"]
    prior_open = [n for n in open_rows if n != 316]
    matching = sum(not row["issues"] for row in gates)
    ready = structure["repository_structure_pass"] and not prior_open and matching == len(GATES)
    return {
        "schema": SCHEMA, "transaction": 316,
        "expected_build_commit": expected_build_commit,
        "source_lock_sha256": lock,
        "source_lock_scope": "INVENTORY_FILE_BYTES_NOT_CORPUS_BYTES",
        "transaction_count": structure["transaction_count"],
        "repository_structure_pass": structure["repository_structure_pass"],
        "structural_defects": structure["structural_defects"],
        "open_transactions": open_rows, "open_prerequisite_transactions": prior_open,
        "transaction_316_open": 316 in open_rows,
        "required_prerequisite_gate_count": len(GATES),
        "matching_prerequisite_claim_count": matching,
        "all_prerequisite_claims_present_for_owner_review": ready,
        "status": "READY_FOR_INDEPENDENT_PREREQUISITE_REVIEW" if ready else "BLOCKED",
        "gates": gates,
        "final_full_scope_workflow_pass_verified": False,
        "source_parity_verified": False,
        "owner_acceptance_granted": False, "release_authorized": False,
        "ledger_mutated": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--build-commit", required=True)
    parser.add_argument("--evidence-root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    docs = args.repo_root / "docs/migrations"
    audit = docs / "source-audit"
    try:
        report = review_release(
            build_ledger=(docs / "PR33-LEARNING-THOR-BUILD-LEDGER.md").read_text(encoding="utf-8"),
            coverage_ledger=(docs / "PR33-LEARNING-THOR-FORENSIC-COVERAGE.md").read_text(encoding="utf-8"),
            inventory_bytes=(audit / "LT_FORENSIC_SWEEP_02_SOURCE_INVENTORY_LOCK.json").read_bytes(),
            pat_rows=json.loads((audit / "PR33-PAT-ACCEPTANCE-INDEX.json").read_text(encoding="utf-8"))["rows"],
            expected_build_commit=args.build_commit, evidence_root=args.evidence_root,
            manifest=json.loads(args.manifest.read_text(encoding="utf-8")) if args.manifest else None)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["all_prerequisite_claims_present_for_owner_review"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
