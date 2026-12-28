"""CAP-238 local-fault router: deterministic, side-effect-free triage.

Learning Thor C03 describes local fault isolation. This implementation routes a
*declared* fault to its local owner and planned fixture family. It never infers
root cause from untrusted prose, executes a test/fix, closes a defect, clears a
migration freeze, or promotes a declared reproduction to independently verified
evidence. CAP-239..243 own fixtures/runners/live validation/freeze disposition.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from types import MappingProxyType

SCHEMA = "MSC-LOCAL-FAULT-ROUTER-1.0"
ERROR = "MSC-LOCAL-FAULT-238"
SOURCE_CAPABILITY = "CAP-238"
AUDIT_UNIT = "LT-AUDIT-MIG-238"

# Owner paths are routing hints only; no dynamic imports or executable handlers.
OWNER_ROUTES: Mapping[str, tuple[str, str, tuple[str, ...]]] = MappingProxyType({
    "INGEST": ("MSC Ingest", "services/ingest", ("INGEST", "EVIDENCE_PROVENANCE", "LEARNING")),
    "RELATIONAL": ("MSC Relational", "services/relational", ("RELATIONAL", "EVIDENCE_PROVENANCE", "RUNTIME")),
    "IDENTITY": ("MSC Human Identity", "services/identity", ("IDENTITY", "EVIDENCE_PROVENANCE")),
    "LEARNING": ("MSC Learning", "services/learning", ("LEARNING", "EVIDENCE_PROVENANCE", "INGEST")),
    "PROVENANCE": ("MSC provenance and Memory", "services/fabric", ("EVIDENCE_PROVENANCE", "INGEST", "LEARNING")),
    "RUNTIME": ("MSC Master runtime", "server_runtime.py", ("RUNTIME", "PERSISTENCE", "RELATIONAL")),
    "MIGRATION": ("MSC Migration Store", "services/migrations", ("MIGRATION", "INGEST", "EVIDENCE_PROVENANCE")),
    "CONNECTOR": ("MSC Secure Connector", "services/connector", ("CONNECTOR", "RUNTIME")),
})
FAULT_KINDS = frozenset({"PARSER_CONTRACT_MISMATCH","SOURCE_INTEGRITY_MISMATCH","PROVENANCE_LINK_FAILURE","PERSISTENCE_FAILURE","REGRESSION_FAILURE","RUNTIME_EXCEPTION","API_CONTRACT_MISMATCH","SOURCE_PARITY_MISMATCH","CONSENT_GATE_VIOLATION","CROSS_SCOPE_EXPOSURE"})
SAFETY_KINDS = frozenset({"SOURCE_INTEGRITY_MISMATCH","CONSENT_GATE_VIOLATION","CROSS_SCOPE_EXPOSURE"})
# Classification describes a declared report, not a verified incident or
# executable recovery policy. Unknown reports are always manual triage.
TAXONOMY_SCHEMA = "MSC-LOCAL-FAULT-TAXONOMY-1.0"
_TAXONOMY = MappingProxyType({
    "PARSER_CONTRACT_MISMATCH": ("contract","review_required"),
    "API_CONTRACT_MISMATCH": ("contract","review_required"),
    "SOURCE_INTEGRITY_MISMATCH": ("integrity","urgent_review"),
    "SOURCE_PARITY_MISMATCH": ("integrity","review_required"),
    "PROVENANCE_LINK_FAILURE": ("provenance","review_required"),
    "PERSISTENCE_FAILURE": ("persistence","urgent_review"),
    "REGRESSION_FAILURE": ("regression","review_required"),
    "RUNTIME_EXCEPTION": ("runtime","review_required"),
    "CONSENT_GATE_VIOLATION": ("boundary","urgent_review"),
    "CROSS_SCOPE_EXPOSURE": ("boundary","urgent_review"),
})


OWNER_SCOPE_SCHEMA = "MSC-DECLARED-LOCAL-OWNER-1.0"


def _owner_observation(subsystem, owner):
    """A fixed local registry result; not verified runtime dependency impact."""
    if owner is None:
        return {"schema":OWNER_SCOPE_SCHEMA,"status":"manual_triage",
                "declared_subsystem":None,"registered_owner":None,
                "declared_dependency_scopes":[],"runtime_owner_verified":False,
                "dependency_impact_verified":False,"grants_authority":False}
    return {"schema":OWNER_SCOPE_SCHEMA,"status":"fixed_local_registry_match",
            "declared_subsystem":subsystem,"registered_owner":owner[0],
            "declared_dependency_scopes":list(owner[2]),
            "runtime_owner_verified":False,"dependency_impact_verified":False,
            "grants_authority":False}


def _classification(subsystem, fault_kind, reproduction):
    known=subsystem in OWNER_ROUTES and fault_kind in _TAXONOMY
    category,severity=_TAXONOMY[fault_kind] if known else ("unclassified","manual_triage")
    return {"schema":TAXONOMY_SCHEMA,"category":category,"provisional_severity":severity,
            "declared_affected_subsystem":subsystem if known else None,
            "report_state":reproduction,"impact_verified":False,
            "recovery_eligibility":"manual_review_only" if known else "unclassified_manual_triage",
            "automatic_retry_eligible":False,"recovery_execution_authorized":False}


REPRODUCTION_STATES = frozenset({"REPRODUCED", "NOT_REPRODUCED", "UNCONFIRMED"})
INPUT_FIELDS = frozenset({"subsystem", "fault_kind", "reproduction"})
IMPACT_FIELDS = INPUT_FIELDS | {"declared_impact"}
IMPACT_STATES = frozenset({"UNKNOWN", "LOW", "MODERATE", "HIGH"})
IMPACT_SCHEMA = "MSC-LOCAL-FAULT-IMPACT-REVIEW-1.0"


def _impact_review(subsystem, fault_kind, reproduction, declared_impact):
    """Advisory display priority; does not authoritatively measure impact."""
    classification = _classification(subsystem, fault_kind, reproduction)
    if declared_impact == "HIGH":
        priority, reason = "urgent_review", "DECLARED_HIGH_IMPACT_UNVERIFIED"
    elif classification["provisional_severity"] == "urgent_review":
        priority, reason = "urgent_review", "EXISTING_URGENT_CLASSIFICATION"
    elif classification["category"] == "unclassified":
        priority, reason = "manual_triage", "UNCLASSIFIED_REPORT"
    else:
        priority, reason = "review_required", "IMPACT_NOT_INDEPENDENTLY_MEASURED"
    return {"schema": IMPACT_SCHEMA, "declared_impact": declared_impact,
            "measurement_status": "unverified", "impact_verified": False,
            "review_priority": priority, "reason_code": reason,
            "authorizes_action": False}



def _label(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 80:
        raise ValueError(ERROR + ": invalid " + field)
    return value.strip().upper()


def route_local_fault(request: Mapping[str, Any]) -> dict[str, Any]:
    """Return only allowlisted, safe routing hints for one local fault.

    Unsupported labels remain MANUAL_TRIAGE_REQUIRED. Unknown input keys and
    non-string labels fail closed; provided prose, stack traces, IDs, locations,
    hashes and secrets are neither parsed nor echoed back to the caller.
    """
    if not isinstance(request, Mapping):
        raise ValueError(ERROR + ": requires an object")
    if set(request) not in (INPUT_FIELDS, IMPACT_FIELDS):
        raise ValueError(ERROR + ": requires subsystem, fault_kind, reproduction and optional declared_impact")
    subsystem = _label(request["subsystem"], "subsystem")
    fault_kind = _label(request["fault_kind"], "fault_kind")
    reproduction = _label(request["reproduction"], "reproduction")
    if reproduction not in REPRODUCTION_STATES:
        raise ValueError(ERROR + ": unsupported reproduction state")

    declared_impact = _label(request.get("declared_impact", "UNKNOWN"), "declared_impact")
    if declared_impact not in IMPACT_STATES:
        raise ValueError(ERROR + ": unsupported declared impact")

    known = subsystem in OWNER_ROUTES and fault_kind in FAULT_KINDS
    safety = fault_kind in SAFETY_KINDS
    owner = OWNER_ROUTES[subsystem] if known else None
    if not known:
        status = "MANUAL_TRIAGE_REQUIRED"
    elif safety:
        status = "SAFETY_REVIEW_REQUIRED"
    elif reproduction != "REPRODUCED":
        status = "REPRODUCTION_REQUIRED"
    else:
        status = "ROUTED_PENDING_FIXTURE"

    # Explicit scope selection, not an assertion of completed regression work.
    scopes = list(owner[2]) if owner else []
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": SOURCE_CAPABILITY,
        "audit_unit": AUDIT_UNIT,
        "source_ref": "Learning Thor C03 / local-fault router",
        "status": status,
        "fault_classification": _classification(subsystem, fault_kind, reproduction),
        "impact_review": _impact_review(subsystem, fault_kind, reproduction, declared_impact),
        "routing_disposition": "LOCAL_CANDIDATE_ONLY" if known else "UNROUTABLE",
        "subsystem": subsystem if known else "UNCLASSIFIED",
        "fault_kind": fault_kind if fault_kind in FAULT_KINDS else "UNCLASSIFIED",
        "local_owner": owner[0] if owner else None,
        "owner_scope_observation": _owner_observation(subsystem, owner),
        "owner_code_path": owner[1] if owner else None,
        "focused_fixture_family": subsystem if known else None,
        "focused_fixture_registry_state": "PENDING_CAP_239",
        "focused_runner_state": "PENDING_CAP_240",
        "cross_regression_runner_state": "PENDING_CAP_241",
        "cross_regression_scope": scopes,
        "reproduction_claim": reproduction,
        "reproduction_verified": False,
        "evidence_authenticity_verified": False,
        "source_project_parity_verified": False,
        "owner_review_required": True,
        "manual_triage_required": not known,
        "safety_review_required": known and safety,
        "migration_freeze_review_recommended": known and safety,
        "migration_freeze_changed": False,
        "focused_fixture_registered": False,
        "focused_regression_passed": False,
        "cross_regression_passed": False,
        "live_validation_passed": False,
        "repair_executed": False,
        "tests_executed": False,
        "github_actions_started": False,
        "authoritative_write_performed": False,
        "fault_closed": False,
        "suggested_next_gate": (
            "MANUAL_OWNER_TRIAGE" if not known else
            "OWNER_SAFETY_AND_FREEZE_REVIEW" if safety else
            "REPRODUCE_AND_SOURCE_VERIFY" if reproduction != "REPRODUCED" else
            "OWNER_APPROVED_FIXTURE_REGISTRATION"
        ),
        "uncertainty": (
            "A declared fault and reported reproduction are not independently "
            "verified diagnostics. Owner decision, native regression fixture "
            "registration, focused and cross-run acceptance, pending live "
            "validation and freeze disposition are unverified."
        ),
        "authority": {
            "read_only": True,
            "executes_code_or_shell": False,
            "runs_tests_or_github_actions": False,
            "edits_repository_or_source_data": False,
            "approves_repair_or_clears_freeze": False,
            "mutates_runtime_evidence_or_provenance": False,
            "mutates_consent_or_gates": False,
            "fabricates_repair_or_regression_pass": False,
        },
    }
