"""Learning Thor Boundary & Consent authority migration."""
from __future__ import annotations

from typing import Any


SCHEMA = "MSC-LEARNING-THOR-BOUNDARY-ADAPTER-1.0"
REPLAY_SCHEMA = "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0"
BOUNDARY_SCHEMA = "MSC-LT-BOUNDARY-GATE-CANDIDATE-1.0"
REGISTRY_SCHEMA = "MSC-LT-BOUNDARY-REGISTRY-CANDIDATE-1.0"
ALLOWED_GATE_KEYS = {
    "friendship_messaging",
    "post_breakup_space",
    "dating_relationship",
    "room_sharing",
    "severe_intoxication_physical_sexual_contact",
    "sober_physical_affection",
    "specific_sexual_consent",
}


def _materialize_learning_thor_boundary_registry_candidate(
    candidate: dict[str, Any],
    registry: dict[str, Any],
    *,
    migration_store: Any,
    relational_store: Any,
    actor: str,
) -> dict[str, Any]:
    if str(candidate.get("status") or "").strip().lower() != "approved":
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_owner_approval",
            "materialized": False,
        }
    if registry.get("status") != "candidate_ready":
        return {
            "ok": False,
            "schema": SCHEMA,
            "status": "rejected_incomplete_boundary_registry",
            "materialized": False,
            "missing_or_changed_required": (
                registry.get("missing_or_changed_required") or []
            ),
        }
    if str(registry.get("authority") or "") != "boundary_consent":
        raise ValueError("Learning Thor boundary registry has wrong authority")
    if bool(registry.get("gate_state_mutated")):
        raise ValueError("boundary registry candidate cannot mutate gate state")
    if bool(registry.get("registry_is_gate_evaluator")):
        raise ValueError("boundary registry candidate cannot evaluate gates")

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
        raise ValueError("boundary registry candidate lacks artifact identity")

    definitions = (
        registry.get("definitions")
        if isinstance(registry.get("definitions"), list)
        else []
    )
    preferences = (
        registry.get("preference_matrix")
        if isinstance(registry.get("preference_matrix"), list)
        else []
    )
    if (
        len(definitions) != 19
        or int(registry.get("definition_count") or 0) != 19
        or len(preferences) != 62
        or int(registry.get("preference_count") or 0) != 62
    ):
        raise ValueError("Learning Thor Boundary List v0.2 registry shape changed")

    item = relational_store.register_boundary_registry_snapshot(
        relation_id=relation_id,
        source_ref=str(
            registry.get("relative_path")
            or candidate.get("relative_path")
            or "Boundary List.md"
        ),
        source_revision_id=source_revision_id,
        registry_version=str(
            registry.get("registry_version") or ""
        ),
        compiled_at=registry.get("compiled_at"),
        source_tier=str(registry.get("source_tier") or "tier1"),
        definitions=definitions,
        interpretation_rules=(
            registry.get("interpretation_rules") or []
        ),
        preference_matrix=preferences,
        architecture=(
            registry.get("architecture")
            if isinstance(registry.get("architecture"), dict)
            else {}
        ),
        note=(
            "Migrated Learning Thor Boundary List v0.2 registry; "
            f"artifact={artifact_id}; source_revision={source_revision_id}"
        ),
        actor=str(actor or "owner-admin"),
    )
    return {
        "ok": True,
        "schema": SCHEMA,
        "status": "materialized_boundary_registry",
        "materialized": True,
        "relation_id": relation_id,
        "registry_id": item.get("registry_id"),
        "registry_version": item.get("registry_version"),
        "definition_count": len(item.get("definitions") or []),
        "preference_count": len(item.get("preference_matrix") or []),
        "deduplicated": bool(item.get("deduplicated")),
        "gate_state_mutated": False,
        "writes": {
            "boundary_registry": True,
            "relational_gate": False,
            "evidence_event": False,
            "relational_wall": False,
            "calibration_state": False,
        },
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
    registry = (
        payload.get("boundary_registry_candidate")
        if isinstance(payload.get("boundary_registry_candidate"), dict)
        else {}
    )
    if registry.get("schema") == REGISTRY_SCHEMA:
        return _materialize_learning_thor_boundary_registry_candidate(
            candidate,
            registry,
            migration_store=migration_store,
            relational_store=relational_store,
            actor=actor,
        )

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
