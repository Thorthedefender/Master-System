"""Learning Thor project topology and MSC-native binding plan.

This module does not execute relationship inference and does not import raw
project bytes. It describes how the accepted Learning Thor runtime architecture
maps onto already-built MSC services so migration can bind/reconcile the project
without cloning a second runtime beside MSC.
"""
from __future__ import annotations

from collections import Counter
from pathlib import PurePosixPath
from typing import Any


SCHEMA = "MSC-LEARNING-THOR-PROJECT-BLUEPRINT-1.0"

# The old project used these service names explicitly in its V2.2 cold-start
# contract. MSC implements the same responsibilities inside the relational
# runtime control plane rather than recreating one class per legacy service.
CONTROL_PLANE_BINDINGS = {
    "DayRolloverManager": {
        "implementation": "services/relational/msc_relational_runtime.py",
        "binding": "RelationalRuntimeController.run + PRE_ANALYTIC_STAGES",
    },
    "CurrentHeadResolver": {
        "implementation": "services/relational/msc_relational_runtime.py",
        "binding": "RelationalRuntimeController._latest_heads",
    },
    "FeatureRuntimeManager": {
        "implementation": "services/relational/msc_relational_runtime.py",
        "binding": "FEATURE_REGISTRY + explicit feature result ledger",
    },
    "RuntimePersistenceManager": {
        "implementation": "services/relational/msc_relational_runtime.py",
        "binding": "runtime heads/runs/stages/receipts + readback verification",
    },
}

