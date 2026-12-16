"""Learning Thor Thor-side growth/regulation migration."""
from __future__ import annotations

from typing import Any

SCHEMA = "MSC-LEARNING-THOR-GROWTH-ADAPTER-1.0"
CANDIDATE_SCHEMA = "MSC-LT-GROWTH-TELEMETRY-CANDIDATE-1.0"
FEATURE_TYPE = "learning_thor.growth_telemetry_artifact"


def materialize_learning_thor_growth_observation(
    observation: dict[str, Any],
    *,
    source: dict[str, Any],
    migration_store: Any,
    growth_engine: Any,
    actor: str,
) -> dict[str, Any]:
    """Translate reviewed Thor-side growth telemetry into native historical state."""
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
        value.get("growth_telemetry_candidate")
        if isinstance(value.get("growth_telemetry_candidate"), dict)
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
            "status": "rejected_incomplete_growth_telemetry",
            "materialized": False,
            "missing_required": candidate.get("missing_required") or [],
        }
    if not bool(candidate.get("historical_at_import")):
        raise ValueError("Learning Thor migration telemetry must remain historical")
    if bool(candidate.get("current_telemetry_observed")):
        raise ValueError("historical Learning Thor telemetry cannot be current")
    if bool(candidate.get("counterpart_state_mutation")):
        raise ValueError("Thor-side growth cannot mutate counterpart state")
    if bool(candidate.get("ellie_state_inference_allowed")):
        raise ValueError("Thor-side growth cannot infer Ellie state")

    metadata = (
        source.get("metadata")
        if isinstance(source.get("metadata"), dict)
        else {}
    )
    job_id = str(metadata.get("job_id") or "").strip()
    binding = migration_store.learning_thor_project_binding_for_job(job_id) or {}
    relation_id = str(binding.get("relation_id") or "").strip()
    actor_person_id = str(binding.get("actor_person_id") or "").strip()
    if not relation_id or not actor_person_id:
        return {
            "ok": True,
            "schema": SCHEMA,
            "status": "waiting_project_binding",
            "materialized": False,
        }

    observation_id = str(observation.get("observation_id") or "").strip()
    artifact_id = str(source.get("source_ref") or "").strip()
    observed_at = str(candidate.get("observed_at") or "").strip()
    observed_at_precision = str(
        candidate.get("observed_at_precision") or ""
    ).strip()
    source_scope_end = str(candidate.get("source_scope_end") or "").strip()
    if not observation_id or not artifact_id or not observed_at:
        raise ValueError("growth observation lacks provenance identity")
    if observed_at_precision != "date":
        raise ValueError("growth observation time precision contract changed")

    telemetry = (
        candidate.get("regulation_telemetry")
        if isinstance(candidate.get("regulation_telemetry"), dict)
        else {}
    )
    classifications = (
        candidate.get("growth_classifications")
        if isinstance(candidate.get("growth_classifications"), dict)
        else {}
    )
    if len(telemetry) != 5:
        raise ValueError("expected five explicit regulation telemetry fields")

    evidence = {
        "source_contract": candidate.get("source_contract"),
        "source_date": candidate.get("source_date"),
        "observed_at": observed_at,
        "observed_at_precision": observed_at_precision,
        "source_scope_end": source_scope_end or None,
        "historical_at_import": True,
        "overall_classification": candidate.get("overall_classification"),
        "regulation_telemetry": telemetry,
        "growth_classifications": classifications,
        "source_observation_id": observation_id,
        "source_artifact_id": artifact_id,
        "counterpart_state_mutation": False,
        "candidate_metrics": None,
        "sirius_candidate_created": False,
    }
    opportunity = growth_engine.upsert_opportunity(
        relation_id=relation_id,
        person_id=actor_person_id,
        code="LT-REGULATION-FAULT-CONTAINMENT",
        title="Historical regulation / fault-containment integration",
        description=(
            "Reviewed Learning Thor Thor-side regulation telemetry imported as "
            "historical growth evidence. It is not current telemetry and cannot "
            "move counterpart relational state."
        ),
        status=str(candidate.get("growth_status") or "WATCH"),
        current_telemetry_observed=False,
        telemetry_refs=[observation_id, artifact_id],
        evidence=evidence,
        actor=str(actor or "owner-admin"),
    )

    homeostasis_result = None
    homeostasis = (
        candidate.get("homeostasis_resource")
        if isinstance(candidate.get("homeostasis_resource"), dict)
        else {}
    )
    if growth_engine.homeostasis_store is not None and homeostasis:
        record = getattr(
            growth_engine.homeostasis_store,
            "record_historical_resource",
            None,
        )
        if record is None:
            raise ValueError("Homeostasis store lacks historical import support")
        homeostasis_result = record(
            source_ref="lt-growth:" + observation_id + ":homeostasis",
            resource_id=str(homeostasis.get("resource_id") or ""),
            resource_kind=str(homeostasis.get("resource_kind") or ""),
            state=(
                homeostasis.get("state")
                if isinstance(homeostasis.get("state"), dict)
                else {}
            ),
            source="Learning Thor / " + str(candidate.get("source_contract") or ""),
            observed_at=observed_at,
            confidence=1.0,
        )

    skill_result = None
    skill = (
        candidate.get("historical_skill")
        if isinstance(candidate.get("historical_skill"), dict)
        else {}
    )
    if growth_engine.skill_store is not None and skill:
        record = getattr(
            growth_engine.skill_store,
            "record_historical_skill",
            None,
        )
        if record is None:
            raise ValueError("Skill store lacks historical import support")
        procedure = (
            skill.get("procedure")
            if isinstance(skill.get("procedure"), list)
            else []
        )
        skill_result = record(
            source_ref="lt-growth:" + observation_id + ":skill",
            name=str(skill.get("name") or ""),
            description=(
                "Learning Thor source-described correct-attribution skill; "
                "preserved as historical provenance and not activated automatically. "
                "Source level: "
                + str(skill.get("source_level") or "unknown")
            ),
            steps=procedure,
            tags=[
                "learning-thor",
                "historical",
                "regulation",
                "correct-attribution",
                "fault-containment",
            ],
            confidence=1.0,
            observed_at=observed_at,
        )

    return {
        "ok": True,
        "schema": SCHEMA,
        "status": "materialized_historical_growth",
        "materialized": True,
        "relation_id": relation_id,
        "actor_person_id": actor_person_id,
        "opportunity_id": opportunity.get("opportunity_id"),
        "historical_at_import": True,
        "current_telemetry_observed": False,
        "counterpart_state_mutation": False,
        "sirius_candidate_created": False,
        "homeostasis": homeostasis_result,
        "skill": skill_result,
        "writes": {
            "relational_growth_opportunity": True,
            "homeostasis_historical": bool(homeostasis_result),
            "skill_historical": bool(skill_result),
            "homeostasis_current": False,
            "skill_active": False,
            "counterpart_relational_state": False,
        },
    }
