"""Owner-explicit bootstrap for the Learning Thor project inside MSC.

Source labels such as Thor, Els, Ellie, or Elli are useful migration hints, but
are never treated as canonical Human Identity IDs. A project relation is created
only from explicit canonical person IDs selected by the owner.
"""
from __future__ import annotations

from typing import Any


SCHEMA = "MSC-LEARNING-THOR-PROJECT-BOOTSTRAP-1.0"
SOURCE_LABELS = {
    "actor": ["Thor"],
    "counterpart": ["Els", "Ellie", "Elli"],
}


def _person(identity_store: Any, person_id: str) -> dict[str, Any]:
    person_id = str(person_id or "").strip()
    if not person_id:
        raise ValueError("canonical person id is required")
    item = identity_store.get_person(person_id)
    person = item.get("person") if isinstance(item, dict) else None
    if not isinstance(person, dict):
        raise ValueError(f"Human Identity returned no person for {person_id}")
    if str(person.get("status") or "active").strip().lower() != "active":
        raise ValueError(f"Human Identity person is not active: {person_id}")
    return person


def preview_learning_thor_bootstrap(
    plan: dict[str, Any],
    identity_store: Any,
) -> dict[str, Any]:
    if str(plan.get("migration_type") or "") != "learning_thor":
        raise ValueError("plan is not a Learning Thor migration")

    bundle = plan.get("bundle") if isinstance(plan.get("bundle"), dict) else {}
    project = bundle.get("project") if isinstance(bundle.get("project"), dict) else {}
    resolutions = {}
    for role, labels in SOURCE_LABELS.items():
        resolutions[role] = [
            {
                "source_label": label,
                **identity_store.resolve_reference(label),
            }
            for label in labels
        ]

    existing_binding = next(
        (
            item
            for item in (plan.get("targets") or [])
            if item.get("target_kind") == "relational_project"
        ),
        None,
    )
    return {
        "ok": True,
        "schema": SCHEMA,
        "plan_id": plan.get("plan_id"),
        "plan_status": plan.get("status"),
        "project_id": project.get("project_id") or "learning-thor",
        "project_title": project.get("title") or "Learning Thor",
        "source_label_resolutions": resolutions,
        "existing_binding": existing_binding,
        "project_summary": project.get("summary") or {},
        "project_gaps": project.get("gaps") or [],
        "policy": {
            "preview_only": True,
            "source_labels_are_not_identity_ids": True,
            "counterpart_aliases_auto_merged": False,
            "canonical_actor_person_id_required": True,
            "canonical_counterpart_person_id_required": True,
            "relation_created_automatically": False,
            "historical_state_imported_automatically": False,
            "wall_values_imported_automatically": False,
            "runtime_executed_automatically": False,
        },
    }


def bootstrap_learning_thor_project(
    plan: dict[str, Any],
    identity_store: Any,
    relational_store: Any,
    *,
    actor_person_id: str,
    counterpart_person_id: str,
    owner_actor: str,
) -> dict[str, Any]:
    if str(plan.get("migration_type") or "") != "learning_thor":
        raise ValueError("plan is not a Learning Thor migration")
    if str(plan.get("status") or "") not in {"running", "applied"}:
        raise ValueError(
            "Learning Thor project binding requires a running or applied migration"
        )
    owner_actor = str(owner_actor or "").strip()
    if not owner_actor:
        raise ValueError("owner_actor is required")

    actor_person = _person(identity_store, actor_person_id)
    counterpart_person = _person(identity_store, counterpart_person_id)
    actor_id = str(actor_person.get("person_id") or "").strip()
    counterpart_id = str(counterpart_person.get("person_id") or "").strip()
    if actor_id == counterpart_id:
        raise ValueError("actor and counterpart must be different canonical people")

    bundle = plan.get("bundle") if isinstance(plan.get("bundle"), dict) else {}
    project = bundle.get("project") if isinstance(bundle.get("project"), dict) else {}
    summary = project.get("summary") if isinstance(project.get("summary"), dict) else {}

    relation = relational_store.create_relation(
        person_a_id=actor_id,
        person_b_id=counterpart_id,
        label="Learning Thor",
        metadata={
            "source_project": "Learning Thor",
            "migration_plan_id": plan.get("plan_id"),
            "project_id": project.get("project_id") or "learning-thor",
            "project_blueprint_schema": project.get("schema"),
            "architecture_markers": project.get("architecture_markers") or [],
            "actor_person_id": actor_id,
            "counterpart_person_id": counterpart_id,
            "source_labels": SOURCE_LABELS,
            "project_runtime_binding": "msc_native",
            "project_bootstrap_ready": bool(summary.get("project_bootstrap_ready")),
            "hidden_private_state_oracle": False,
            "historical_replay_reinfers": False,
            "historical_replay_recalibrates": False,
            "wall_values_imported_automatically": False,
        },
        actor=owner_actor,
    )

    return {
        "ok": True,
        "schema": SCHEMA,
        "plan_id": plan.get("plan_id"),
        "project_id": project.get("project_id") or "learning-thor",
        "relation": relation,
        "actor": {
            "person_id": actor_id,
            "display_name": actor_person.get("display_name"),
        },
        "counterpart": {
            "person_id": counterpart_id,
            "display_name": counterpart_person.get("display_name"),
        },
        "source_label_bindings": {
            **{
                label: actor_id
                for label in SOURCE_LABELS["actor"]
            },
            **{
                label: counterpart_id
                for label in SOURCE_LABELS["counterpart"]
            },
        },
        "components": project.get("components") or [],
        "project_gaps": project.get("gaps") or [],
        "policy": {
            "owner_explicit_identity_binding": True,
            "source_alias_merge_performed": False,
            "source_label_bindings_project_scoped": True,
            "human_identity_aliases_created": False,
            "historical_state_imported": False,
            "wall_values_imported": False,
            "runtime_executed": False,
            "owner_review_gates_preserved": True,
        },
    }
