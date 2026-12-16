"""CAP-241 cross-regression runner: operator-controlled serial native suites.

This is a cross-owner regression *candidate*, not source-project C03 parity.
CLI execution only. HTTP API serves plans, never starts tests. A staged tree
is an accidental-execution guard, NOT an OS/network sandbox. Real operators
must provide external isolation and keep live credentials out of the workspace.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import time
from typing import Any, Mapping

from services.system.msc_local_fault_router import OWNER_ROUTES, route_local_fault
from services.system.msc_regression_fixture_registry import build_fixture_registry
from services.system.msc_focused_regression_runner import (
    MAX_TIMEOUT_SECONDS, DEFAULT_TIMEOUT_SECONDS,
    _valid_stage, execute_focused_regression,
)

SCHEMA = "MSC-CROSS-REGRESSION-RUNNER-1.0"
ERROR = "MSC-CROSS-REGRESSION-241"
AUDIT_UNIT = "LT-AUDIT-MIG-241"
SOURCE_CAPABILITY = "CAP-241"
MAX_SUITE_COUNT = 4
MAX_TOTAL_SECONDS = 540

# Explicit logical-scope bridge. Mapping to an existing MSC test suite does
# not establish semantic equivalence or source-project coverage.
SCOPE_TO_OWNER = {
    "INGEST": "INGEST",
    "RELATIONAL": "RELATIONAL",
    "IDENTITY": "IDENTITY",
    "LEARNING": "LEARNING",
    "RUNTIME": "RUNTIME",
    "MIGRATION": "MIGRATION",
    "CONNECTOR": "CONNECTOR",
    "EVIDENCE_PROVENANCE": "PROVENANCE",
    "PERSISTENCE": "RUNTIME",
}


def _base(route: Mapping[str, Any], scopes: list[str],
          owners: list[str], unresolved: list[str],
          suites: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "ok": True, "schema": SCHEMA,
        "source_capability": SOURCE_CAPABILITY, "audit_unit": AUDIT_UNIT,
        "source_ref": "Learning Thor C03 / cross regression",
        "scope": "CROSS_OWNER_LOCAL_BASELINE_SUITES",
        "subsystem": route["subsystem"], "fault_kind": route["fault_kind"],
        "routing_status": route["status"],
        "status": "NOT_READY", "runner_state": "NOT_RUN",
        "logical_scopes": scopes, "mapped_owners": owners,
        "unresolved_logical_scopes": unresolved,
        "suite_count": len(suites), "suites": suites,
        "run_results": [],
        "completed_suite_count": 0, "executed_suite_count": 0,
        "reported_test_count": None,
        "total_timeout_seconds": None,
        "all_local_suites_passed": False,
        "cross_regression_accepted": False,
        "cross_scope_semantic_parity_verified": False,
        "source_project_parity_verified": False,
        "reproduction_verified": False,
        "owner_approval_verified": False,
        "safety_authorization_verified": False,
        "side_effect_absence_verified": False,
        "live_validation_executed": False,
        "migration_freeze_cleared": False,
        "fault_repaired": False,
        "github_actions_started": False,
        "authority": {
            "cli_only": True, "http_execution_endpoint_enabled": False,
            "sequential_one_fixture_per_owner": True,
            "runs_shell": False, "uses_github_actions": False,
            "mutates_live_source_or_evidence": False,
            "approves_repair_or_freeze": False,
            "mutates_consent_or_gates": False,
        },
        "uncertainty": (
            "CAP-238 logical scope labels map to available CAP-239 native baseline "
            "test modules, not independently verified source-project parity. "
            "Even all-local-suite PASS does not verify side effects, independent "
            "owner/safety approval, real fault resolution, live validation or freeze closure."
        ),
    }


def preview_cross_regression(
    request: Mapping[str, Any], *, workspace_root: Path | str | None = None,
) -> dict[str, Any]:
    """Plan local and neighboring owner fixtures without test execution."""
    route = route_local_fault(request)
    if route["manual_triage_required"]:
        result = _base(route, [], [], [], [])
        result["status"] = "MANUAL_TRIAGE_REQUIRED"
        return result

    scopes = list(route["cross_regression_scope"])
    owners = []
    unresolved = []
    for scope in scopes:
        owner = SCOPE_TO_OWNER.get(scope)
        if owner not in OWNER_ROUTES:
            unresolved.append(scope)
        elif owner not in owners:
            owners.append(owner)
    suites = []
    for owner in owners:
        entries = build_fixture_registry(
            subsystem=owner, repository_root=workspace_root,
        )["fixtures"]
        fixture = entries[0] if len(entries) == 1 else None
        suites.append({
            "subsystem": owner,
            "fixture_id": fixture["fixture_id"] if fixture else None,
            "fixture_module": fixture["test_module_path"] if fixture else None,
            "pin_state": fixture["definition_state"] if fixture else "MISSING",
            "pin_matched": bool(fixture and fixture["fixture_file_pin_matched"]),
            "source_equivalence_verified": False,
            "runner_executed": False,
            "regression_passed": False,
        })
    result = _base(route, scopes, owners, unresolved, suites)
    if unresolved or not 2 <= len(suites) <= MAX_SUITE_COUNT:
        result["status"] = "SCOPE_MAPPING_REVIEW_REQUIRED"
    elif any(not s["pin_matched"] for s in suites):
        result["status"] = "FIXTURE_PIN_BLOCKED"
    elif route["safety_review_required"]:
        result["status"] = "SAFETY_ACKNOWLEDGEMENT_REQUIRED"
    elif route["reproduction_claim"] != "REPRODUCED":
        result["status"] = "REPRODUCTION_CLAIM_REQUIRED"
    else:
        result["status"] = "OPERATOR_EXECUTION_REQUIRED"
    return result


def execute_cross_regression(
    request: Mapping[str, Any], *, workspace_root: Path | str | None,
    operator_acknowledged: bool = False, safety_acknowledged: bool = False,
    timeout_per_suite: int = DEFAULT_TIMEOUT_SECONDS,
    total_timeout_seconds: int = MAX_TOTAL_SECONDS,
) -> dict[str, Any]:
    """Explicit staged serial execution. No concurrent or GitHub Actions runs."""
    if type(timeout_per_suite) is not int or not 5 <= timeout_per_suite <= MAX_TIMEOUT_SECONDS:
        raise ValueError(ERROR + ": invalid per-suite timeout")
    if type(total_timeout_seconds) is not int or not 5 <= total_timeout_seconds <= MAX_TOTAL_SECONDS:
        raise ValueError(ERROR + ": invalid aggregate timeout")
    if type(operator_acknowledged) is not bool or type(safety_acknowledged) is not bool:
        raise ValueError(ERROR + ": acknowledgement must be boolean")

    route = route_local_fault(request)
    stage = _valid_stage(workspace_root)
    if stage is None:
        result = _base(route, [], [], [], [])
        result["status"] = "STAGING_WORKSPACE_REQUIRED"
        return result
    result = preview_cross_regression(request, workspace_root=stage)
    if result["status"] in {
        "MANUAL_TRIAGE_REQUIRED", "FIXTURE_PIN_BLOCKED",
        "SCOPE_MAPPING_REVIEW_REQUIRED",
    }:
        return result
    if route["reproduction_claim"] != "REPRODUCED":
        result["status"] = "REPRODUCTION_CLAIM_REQUIRED"
        return result
    if not operator_acknowledged:
        result["status"] = "OPERATOR_ACKNOWLEDGEMENT_REQUIRED"
        return result
    if route["safety_review_required"] and not safety_acknowledged:
        result["status"] = "SAFETY_ACKNOWLEDGEMENT_REQUIRED"
        return result

    # Full preflight: reject even a later suite's symlink or path escape
    # before the *first* child can run. CAP-240 rechecks each pin at dispatch.
    for suite in result["suites"]:
        rows = build_fixture_registry(
            subsystem=suite["subsystem"], repository_root=stage,
        )["fixtures"]
        if len(rows) != 1 or rows[0]["definition_state"] != "PIN_MATCH":
            result["status"] = "FIXTURE_PIN_BLOCKED"
            return result
        file = stage / rows[0]["test_module_path"]
        try:
            if file.is_symlink() or not file.resolve(strict=True).is_relative_to(stage):
                result["status"] = "FIXTURE_PATH_BLOCKED"
                return result
        except (OSError, ValueError):
            result["status"] = "FIXTURE_PATH_BLOCKED"
            return result

    result["runner_state"] = "STARTED"
    result["total_timeout_seconds"] = total_timeout_seconds
    started = time.monotonic()
    total_tests = 0
    for suite in result["suites"]:
        left = total_timeout_seconds - (time.monotonic() - started)
        if left < 5:
            result["status"] = "TOTAL_TIMEOUT"
            result["runner_state"] = "STOPPED"
            return result
        allowed = min(timeout_per_suite, max(5, int(left)))
        child_request = {
            "subsystem": suite["subsystem"],
            "fault_kind": route["fault_kind"],
            "reproduction": "REPRODUCED",
        }
        receipt = execute_focused_regression(
            child_request, workspace_root=stage,
            operator_acknowledged=True,
            safety_acknowledged=safety_acknowledged,
            timeout_seconds=allowed,
        )
        child = {
            "subsystem": suite["subsystem"],
            "fixture_id": suite["fixture_id"],
            "status": receipt["status"],
            "runner_state": receipt["runner_state"],
            "test_process_started": receipt["test_process_started"],
            "exit_code": receipt["exit_code"],
            "reported_test_count": receipt["reported_test_count"],
            "output_sha256": receipt["output_sha256"],
            "local_suite_passed": receipt["local_suite_passed"],
            "source_parity_verified": False,
            "side_effects_verified_absent": False,
        }
        result["run_results"].append(child)
        result["completed_suite_count"] += 1
        if child["test_process_started"]:
            result["executed_suite_count"] += 1
        if child["local_suite_passed"]:
            total_tests += child["reported_test_count"]
        else:
            result["status"] = "CROSS_LOCAL_FAILURE_STOPPED"
            result["runner_state"] = "STOPPED"
            result["reported_test_count"] = total_tests
            return result

    # A local suite PASS reports exit 0 + positive discovered tests, not a
    # source-project acceptance or claim of side-effect safety.
    result["reported_test_count"] = total_tests
    result["all_local_suites_passed"] = (
        len(result["run_results"]) == len(result["suites"]) and
        all(item["local_suite_passed"] for item in result["run_results"])
    )
    result["status"] = (
        "ALL_LOCAL_SUITES_PASSED_UNVERIFIED"
        if result["all_local_suites_passed"] else "CROSS_LOCAL_FAILURE_STOPPED"
    )
    result["runner_state"] = "COMPLETED"
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CAP-241 staged cross-regression")
    parser.add_argument("--subsystem", required=True)
    parser.add_argument("--fault-kind", required=True)
    parser.add_argument("--reproduction", required=True)
    parser.add_argument("--workspace")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--operator-acknowledged", action="store_true")
    parser.add_argument("--safety-acknowledged", action="store_true")
    parser.add_argument("--timeout-per-suite", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--total-timeout", type=int, default=MAX_TOTAL_SECONDS)
    args = parser.parse_args(argv)
    request = {
        "subsystem": args.subsystem, "fault_kind": args.fault_kind,
        "reproduction": args.reproduction,
    }
    try:
        if args.execute:
            output = execute_cross_regression(
                request, workspace_root=args.workspace,
                operator_acknowledged=args.operator_acknowledged,
                safety_acknowledged=args.safety_acknowledged,
                timeout_per_suite=args.timeout_per_suite,
                total_timeout_seconds=args.total_timeout,
            )
        else:
            output = preview_cross_regression(
                request, workspace_root=args.workspace,
            )
    except (TypeError, ValueError):
        output = {"ok": False, "schema": SCHEMA,
                  "error": "invalid_cross_regression_request"}
    print(json.dumps(output, sort_keys=True))
    return 0 if output.get("ok") is True and (
        (not args.execute) or
        output.get("status") == "ALL_LOCAL_SUITES_PASSED_UNVERIFIED"
    ) else 2


if __name__ == "__main__":
    raise SystemExit(main())