COMPONENTS = [
    {
        "component_id": "runtime_control_plane",
        "title": "Growth Engine V2.2 control plane",
        "legacy_roles": [
            "orchestrator",
            "DayRolloverManager",
            "CurrentHeadResolver",
            "FeatureRuntimeManager",
            "RuntimePersistenceManager",
        ],
        "implementation": [
            "services/relational/msc_relational_runtime.py",
        ],
        "artifact_classes": [
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
            "PERSONAL_GROWTH_RUNTIME",
            "PROTOCOL_OR_ARCHITECTURE",
            "PROJECT_CONTROL_LIST",
        ],
        "path_tokens": [
            "growth engine runtime/",
            "boot_manifest",
            "execution_plan",
            "feature_registry",
            "runtime_state",
            "current_heads",
        ],
        "required_source": True,
        "match_mode": "path_required",
        "binding_kind": "native",
    },
    {
        "component_id": "evidence_engine",
        "title": "Evidence / provenance engine",
        "legacy_roles": [
            "source decoder",
            "evidence governance",
            "provenance",
            "coverage",
        ],
        "implementation": [
            "services/ingest/msc_ingest_content_analysis.py",
            "services/ingest/msc_ingest_projection_store.py",
            "services/fabric/msc_memory_fabric.py",
        ],
        "artifact_classes": [
            "RAW_SCREENSHOT",
            "CURRENT_TIMELINE",
            "CANONICAL_HISTORICAL_RECONSTRUCTION",
        ],
        "path_tokens": [
            "source screenshots/",
            "timeline",
            "historical reconstruction",
        ],
        "required_source": True,
        "binding_kind": "native",
    },
    {
        "component_id": "relationship_state_engine",
        "title": "Relationship state / wall engine",
        "legacy_roles": [
            "relationship state",
            "wall state",
            "floors",
            "ratchets",
            "formal state",
        ],
        "implementation": [
            "services/relational/msc_relational_calibration_store.py",
            "services/relational/msc_relational_calibration_overlay.py",
        ],
        "artifact_classes": [
            "CURRENT_WALL_OR_RECALCULATION",
            "CANONICAL_HISTORICAL_RECONSTRUCTION",
            "CALIBRATION",
        ],
        "path_tokens": [
            "master wall",
            "live wall",
            "recalculation",
            "calibration",
        ],
        "required_source": True,
        "binding_kind": "native",
    },
    {
        "component_id": "action_sensor_decoder",
        "title": "Action sensor / source decoder",
        "legacy_roles": [
            "telegram decoder",
            "action sensor",
            "directedness",
            "initiator",
            "reciprocity",
            "sustain",
            "escalation",
        ],
        "implementation": [
            "services/relational/msc_interaction_decoder.py",
        ],
        "artifact_classes": [
            "DECODER",
            "PROTOCOL_OR_ARCHITECTURE",
        ],
        "path_tokens": [
            "decoder",
            "file decryption",
            "action sensor",
        ],
        "required_source": True,
        "binding_kind": "native",
    },
    {
        "component_id": "boundary_consent_engine",
        "title": "Boundary / consent authority",
        "legacy_roles": [
            "boundary engine",
            "consent gate authority",
        ],
        "implementation": [
            "services/relational/msc_relational_calibration_store.py",
        ],
        "artifact_classes": [
            "PROTOCOL_OR_ARCHITECTURE",
            "CALIBRATION",
        ],
        "path_tokens": [
            "boundary",
            "consent",
            "gate",
        ],
        "required_source": True,
        "match_mode": "path_required",
        "binding_kind": "native_authority_separated",
    },
    {
        "component_id": "temporal_historian",
        "title": "Temporal historian / context",
        "legacy_roles": [
            "temporal historian",
            "context",
            "manual context",
            "cross-day state",
            "cross-channel context",
        ],
        "implementation": [
            "services/relational/msc_relational_historian.py",
            "services/relational/msc_relational_runtime.py",
        ],
        "artifact_classes": [
            "CURRENT_TIMELINE",
            "CANONICAL_HISTORICAL_RECONSTRUCTION",
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
        ],
        "path_tokens": [
            "timeline",
            "temporal",
            "event ledger",
            "event register",
        ],
        "required_source": True,
        "binding_kind": "native",
    },
    {
        "component_id": "actor_regulation_engine",
        "title": "Actor regulation / growth channel",
        "legacy_roles": [
            "Thor internal telemetry",
            "alarm model",
            "regulation",
            "skill model",
        ],
        "implementation": [
            "services/relational/msc_relational_growth.py",
            "services/fabric/msc_homeostasis_fabric.py",
            "services/fabric/msc_skill_fabric.py",
        ],
        "artifact_classes": [
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
            "PERSONAL_GROWTH_RUNTIME",
        ],
        "path_tokens": [
            "growth engine",
            "personal growth",
            "thor runtime",
            "regulation",
        ],
        "required_source": False,
        "binding_kind": "native_composite",
    },
    {
        "component_id": "calibration_engine",
        "title": "Calibration / wall overlay",
        "legacy_roles": [
            "calibration",
            "sensor-wall co-calibration",
            "floor ratchet governance",
        ],
        "implementation": [
            "services/relational/msc_relational_calibration_registry.py",
            "services/relational/msc_relational_calibration_overlay.py",
        ],
        "artifact_classes": [
            "CALIBRATION",
            "CURRENT_WALL_OR_RECALCULATION",
        ],
        "path_tokens": [
            "calibration",
            "muac",
            "overlay",
        ],
        "required_source": True,
        "binding_kind": "native_review_gated",
    },
    {
        "component_id": "forecast_prediction_engine",
        "title": "Forecast / prediction register",
        "legacy_roles": [
            "forecast",
            "prediction",
            "preregistered test",
        ],
        "implementation": [
            "services/relational/msc_relational_prediction_register.py",
            "services/relational/msc_relational_simulator.py",
        ],
        "artifact_classes": [
            "FORECAST_OR_PREDICTION",
            "SIMULATION_OR_SANDBOX",
        ],
        "path_tokens": [
            "forecast",
            "prediction",
            "simulator",
            "simulation",
        ],
        "required_source": False,
        "binding_kind": "native_non_observational",
    },
    {
        "component_id": "growth_sirius_engine",
        "title": "Behavioral envelope / Sirius / growth learning",
        "legacy_roles": [
            "behavioral envelope",
            "Sirius sustainability",
            "growth learning",
            "candidate competition",
        ],
        "implementation": [
            "services/relational/msc_relational_growth.py",
        ],
        "artifact_classes": [
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
            "PERSONAL_GROWTH_RUNTIME",
            "CALIBRATION",
        ],
        "path_tokens": [
            "sirius",
            "growth",
            "behavioral envelope",
        ],
        "required_source": False,
        "binding_kind": "native_owner_gated",
    },
    {
        "component_id": "eod_reconciliation",
        "title": "EOD reconciliation / immutable close",
        "legacy_roles": [
            "EOD reconciliation",
            "formal close",
            "next-day checkpoint",
            "writeback receipt",
        ],
        "implementation": [
            "services/relational/msc_relational_eod.py",
            "services/relational/msc_relational_runtime.py",
        ],
        "artifact_classes": [
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
            "CURRENT_WALL_OR_RECALCULATION",
            "CURRENT_TIMELINE",
        ],
        "path_tokens": [
            "eod",
            "next_day",
            "writeback",
            "close receipt",
        ],
        "required_source": True,
        "match_mode": "path_required",
        "binding_kind": "native",
    },
    {
        "component_id": "dashboard",
        "title": "Output-only relational dashboard",
        "legacy_roles": [
            "dashboard",
            "morning operating brief",
        ],
        "implementation": [
            "apps/master-system/web/routes/master/relational/index.html",
            "apps/master-system/web/assets/relational.js",
        ],
        "artifact_classes": [
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
            "PROTOCOL_OR_ARCHITECTURE",
        ],
        "path_tokens": [
            "dashboard_schema",
            "dashboard",
        ],
        "required_source": False,
        "binding_kind": "native_presentation_only",
    },
    {
        "component_id": "project_archive",
        "title": "Project controls / retained architecture archive",
        "legacy_roles": [
            "project control list",
            "architecture",
            "manual protocols",
            "historical migration artifacts",
        ],
        "implementation": [
            "services/ingest/msc_ingest_projection_store.py",
            "services/learning/msc_learning_store.py",
        ],
        "artifact_classes": [
            "PROTOCOL_OR_ARCHITECTURE",
            "PROJECT_CONTROL_LIST",
            "MODEL_OR_PROJECT_ARTIFACT",
        ],
        "path_tokens": [
            "architecture",
            "protocol",
            "control",
            "handoff",
        ],
        "required_source": False,
        "binding_kind": "native_provenance_only",
    },
]


