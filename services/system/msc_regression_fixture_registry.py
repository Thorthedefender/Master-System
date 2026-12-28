"""CAP-239 regression fixture registry: pinned, non-executing fixture catalog.

The native repository contains baseline unittest modules, but their existence
is NOT a passed regression or representative private Learning Thor C03 parity.
This immutable catalog pins Git blob identities and assigns one local baseline
fixture per subsystem from CAP-238. Runner invocation belongs to CAP-240/241;
no discovery/import/execution of test modules is performed by this registry.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Mapping

from services.system.msc_local_fault_router import (
    OWNER_ROUTES, route_local_fault,
)

SCHEMA = "MSC-REGRESSION-FIXTURE-REGISTRY-1.0"
ERROR = "MSC-REGRESSION-FIXTURE-239"
SOURCE_CAPABILITY = "CAP-239"
AUDIT_UNIT = "LT-AUDIT-MIG-239"
MAX_FILE_BYTES = 2_000_000
# Each path and Git blob SHA was checked against PR33 head at registration.
# PR36 round 3: explicitly re-pin three reviewed fixture revisions at 1b97798.
# Lifecycle: real leased dispatch, atomic replay and stale preview rejection.
# Identity/Learning: raw mentions remain unresolved without explicit association.
# No fixture match is an execution approval or a source-project parity claim.
# PR37 validation repair: reviewed candidate-only identity/migration and native
# health-gated proxy fixtures; refresh exact Git blob pins, not verification logic.
# A changed file must be explicitly re-pinned; silent fixture drift is blocked.
FIXTURE_DEFINITIONS: tuple[tuple[str, str, str, str], ...] = (
    ("MSC-FIX-INGEST-001", "INGEST", "tests/ingest/test_ingest_workflow_lifecycle.py", "f50261d1c14de3730b775b63970e707a492ee539"),
    ("MSC-FIX-RELATIONAL-001", "RELATIONAL", "tests/test_relational_runtime.py", "31c5b9493dc6b9112c17d333d0011a42d12a8090"),
    ("MSC-FIX-IDENTITY-001", "IDENTITY", "tests/test_identity_store.py", "9e47b023fa96caed002916f00ad5cd46e6defe60"),
    # Re-pinned after the GAP-014 and 319 recovery-provenance assertions were reviewed.
    ("MSC-FIX-LEARNING-001", "LEARNING", "tests/test_learning_runtime.py", "a71fc4a931c9e902a3b36551640d93d59f292307"),
    ("MSC-FIX-PROVENANCE-001", "PROVENANCE", "tests/ingest/test_provenance_lineage_graph.py", "cda6bc9e0d13b79dbc173671d51eae70da2b6842"),
    ("MSC-FIX-RUNTIME-001", "RUNTIME", "tests/test_canonical_routes.py", "e008037b8003661972ec7aa41650d71b13b4f922"),
    ("MSC-FIX-MIGRATION-001", "MIGRATION", "tests/test_migration_runtime.py", "4ca2dfbee53beb54c64b0481d5c9caefc0a9ad72"),
    ("MSC-FIX-CONNECTOR-001", "CONNECTOR", "tests/test_secure_connector.py", "d66c2b115e0088d113ec351e400665b7d51448ea"),
)


def _repo_root(root: Path | str | None) -> Path:
    return Path(root) if root is not None else Path(__file__).resolve().parents[2]


def _pin_state(root: Path, relative_path: str, expected_blob_sha: str) -> str:
    """Only inspect a trusted catalog path; never accept caller-supplied paths."""
    path = root / relative_path
    try:
        if not path.is_file():
            return "FILE_MISSING"
        with path.open("rb") as handle:
            content = handle.read(MAX_FILE_BYTES + 1)
        if len(content) > MAX_FILE_BYTES:
            return "FILE_TOO_LARGE"
        blob = b"blob " + str(len(content)).encode("ascii") + b"\0" + content
        actual = hashlib.sha1(blob).hexdigest()  # Git's object format, not source authentication.
        return "PIN_MATCH" if actual == expected_blob_sha else "PIN_MISMATCH"
    except OSError:
        return "FILE_UNREADABLE"


def build_fixture_registry(
    *, subsystem: str | None = None, repository_root: Path | str | None = None,
) -> dict[str, Any]:
    """Return bounded baseline metadata. Never import, collect or run tests."""
    if subsystem is not None:
        if not isinstance(subsystem, str) or not subsystem.strip():
            raise ValueError(ERROR + ": invalid subsystem")
        subsystem = subsystem.strip().upper()
        if subsystem not in OWNER_ROUTES:
            raise ValueError(ERROR + ": unknown subsystem")
    root = _repo_root(repository_root)
    entries: list[dict[str, Any]] = []
    for fixture_id, owner_key, test_path, blob_sha in FIXTURE_DEFINITIONS:
        if subsystem and subsystem != owner_key:
            continue
        owner = OWNER_ROUTES[owner_key]
        pin = _pin_state(root, test_path, blob_sha)
        entries.append({
            "fixture_id": fixture_id,
            "subsystem": owner_key,
            "local_owner": owner[0],
            "test_module_path": test_path,
            "expected_git_blob_sha": blob_sha,
            "definition_state": pin,
            "catalog_status": "CATALOGED_FOR_OWNER_REVIEW",
            "fixture_family": owner_key,
            "planned_cross_regression_scope": list(owner[2]),
            "test_framework": "UNITTEST",
            "fixture_file_pin_matched": pin == "PIN_MATCH",
            "source_project_fixture_equivalence_verified": False,
            "owner_approved_for_execution": False,
            "fixture_execution_performed": False,
            "focused_regression_passed": False,
            "cross_regression_passed": False,
            "live_validation_passed": False,
        })
    matching = sum(e["fixture_file_pin_matched"] for e in entries)
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": SOURCE_CAPABILITY,
        "audit_unit": AUDIT_UNIT,
        "source_ref": "Learning Thor C03 / Regression fixture registry",
        "registry_kind": "STATIC_PINNED_NATIVE_FIXTURE_DEFINITIONS",
        "scope": subsystem or "ALL_CATALOGED_SUBSYSTEMS",
        "status": "CATALOGED_UNVERIFIED",
        "fixture_count": len(entries),
        "pin_match_count": matching,
        "pin_exception_count": len(entries) - matching,
        "fixtures": entries,
        "fixture_definitions_present_is_regression_pass": False,
        "file_pin_is_source_project_parity": False,
        "owner_approval_required": True,
        "runner_capabilities_pending": ["CAP-240", "CAP-241"],
        "private_c03_fixture_parity_verified": False,
        "tests_executed": False,
        "github_actions_started": False,
        "mutation_performed": False,
        "uncertainty": (
            "A native test file and matching Git blob pin establish only that "
            "an unchanged baseline test definition is present. No tests, "
            "source-project fixtures, passed regressions, owner approvals, "
            "live validation or defect closure are established."
        ),
        "authority": {
            "read_only": True,
            "imports_or_executes_tests": False,
            "runs_shell_or_github_actions": False,
            "registers_private_source_fixtures": False,
            "automatically_approves_fixtures": False,
            "mutates_evidence_or_runtime": False,
            "clears_defects_or_migration_freeze": False,
        },
    }


def preview_fixture_for_fault(
    request: Mapping[str, Any],
    *, repository_root: Path | str | None = None,
) -> dict[str, Any]:
    """Use CAP-238's strict classifier; do not trust a caller's routing verdict."""
    routed = route_local_fault(request)
    owner = routed["subsystem"]
    if routed["manual_triage_required"]:
        return {
            "ok": True, "schema": SCHEMA, "source_capability": SOURCE_CAPABILITY,
            "status": "MANUAL_TRIAGE_REQUIRED", "route_status": routed["status"],
            "fixture": None, "owner_approval_required": True,
            "test_executed": False, "source_parity_verified": False,
        }
    catalog = build_fixture_registry(subsystem=owner, repository_root=repository_root)
    fixture = catalog["fixtures"][0] if catalog["fixtures"] else None
    status = (
        "PIN_REVIEW_REQUIRED" if not fixture or
        not fixture["fixture_file_pin_matched"] else
        "OWNER_SAFETY_REVIEW_REQUIRED" if routed["safety_review_required"] else
        "REPRODUCTION_REVIEW_REQUIRED" if not routed["reproduction_verified"] else
        "OWNER_REVIEW_REQUIRED"
    )
    return {
        "ok": True, "schema": SCHEMA, "source_capability": SOURCE_CAPABILITY,
        "status": status, "route_status": routed["status"],
        "fixture": fixture, "owner_approval_required": True,
        "test_executed": False, "source_parity_verified": False,
    }
