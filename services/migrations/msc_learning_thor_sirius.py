"""Learning Thor Sirius / behavioral-envelope migration."""
from __future__ import annotations

from typing import Any

SCHEMA = "MSC-LEARNING-THOR-SIRIUS-ADAPTER-1.0"
CANDIDATE_SCHEMA = "MSC-LT-SIRIUS-BEHAVIORAL-ENVELOPE-CANDIDATE-1.0"
FEATURE_TYPE = "learning_thor.sirius_behavioral_envelope_artifact"


def materialize_learning_thor_sirius_observation(
    observation: dict[str, Any],
    *,
    source: dict[str, Any],
    migration_store: Any,
    growth_engine: Any,
    actor: str,
) -> dict[str, Any]:
    """Persist historical Sirius state without reopening live execution."""
    if str(observation.get("feature_type") or "") != FEATURE_TYPE:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "not_applicable",
            "materialized": False,
        }
    if str(observation.get("review_state") or "") != "approved":
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_owner_approval",
            "materialized": False,
        }

    value = (
        observation.get("value")
        if isinstance(observation.get("value"), dict)
        else {}
    )
    candidate = (
        value.get("sirius_behavioral_envelope_candidate")
        if isinstance(
            value.get("sirius_behavioral_envelope_candidate"),
            dict,
        )
        else {}
    )
    if candidate.get("schema") != CANDIDATE_SCHEMA:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "not_applicable",
            "materialized": False,
        }
    if candidate.get("status") != "candidate_ready":
        return {
            "ok": False,
            "schema": SCHEMA,
            "status": "rejected_incomplete_sirius_source",
            "materialized": False,
            "missing_required": candidate.get("missing_required") or [],
        }
    if not bool(candidate.get("historical_at_import")):
        raise ValueError("Learning Thor Sirius migration must remain historical")

    metadata = (
        source.get("metadata")
        if isinstance(source.get("metadata"), dict)
        else {}
    )
    job_id = str(metadata.get("job_id") or "").strip()
    binding = migration_store.learning_thor_project_binding_for_job(job_id) or {}
    relation_id = str(binding.get("relation_id") or "").strip()
    if not relation_id:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_project_binding",
            "materialized": False,
        }

    observation_id = str(observation.get("observation_id") or "").strip()
    artifact_id = str(source.get("source_ref") or "").strip()
    if not observation_id or not artifact_id:
        raise ValueError("Sirius observation lacks provenance identity")
    source_ref = "lt-sirius:" + observation_id + ":" + artifact_id
    kind = str(candidate.get("candidate_kind") or "").strip()

    if kind == "envelope_policy":
        if bool(candidate.get("live_envelope_logic_mutation")):
            raise ValueError("historical envelope source cannot replace live logic")
        definitions = (
            candidate.get("definitions")
            if isinstance(candidate.get("definitions"), list)
            else []
        )
        if int(candidate.get("envelope_count") or 0) != 6:
            raise ValueError("expected six source envelope definitions")
        result = growth_engine.record_historical_envelope_policy(
            relation_id=relation_id,
            source_ref=source_ref,
            source_contract=str(candidate.get("source_contract") or ""),
            definitions=definitions,
            action_frontier_not_consent=bool(
                candidate.get("action_frontier_not_consent")
            ),
            actor=str(actor or "owner-admin"),
        )
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "materialized_historical_envelope_policy",
            "materialized": True,
            "candidate_kind": kind,
            "relation_id": relation_id,
            "policy": result,
            "live_envelope_logic_mutated": False,
            "live_candidate_created": False,
            "live_selection_created": False,
            "counterpart_state_mutation": False,
        }

    if kind == "historical_competition":
        if bool(candidate.get("behavioral_envelope_assigned")):
            raise ValueError(
                "source competition did not assign a behavioral envelope"
            )
        if bool(candidate.get("automatic_live_promotion")):
            raise ValueError("historical competition cannot auto-promote live")
        candidates = (
            candidate.get("candidates")
            if isinstance(candidate.get("candidates"), list)
            else []
        )
        if int(candidate.get("candidate_count") or 0) != 3:
            raise ValueError("expected three historical competition candidates")
        result = growth_engine.record_historical_competition(
            relation_id=relation_id,
            source_ref=source_ref,
            source_date=str(candidate.get("source_date") or ""),
            sirius_status=str(candidate.get("sirius_status") or ""),
            sirius_note=str(candidate.get("sirius_note") or ""),
            candidates=candidates,
            selected_title=candidate.get("selected_title"),
            selected_basis=str(candidate.get("selected_basis") or ""),
            behavioral_envelope_assigned=False,
            owner_review_required=True,
            actor=str(actor or "owner-admin"),
        )
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "materialized_historical_sirius_competition",
            "materialized": True,
            "candidate_kind": kind,
            "relation_id": relation_id,
            "competition": result,
            "live_envelope_logic_mutated": False,
            "live_candidate_created": False,
            "live_selection_created": False,
            "counterpart_state_mutation": False,
        }

    raise ValueError("unsupported Learning Thor Sirius candidate kind")