def _artifact_matches(
    artifact: dict[str, Any],
    component: dict[str, Any],
) -> bool:
    artifact_class = str(artifact.get("artifact_class") or "").strip().upper()
    class_match = artifact_class in set(component.get("artifact_classes") or [])
    path = str(artifact.get("relative_path") or "").replace("\\", "/").lower()
    path_match = any(
        token in path
        for token in (component.get("path_tokens") or [])
    )
    mode = str(component.get("match_mode") or "class_or_path").strip().lower()
    if mode == "path_required":
        return path_match
    if mode == "class_and_path":
        return class_match and path_match
    return class_match or path_match


def _architecture_markers(artifacts: list[dict[str, Any]]) -> list[str]:
    markers: set[str] = set()
    for artifact in artifacts:
        path = str(artifact.get("relative_path") or "").lower()
        checks = {
            "V2.2": ("v2.2", "v2_2"),
            "V2.0-RC8": ("rc8", "v2_rc8", "v2.0 rc8"),
            "V2.0-RC7": ("rc7", "v2_rc7", "v2.0-rc7"),
            "LT-MUAC-0.3_R6": ("muac-0.3", "muac_0.3", "r6"),
        }
        for label, tokens in checks.items():
            if any(token in path for token in tokens):
                markers.add(label)
    return sorted(markers)


def build_learning_thor_project(
    artifacts: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build a deterministic, read-only project-to-MSC binding blueprint."""
    clean = [dict(item) for item in artifacts if isinstance(item, dict)]
    class_counts = Counter(
        str(item.get("artifact_class") or "").strip().upper()
        for item in clean
        if str(item.get("artifact_class") or "").strip()
    )
    person_counts = Counter()
    for item in clean:
        for raw in item.get("related_person_refs") or []:
            value = str(raw or "").strip()
            if value:
                person_counts[value] += 1

    components = []
    gaps = []
    for spec in COMPONENTS:
        matches = [
            item for item in clean
            if _artifact_matches(item, spec)
        ]
        paths = sorted({
            str(item.get("relative_path") or "")
            for item in matches
            if str(item.get("relative_path") or "")
        })
        source_status = "present" if matches else "not_present"
        component = {
            "component_id": spec["component_id"],
            "title": spec["title"],
            "legacy_roles": list(spec["legacy_roles"]),
            "implementation": list(spec["implementation"]),
            "binding_kind": spec["binding_kind"],
            "match_mode": spec.get("match_mode") or "class_or_path",
            "runtime_binding": "implemented",
            "source_status": source_status,
            "source_artifact_count": len(paths),
            "source_artifacts": paths[:100],
            "required_source": bool(spec["required_source"]),
            "owner_review_required": spec["binding_kind"] in {
                "native_review_gated",
                "native_owner_gated",
            },
        }
        components.append(component)
        if component["required_source"] and source_status != "present":
            gaps.append({
                "component_id": component["component_id"],
                "reason": "required Learning Thor source/control artifact not present in migration inventory",
                "runtime_binding": component["runtime_binding"],
                "blocks_raw_corpus_ingest": False,
                "blocks_project_bootstrap": True,
            })

    required = [item for item in components if item["required_source"]]
    covered = [item for item in required if item["source_status"] == "present"]
    return {
        "schema": SCHEMA,
        "project_id": "learning-thor",
        "title": "Learning Thor",
        "migration_strategy": "bind_existing_msc_native_engines_do_not_clone_legacy_runtime",
        "architecture_markers": _architecture_markers(clean),
        "control_plane_bindings": CONTROL_PLANE_BINDINGS,
        "components": components,
        "gaps": gaps,
        "summary": {
            "components": len(components),
            "required_components": len(required),
            "required_source_covered": len(covered),
            "project_bootstrap_ready": len(gaps) == 0,
            "artifact_classes": dict(sorted(class_counts.items())),
            "related_person_references": dict(sorted(person_counts.items())),
        },
        "identity_policy": {
            "source_person_labels_are_not_canonical_identity_ids": True,
            "counterpart_aliases_are_not_assumed": True,
            "canonical_people_must_be_resolved_in_human_identity": True,
            "hidden_private_state_oracle": False,
            "actor_and_counterpart_state_separated": True,
        },
        "runtime_contract": {
            "analytics_before_boot_receipt_forbidden": True,
            "current_heads_resolved_dynamically": True,
            "enabled_feature_must_emit_status": True,
            "silent_feature_omission_forbidden": True,
            "dashboard_output_creates_evidence": False,
            "post_commit_readback_required": True,
            "final_run_receipt_required": True,
            "historical_replay_reinfers": False,
            "historical_replay_recalibrates": False,
        },
    }
