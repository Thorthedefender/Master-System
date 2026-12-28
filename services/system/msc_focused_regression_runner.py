"""CAP-240: one-fixture, explicitly operator-triggered local regression runner.

No HTTP execution or GitHub Actions. Staging checkout marker is an accidental
live-execution guard, not OS/network isolation; the operator must separately
isolate the staged environment before choosing to run potentially mutable tests.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any, Mapping

from services.system.msc_local_fault_router import route_local_fault
from services.system.msc_regression_fixture_registry import build_fixture_registry

SCHEMA = "MSC-FOCUSED-REGRESSION-RUNNER-1.0"
ERROR = "MSC-FOCUSED-REGRESSION-240"
STAGING_MARKER = ".msc-focused-regression-stage"
STAGING_MARKER_CONTENT = "MSC_FOCUSED_REGRESSION_STAGE_V1\n"
DEFAULT_TIMEOUT_SECONDS = 90
MAX_TIMEOUT_SECONDS = 180
TEST_COUNT_PATTERN = re.compile(rb"(?m)^Ran ([0-9]+) tests? in ")


def _receipt(route: Mapping[str, Any], fixture: Mapping[str, Any] | None) -> dict[str, Any]:
    return {
        "ok": True, "schema": SCHEMA,
        "source_capability": "CAP-240", "audit_unit": "LT-AUDIT-MIG-240",
        "source_ref": "Learning Thor C03 / focused regression runner",
        "scope": "ONE_LOCAL_PINNED_FIXTURE",
        "subsystem": route["subsystem"], "fault_kind": route["fault_kind"],
        "routing_status": route["status"],
        "fixture_id": fixture["fixture_id"] if fixture else None,
        "fixture_module": fixture["test_module_path"] if fixture else None,
        "fixture_pin_state": fixture["definition_state"] if fixture else None,
        "local_owner": fixture["local_owner"] if fixture else None,
        "status": "UNAVAILABLE", "runner_state": "NOT_RUN",
        "timeout_seconds": None, "exit_code": None,
        "reported_test_count": None, "output_sha256": None,
        "output_truncated": False, "test_process_started": False,
        "local_suite_passed": False,
        "reproduction_claim_verified": False,
        "owner_approval_verified": False,
        "source_project_parity_verified": False,
        "cross_regression_executed": False,
        "live_validation_executed": False,
        "fault_repaired": False, "migration_freeze_cleared": False,
        "github_actions_started": False, "owner_review_required": True,
        "authority": {
            "cli_only": True, "http_execution_endpoint_enabled": False,
            "uses_shell": False, "uses_github_actions": False,
            "modifies_live_source_or_evidence": False,
            "approves_repair_or_freeze": False,
            "mutates_consent_or_gates": False,
        },
        "uncertainty": (
            "A local unittest result does not validate private C03 parity, "
            "independent reproduction, owner authorization, cross-regression "
            "acceptance, live validation or freeze clearance."
        ),
    }


def preview_focused_regression(
    request: Mapping[str, Any], *, workspace_root: Path | str | None = None,
) -> dict[str, Any]:
    """Read a CAP-238 route and CAP-239 pin; never invoke test code."""
    route = route_local_fault(request)
    fixture = None
    if not route["manual_triage_required"]:
        registry = build_fixture_registry(
            subsystem=route["subsystem"], repository_root=workspace_root,
        )
        if len(registry["fixtures"]) == 1:
            fixture = registry["fixtures"][0]
    result = _receipt(route, fixture)
    if route["manual_triage_required"]:
        result["status"] = "MANUAL_TRIAGE_REQUIRED"
    elif fixture is None or not fixture["fixture_file_pin_matched"]:
        result["status"] = "FIXTURE_PIN_BLOCKED"
    elif route["safety_review_required"]:
        result["status"] = "SAFETY_ACKNOWLEDGEMENT_REQUIRED"
    elif route["reproduction_claim"] != "REPRODUCED":
        result["status"] = "REPRODUCTION_CLAIM_REQUIRED"
    else:
        result["status"] = "OPERATOR_EXECUTION_REQUIRED"
    return result


def _valid_stage(workspace_root: Path | str | None) -> Path | None:
    """Guard against live checkout, parent/child of checkout and missing marker."""
    try:
        raw = Path(workspace_root)
        if not raw.is_absolute() or not raw.is_dir() or raw.is_symlink():
            return None
        stage = raw.resolve(strict=True)
        live = Path(__file__).resolve().parents[2]
        if stage == live or stage.is_relative_to(live) or live.is_relative_to(stage):
            return None
        marker = stage / STAGING_MARKER
        if marker.is_symlink() or not marker.is_file():
            return None
        if marker.read_text(encoding="utf-8") != STAGING_MARKER_CONTENT:
            return None
        return stage
    except (ValueError, OSError, TypeError, UnicodeError):
        return None


def execute_focused_regression(
    request: Mapping[str, Any], *, workspace_root: Path | str | None,
    operator_acknowledged: bool = False, safety_acknowledged: bool = False,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Run one pinned unittest module in an independently isolated stage.

    No shell, dynamic pattern, caller-supplied command or inherited credentials.
    This API is intentionally NOT exposed through server_runtime HTTP methods.
    """
    if type(timeout_seconds) is not int or not 5 <= timeout_seconds <= MAX_TIMEOUT_SECONDS:
        raise ValueError(ERROR + ": invalid timeout")
    if type(operator_acknowledged) is not bool or type(safety_acknowledged) is not bool:
        raise ValueError(ERROR + ": acknowledgement must be boolean")
    route = route_local_fault(request)
    stage = _valid_stage(workspace_root)
    if stage is None:
        result = _receipt(route, None)
        result["status"] = "STAGING_WORKSPACE_REQUIRED"
        return result
    result = preview_focused_regression(request, workspace_root=stage)
    if result["status"] in {"MANUAL_TRIAGE_REQUIRED", "FIXTURE_PIN_BLOCKED"}:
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

    # Recheck the immutable fixture pin immediately before subprocess.
    fixtures = build_fixture_registry(
        subsystem=route["subsystem"], repository_root=stage,
    )["fixtures"]
    if len(fixtures) != 1 or fixtures[0]["definition_state"] != "PIN_MATCH":
        result["status"] = "FIXTURE_PIN_BLOCKED"
        return result
    test_file = Path(fixtures[0]["test_module_path"])
    file = stage / test_file
    try:
        if file.is_symlink() or not file.resolve(strict=True).is_relative_to(stage):
            result["status"] = "FIXTURE_PATH_BLOCKED"
            return result
    except (OSError, ValueError):
        result["status"] = "FIXTURE_PATH_BLOCKED"
        return result
    cmd = [
        sys.executable, "-m", "unittest", "discover",
        "-s", str(test_file.parent), "-p", test_file.name,
    ]
    result["timeout_seconds"] = timeout_seconds
    with tempfile.TemporaryDirectory(prefix="msc-focused-") as temp:
        env = {
            "PATH": os.defpath, "HOME": temp, "TMPDIR": temp,
            "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1",
            "MSC_FOCUSED_REGRESSION_STAGE": "1",
        }
        try:
            completed = subprocess.run(
                cmd, cwd=str(stage), env=env, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                timeout=timeout_seconds, check=False, shell=False,
            )
        except subprocess.TimeoutExpired:
            result.update(status="LOCAL_TIMEOUT", runner_state="TIMED_OUT",
                          test_process_started=True)
            return result
        except OSError:
            result.update(status="LOCAL_SPAWN_ERROR", runner_state="SPAWN_FAILED")
            return result
    output = (completed.stdout or b"") + b"\n" + (completed.stderr or b"")
    match = TEST_COUNT_PATTERN.search(output)
    count = int(match.group(1)) if match else 0
    passed = completed.returncode == 0 and count > 0
    result.update({
        "status": ("LOCAL_SUITE_PASSED" if passed else
                   "LOCAL_ZERO_TESTS" if completed.returncode == 0 else
                   "LOCAL_SUITE_FAILED"),
        "runner_state": "COMPLETED",
        "exit_code": int(completed.returncode),
        "reported_test_count": count,
        "output_sha256": hashlib.sha256(output).hexdigest(),
        "output_truncated": len(output) > 65536,
        "test_process_started": True, "local_suite_passed": passed,
    })
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CAP-240 local focused regression")
    for key in ("subsystem", "fault-kind", "reproduction"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--workspace")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--operator-acknowledged", action="store_true")
    parser.add_argument("--safety-acknowledged", action="store_true")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    args = parser.parse_args(argv)
    request = {
        "subsystem": args.subsystem,
        "fault_kind": args.fault_kind,
        "reproduction": args.reproduction,
    }
    try:
        result = (
            execute_focused_regression(
                request, workspace_root=args.workspace,
                operator_acknowledged=args.operator_acknowledged,
                safety_acknowledged=args.safety_acknowledged,
                timeout_seconds=args.timeout,
            )
            if args.execute else preview_focused_regression(
                request, workspace_root=args.workspace,
            )
        )
    except (ValueError, TypeError):
        result = {"ok": False, "schema": SCHEMA,
                  "error": "invalid_focused_regression_request"}
    print(json.dumps(result, sort_keys=True))
    return 0 if result.get("status") == "LOCAL_SUITE_PASSED" or (
        not args.execute and result.get("ok") is True
    ) else 2


if __name__ == "__main__":
    raise SystemExit(main())
