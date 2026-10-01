"""Learning Thor Boundary & Consent authority migration."""
from __future__ import annotations

from typing import Any


SCHEMA = "MSC-LEARNING-THOR-BOUNDARY-ADAPTER-1.0"
REPLAY_SCHEMA = "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0"
BOUNDARY_SCHEMA = "MSC-LT-BOUNDARY-GATE-CANDIDATE-1.0"
ALLOWED_GATE_KEYS = {
    "friendship_messaging",
    "post_breakup_space",
    "dating_relationship",
    "room_sharing",
    "severe_intoxication_physical_sexual_contact",
    "sober_physical_affection",
    "specific_sexual_consent",
}


def materialize_learning_thor_boundary_candidate(
    candidate: dict[str, Any],
    *,
    migration_store: Any,
    relational_store: Any,
    actor: str,
) -> dict[str, Any]:
    """Install reviewed source-authority gates without promoting state evidence."""
    if not isinstance(candidate, dict):
        raise ValueError("candidate must be an object")
    payload = (
        candidate.get("payload")
        if isinstance(candidate.get("payload"), dict)
        else {}
    )
    if payload.get("schema") != REPLAY_SCHEMA:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "not_applicable",
            "materialized": False,
        }
    boundary = (
        payload.get("boundary_gate_candidate")
        if isinstance(payload.get("boundary_gate_candidate"), dict)
        else {}
    )
    if boundary.get("schema") != BOUNDARY_SCHEMA:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "not_applicable",
            "materialized": False,
        }
    if str(candidate.get("status") or "").strip().lower() != "approved":
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_owner_approval",
            "materialized": False,
        }
    if boundary.get("status") != "candidate_ready":
        return {
            "ok": False,
            "schema": SCHEMA,
            "status": "rejected_incomplete_boundary_authority",
            "materialized": False,
            "reason": "canonical Boundary & Consent source contract is incomplete",
            "missing_or_changed_required": (
                boundary.get("missing_or_changed_required") or []
            ),
        }
    if str(boundary.get("authority") or "") != "boundary_consent":
        raise ValueError("Learning Thor boundary candidate has wrong authority")
    if bool(boundary.get("state_evidence_promoted_to_gate")):
        raise ValueError("state/evidence lines cannot be promoted into gate authority")

    gates = (
        boundary.get("gates")
        if isinstance(boundary.get("gates"), list)
        else []
    )
    keys = {
        str(item.get("gate_key") or "")
        for item in gates
        if isinstance(item, dict)
    }
    if len(gates) != 7 or keys != ALLOWED_GATE_KEYS:
        raise ValueError("Learning Thor boundary candidate gate set changed")

    job_id = str(candidate.get("job_id") or "").strip()
    binding = migration_store.learning_thor_project_binding_for_job(job_id) or {}
    relation_id = str(binding.get("relation_id") or "").strip()
    if not relation_id:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_project_binding",
            "materialized": False,
        }

    artifact_id = str(candidate.get("artifact_id") or "").strip()
    source_revision_id = str(
        candidate.get("artifact_sha256") or ""
    ).strip().lower()
    if not artifact_id or len(source_revision_id) != 64:
        raise ValueError("boundary candidate lacks artifact identity")

    source_horizon = str(boundary.get("source_horizon") or "").strip()
    if not source_horizon:
        raise ValueError("boundary candidate lacks source horizon")
    source_contract = str(
        boundary.get("source_contract")
        or "LT-GROWTH-ENGINE-RC7-CURRENT-GATES"
    ).strip()

    state = relational_store.state(relation_id, limit=200)
    current = {
        (
            str(item.get("gate_key") or ""),
            str(item.get("direction") or ""),
        ): item
        for item in (state.get("active_gates") or [])
    }
    intended = []
    conflicts = []
    for spec in gates:
        gate_key = str(spec.get("gate_key") or "").strip()
        direction = str(spec.get("direction") or "").strip()
        source_marker = (
            "lt-boundary:"
            + source_revision_id
            + ":"
            + gate_key
        )
        existing = current.get((gate_key, direction))
        if existing is not None:
            if (
                "source_marker=" + source_marker
                in str(existing.get("note") or "")
            ):
                intended.append((spec, source_marker, True))
                continue
            conflicts.append(
                {
                    "gate_key": gate_key,
                    "direction": direction,
                    "existing_gate_id": existing.get("gate_id"),
                    "existing_source_decision_id": existing.get(
                        "source_decision_id"
                    ),
                }
            )
        intended.append((spec, source_marker, False))

    if conflicts:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_existing_authority_review",
            "materialized": False,
            "relation_id": relation_id,
            "conflicts": conflicts,
            "writes": {
                "relational_gate": False,
                "evidence_event": False,
                "relational_wall": False,
                "calibration_state": False,
            },
        }

    created = []
    deduplicated = 0
    for spec, source_marker, already_present in intended:
        if already_present:
            deduplicated += 1
            continue
        source_label = str(spec.get("source_label") or "").strip()
        source_status = str(spec.get("source_status") or "").strip()
        created.append(
            relational_store.set_gate(
                relation_id=relation_id,
                gate_key=str(spec.get("gate_key") or ""),
                direction=str(spec.get("direction") or ""),
                gate_type=str(spec.get("gate_type") or ""),
                state=str(spec.get("state") or ""),
                consent_required=bool(spec.get("consent_required")),
                source_event_id=None,
                source_decision_id=None,
                confidence=float(spec.get("confidence") or 1.0),
                note=(
                    "Migrated Learning Thor canonical boundary authority; "
                    f"contract={source_contract}; horizon={source_horizon}; "
                    f"source={source_label}: {source_status}; "
                    f"artifact={artifact_id}; "
                    f"source_marker={source_marker}"
                ),
                authority="boundary_consent",
                actor=str(actor or "owner-admin"),
            )
        )

    return {
        "ok": True,
        "schema": SCHEMA,
        "status": "materialized_boundary_consent_authority",
        "materialized": True,
        "relation_id": relation_id,
        "source_contract": source_contract,
        "source_horizon": source_horizon,
        "gate_count_expected": 7,
        "gate_count_created": len(created),
        "gate_count_deduplicated": deduplicated,
        "deduplicated": len(created) == 0,
        "state_evidence_promoted_to_gate": False,
        "writes": {
            "relational_gate": bool(created),
            "evidence_event": False,
            "relational_wall": False,
            "calibration_state": False,
        },
    }
