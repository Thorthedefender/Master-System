"""First-class native adapter registry for Learning Thor migration.

These are not optional external HTTP destination adapters. They are MSC-native
projection/migration adapters that bind a trusted Learning Thor package into
existing authoritative MSC services while preserving review boundaries.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any


SCHEMA = "MSC-LEARNING-THOR-NATIVE-ADAPTERS-1.0"


@dataclass(frozen=True)
class NativeAdapterSpec:
    adapter_id: str
    title: str
    owner: str
    implementation: str
    purpose: str
    owner_review_required: bool
    authoritative_write_scope: tuple[str, ...]
    artifact_classes: tuple[str, ...] = ()
    control_schemas: tuple[str, ...] = ()
    package_required: bool = True
    match_all_trusted: bool = False

    def public(self) -> dict[str, Any]:
        item = asdict(self)
        item["authoritative_write_scope"] = list(self.authoritative_write_scope)
        item["artifact_classes"] = list(self.artifact_classes)
        item["control_schemas"] = list(self.control_schemas)
        return item


ADAPTERS: tuple[NativeAdapterSpec, ...] = (
    NativeAdapterSpec(
        adapter_id="lt-project-artifact-index",
        title="Learning Thor Project Artifact Index Adapter",
        owner="project_registry",
        implementation="services/projects/msc_project_registry.py",
        purpose=(
            "Link every trusted Learning Thor artifact into the first-class MSC "
            "Project Registry with SHA/path/class/era/domain/route provenance "
            "without copying raw bytes out of Ingest."
        ),
        owner_review_required=False,
        authoritative_write_scope=("project_artifact_link",),
        match_all_trusted=True,
    ),
    NativeAdapterSpec(
        adapter_id="lt-growth-telemetry",
        title="Learning Thor Thor-Side Growth Telemetry Adapter",
        owner="learning+relational_growth+homeostasis+skills+project_registry",
        implementation="services/migrations/msc_learning_thor_growth.py",
        purpose=(
            "Project trusted Growth Engine and personal-growth runtime artifacts "
            "into an owner-reviewed Thor-side telemetry lane and translate exact "
            "reviewed regulation state into native historical Growth, Homeostasis, "
            "and Skill provenance without promoting historical telemetry to live "
            "state or moving counterpart relational state."
        ),
        owner_review_required=True,
        authoritative_write_scope=(
            "learning_observation_candidate",
            "project_artifact_link",
            "relational_growth_opportunity",
            "homeostasis_historical",
            "skill_historical",
        ),
        artifact_classes=(
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
            "PERSONAL_GROWTH_RUNTIME",
        ),
    ),
    NativeAdapterSpec(
        adapter_id="lt-longitudinal-manual-report",
        title="Learning Thor Tier-2 Longitudinal Report Adapter",
        owner="context_manual+learning+project_registry",
        implementation="services/migrations/msc_learning_thor_context.py",
        purpose=(
            "Preserve explicitly labeled Learning Thor user longitudinal reports "
            "as owner-reviewed Tier-2 Context/Manual priors with exact report "
            "text/provenance. Reports remain lower-tier context and cannot become "
            "direct observation, hidden-state truth, relationship-state movement, "
            "consent, selection, or enactment without stronger corroboration."
        ),
        owner_review_required=True,
        authoritative_write_scope=(
            "learning_observation_candidate",
            "relational_context_record",
        ),
    ),
    NativeAdapterSpec(
        adapter_id="lt-sirius-behavioral-envelope",
        title="Learning Thor Sirius / Behavioral Envelope Adapter",
        owner="relational_growth",
        implementation="services/migrations/msc_learning_thor_sirius.py",
        purpose=(
            "Preserve exact Learning Thor behavioral-envelope policy and "
            "Sirius-filtered historical candidate competitions inside the native "
            "Growth engine without inventing missing per-candidate envelope labels "
            "or reopening historical objectives as live selections."
        ),
        owner_review_required=True,
        authoritative_write_scope=(
            "relational_growth_envelope_policy_history",
            "relational_growth_historical_competition",
        ),
    ),
    NativeAdapterSpec(
        adapter_id="lt-prediction-register",
        title="Learning Thor Naturalistic Prediction Register Adapter",
        owner="relational_prediction_register",
        implementation="services/migrations/msc_learning_thor_prediction.py",
        purpose=(
            "Translate only preregistered Learning Thor predictions that carry "
            "an evidence cutoff plus explicit hit and miss conditions into MSC's "
            "native naturalistic Prediction Register after owner review."
        ),
        owner_review_required=True,
        authoritative_write_scope=("relational_prediction_register",),
        artifact_classes=("FORECAST_OR_PREDICTION",),
    ),
    NativeAdapterSpec(
        adapter_id="lt-model-artifact",
        title="Learning Thor Non-Observational Model Artifact Adapter",
        owner="learning+project_registry",
        implementation="server_runtime.py",
        purpose=(
            "Project trusted forecast, prediction, and simulation artifacts into "
            "reviewable model-output learning records without treating model "
            "output as observation, consent, relationship state, or a live forecast."
        ),
        owner_review_required=True,
        authoritative_write_scope=("learning_observation_candidate", "project_artifact_link"),
        artifact_classes=(
            "FORECAST_OR_PREDICTION",
            "SIMULATION_OR_SANDBOX",
        ),
    ),
    NativeAdapterSpec(
        adapter_id="lt-current-day-action-register",
        title="Learning Thor Current-Day Action Register Adapter",
        owner="project_registry+relational",
        implementation="services/ingest/msc_ingest_content_analysis.py",
        purpose=(
            "Recognize the legacy GE current-day event register and automatically "
            "preserve it as frozen Project Registry history. Exact packet/source "
            "timing is retained, while pending/unseen packets and Growth-runtime "
            "copies never become live counterpart evidence automatically."
        ),
        owner_review_required=False,
        authoritative_write_scope=("project_historical_state",),
        control_schemas=(
            "LT-GE-CURRENT-DAY-EVENT-REGISTER-1.0",
            "LT-GE-CURRENT-DAY-EVENT-REGISTER-1.1",
        ),
    ),
    NativeAdapterSpec(
        adapter_id="lt-system-definition",
        title="Learning Thor System / Engine Definition Adapter",
        owner="system_registry",
        implementation="services/ingest/msc_ingest_projection_store.py",
        purpose=(
            "Recognize trusted decoder, calibration, runtime, protocol, control, "
            "simulation, and forecast artifacts as System Registry review candidates "
            "even when generic filename heuristics are insufficient."
        ),
        owner_review_required=True,
        authoritative_write_scope=("system_registry_candidate",),
        artifact_classes=(
            "DECODER",
            "CALIBRATION",
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
            "PERSONAL_GROWTH_RUNTIME",
            "PROTOCOL_OR_ARCHITECTURE",
            "PROJECT_CONTROL_LIST",
            "MODEL_OR_PROJECT_ARTIFACT",
            "SIMULATION_OR_SANDBOX",
            "FORECAST_OR_PREDICTION",
        ),
    ),
    NativeAdapterSpec(
        adapter_id="lt-raw-evidence-bridge",
        title="Learning Thor Raw Screenshot Evidence Bridge",
        owner="ingest+relational_action_sensor",
        implementation=(
            "services/ingest/msc_ingest_package.py+"
            "services/migrations/msc_learning_thor_interaction.py"
        ),
        purpose=(
            "Carry trusted raw/recovered Learning Thor screenshots out of "
            "provenance-only storage into native evidence. Every reviewed raw "
            "asset becomes an evidence event; screenshots with explicit package "
            "canonical decode references additionally feed the interaction "
            "decoder without OCR or invented image semantics."
        ),
        owner_review_required=True,
        authoritative_write_scope=(
            "relational_evidence_event",
            "relational_action_observation",
        ),
        artifact_classes=(
            "RAW_SCREENSHOT",
            "RAW_SCREENSHOT_CURRENT_RECOVERED",
            "RAW_SCREENSHOT_HISTORICAL_RECOVERED",
        ),
    ),
    NativeAdapterSpec(
        adapter_id="lt-interaction-action-sensor",
        title="Learning Thor Interaction / Action-Sensor Adapter",
        owner="relational_action_sensor",
        implementation="services/migrations/msc_learning_thor_interaction.py",
        purpose=(
            "Feed reviewed structured Learning Thor interaction observations "
            "through MSC's deterministic interaction decoder and materialize "
            "directedness, initiation, minimal formal-reply reciprocity, sustain, "
            "and explicitly supplied action-sensor fields into native relational "
            "events/actions. Derived Growth copies remain non-live."
        ),
        owner_review_required=True,
        authoritative_write_scope=(
            "relational_evidence_event",
            "relational_action_observation",
        ),
    ),
    NativeAdapterSpec(
        adapter_id="lt-timeline-historian",
        title="Learning Thor Timeline / Historian Adapter",
        owner="relational_historian+relational_runtime",
        implementation="services/migrations/msc_learning_thor_timeline.py",
        purpose=(
            "Expand reviewed LT event-ledger, timeline-index, current-timeline, "
            "and historical-reconstruction chronology into provenance-bearing "
            "MSC historian events and temporal samples. Derived chronology stays "
            "non-live and cannot mutate wall, calibration, gates, or forecasts."
        ),
        owner_review_required=True,
        authoritative_write_scope=(
            "relational_evidence_event",
            "relational_temporal_sample",
        ),
    ),
    NativeAdapterSpec(
        adapter_id="lt-wall-recalculation",
        title="Learning Thor Wall / Recalculation Adapter",
        owner="relational_wall+relational_runtime",
        implementation="services/migrations/msc_learning_thor_wall.py",
        purpose=(
            "Translate exact reviewed Learning Thor wall/recalculation state "
            "into immutable native migration snapshots. Historical snapshots "
            "remain frozen; only an explicitly official current live wall with "
            "a supported measurement architecture may seed current runtime state."
        ),
        owner_review_required=True,
        authoritative_write_scope=(
            "relational_migration_wall_snapshot",
            "relational_snapshot_coordinates",
        ),
        artifact_classes=("CURRENT_WALL_OR_RECALCULATION",),
    ),
    NativeAdapterSpec(
        adapter_id="lt-relational-replay",
        title="Learning Thor Relational Replay Adapter",
        owner="relational",
        implementation="services/migrations/msc_learning_thor_replay.py",
        purpose=(
            "Cross-project trusted screenshots, timelines, historical "
            "reconstructions, wall/recalculation artifacts, and calibration "
            "evidence into owner-reviewed relational replay candidates without "
            "rerouting the original artifact."
        ),
        owner_review_required=True,
        authoritative_write_scope=("relational_evidence_event",),
        artifact_classes=(
            "RAW_SCREENSHOT",
            "RAW_SCREENSHOT_CURRENT_RECOVERED",
            "RAW_SCREENSHOT_HISTORICAL_RECOVERED",
            "CURRENT_TIMELINE",
            "CURRENT_WALL_OR_RECALCULATION",
            "CANONICAL_HISTORICAL_RECONSTRUCTION",
            "CALIBRATION",
        ),
    ),
    NativeAdapterSpec(
        adapter_id="lt-boot-manifest",
        title="Learning Thor V2.2 Boot Manifest Adapter",
        owner="project_registry+relational_runtime",
        implementation="services/migrations/msc_learning_thor_boot_manifest.py",
        purpose=(
            "Decode the exact LT-GE-BOOT-MANIFEST-1.4 control contract and "
            "translate its legacy cold-start service requirements into an MSC-native "
            "Project boot profile with component readiness and source provenance."
        ),
        owner_review_required=True,
        authoritative_write_scope=("project_boot_profile",),
        control_schemas=("LT-GE-BOOT-MANIFEST-1.4",),
    ),
    NativeAdapterSpec(
        adapter_id="lt-current-heads",
        title="Learning Thor Current Heads Native Seed Adapter",
        owner="relational_runtime",
        implementation="services/migrations/msc_learning_thor_current_heads.py",
        purpose=(
            "Decode exact LT-GE-CURRENT-HEADS-1.1 head lineage and translate "
            "formal-head date, runtime horizon, architecture/cutover references, "
            "and safe boot head references into a native relational migration seed "
            "without importing legacy numeric wall state."
        ),
        owner_review_required=True,
        authoritative_write_scope=("relational_migration_head_seed",),
        control_schemas=("LT-GE-CURRENT-HEADS-1.1",),
    ),
    NativeAdapterSpec(
        adapter_id="lt-runtime-writeback-state",
        title="Learning Thor Runtime / Writeback State Adapter",
        owner="relational_runtime",
        implementation="services/migrations/msc_learning_thor_runtime_state.py",
        purpose=(
            "Translate supported LT runtime/writeback control-state schemas into "
            "native migration runtime checkpoints carrying legacy run lineage, "
            "receipt references, feature status, head references, persistence "
            "metadata, and explicit readback verification without claiming the "
            "legacy run or receipts were generated by MSC."
        ),
        owner_review_required=True,
        authoritative_write_scope=("relational_migration_runtime_checkpoint",),
        control_schemas=(
            "LT-GE-RUNTIME-STATE-1.2",
            "LT-GE-RUNTIME-STATE-1.3",
            "LT-GE-RUNTIME-STATE-1.4",
            "LT-GE-WRITEBACK-STATE-1.1",
            "LT-GE-WRITEBACK-STATE-1.2",
            "LT-GE-WRITEBACK-STATE-1.3",
            "LT-GE-WRITEBACK-STATE-1.4",
        ),
    ),
    NativeAdapterSpec(
        adapter_id="lt-eod-close",
        title="Learning Thor EOD Close Historical Adapter",
        owner="relational_eod+relational_runtime",
        implementation="services/migrations/msc_learning_thor_eod_close.py",
        purpose=(
            "Decode exact LT-GE-EOD-CLOSE-1.2 verified close/checkpoint state "
            "into historical-safe relational EOD lineage and a next-day boot "
            "checkpoint without creating a native MSC EOD close, snapshot, "
            "runtime run, receipt, or live formal wall."
        ),
        owner_review_required=True,
        authoritative_write_scope=(
            "relational_migration_eod_close",
            "relational_migration_day_checkpoint",
        ),
        control_schemas=("LT-GE-EOD-CLOSE-1.2",),
    ),
    NativeAdapterSpec(
        adapter_id="lt-project-state",
        title="Learning Thor Legacy Project State Adapter",
        owner="project_registry",
        implementation="services/migrations/msc_learning_thor_project_state.py",
        purpose=(
            "Preserve allowlisted V2.2 control-state records as review-gated, "
            "frozen Project Registry history rather than live runtime state."
        ),
        owner_review_required=True,
        authoritative_write_scope=("project_historical_state",),
        control_schemas=(
            "LT-GE-BOOT-MANIFEST-1.4",
            "LT-GE-CURRENT-HEADS-1.1",
            "LT-GE-EOD-CLOSE-1.2",
            "LT-GE-CALIBRATION-STATE-1.0",
            "LT-GE-DAILY-STATE-1.1",
            "LT-GE-DAILY-STATE-1.2",
            "LT-GE-RUNTIME-STATE-1.2",
            "LT-GE-RUNTIME-STATE-1.3",
            "LT-GE-RUNTIME-STATE-1.4",
            "LT-GE-WRITEBACK-STATE-1.1",
            "LT-GE-WRITEBACK-STATE-1.2",
            "LT-GE-WRITEBACK-STATE-1.3",
            "LT-GE-WRITEBACK-STATE-1.4",
        ),
    ),
    NativeAdapterSpec(
        adapter_id="lt-measurement-cutover",
        title="Learning Thor R6 Measurement Cutover Adapter",
        owner="relational",
        implementation="services/migrations/msc_learning_thor_project_state.py",
        purpose=(
            "Translate the explicit LT-MUAC-0.2 -> LT-MUAC-0.3_R6 cutover from "
            "reviewed Current Heads into MSC's native measurement architecture "
            "cutover ledger without rewriting historical snapshots or wall values."
        ),
        owner_review_required=True,
        authoritative_write_scope=("measurement_architecture_cutover",),
        control_schemas=("LT-GE-CURRENT-HEADS-1.1",),
    ),
    NativeAdapterSpec(
        adapter_id="lt-calibration-state",
        title="Learning Thor Calibration / R6 Measurement Adapter",
        owner="relational_calibration",
        implementation="services/migrations/msc_learning_thor_calibration.py",
        purpose=(
            "Import the promoted LT calibration as immutable source lineage and "
            "translate the exact LT-MUAC-0.3_R6 mid/upper measurement centers and "
            "declared tolerances into MSC native calibration overlays. Missing R "
            "lattice values are never invented and legacy promotion does not create "
            "a runnable MSC simulation profile."
        ),
        owner_review_required=True,
        authoritative_write_scope=(
            "relational_calibration_source_lineage",
            "relational_calibration_overlay",
        ),
        control_schemas=(
            "LT-GE-CALIBRATION-STATE-1.0",
            "LT-GE-CURRENT-HEADS-1.1",
        ),
    ),
    NativeAdapterSpec(
        adapter_id="lt-boundary-consent-authority",
        title="Learning Thor Boundary / Consent Registry + Authority Adapter",
        owner="relational_boundary_consent",
        implementation="services/migrations/msc_learning_thor_boundary.py",
        purpose=(
            "Translate Boundary List v0.2 into versioned native boundary-registry "
            "state and the canonical RC7 Current Gates authority section into "
            "MSC native gate state after owner review. Registry materialization "
            "never evaluates or mutates gates; selection, enactment, and other "
            "evidence-state lines remain outside boundary authority."
        ),
        owner_review_required=True,
        authoritative_write_scope=(
            "boundary_registry",
            "relational_gate",
        ),
    ),
    NativeAdapterSpec(
        adapter_id="lt-project-identity",
        title="Learning Thor Project-Scoped Identity Adapter",
        owner="human_identity+project_registry",
        implementation="services/migrations/msc_learning_thor_bootstrap.py",
        purpose=(
            "Bind source labels such as Thor / Els / Ellie / Elli to explicitly "
            "selected canonical people inside Learning Thor only, without creating "
            "global Human Identity aliases."
        ),
        owner_review_required=True,
        authoritative_write_scope=("project_person_binding",),
        package_required=False,
    ),
    NativeAdapterSpec(
        adapter_id="lt-project-runtime",
        title="Learning Thor Native V2.2 Runtime Adapter",
        owner="relational_runtime+project_registry",
        implementation="services/relational/msc_relational_runtime.py",
        purpose=(
            "Cold-start the existing MSC-native V2.2 control plane after migration "
            "readiness gates pass and record the run/receipts in Project Registry."
        ),
        owner_review_required=True,
        authoritative_write_scope=("relational_runtime_run", "project_runtime_lineage"),
        package_required=False,
    ),
)


_BY_ID = {item.adapter_id: item for item in ADAPTERS}

_SYSTEM_PROFILES: dict[str, dict[str, Any]] = {
    "DECODER": {
        "signals": ["decoder", "processor", "pipeline"],
        "suggested_activation_targets": ["ingest", "learning", "cognitive_fabrics"],
    },
    "CALIBRATION": {
        "signals": ["configuration", "processor"],
        "suggested_activation_targets": ["learning", "cognitive_fabrics"],
    },
    "GROWTH_ENGINE_RUNTIME_OR_CONFIG": {
        "signals": ["engine", "runtime", "configuration"],
        "suggested_activation_targets": ["cognitive_fabrics", "learning", "memory"],
    },
    "PERSONAL_GROWTH_RUNTIME": {
        "signals": ["engine", "runtime"],
        "suggested_activation_targets": ["cognitive_fabrics", "learning", "memory"],
    },
    "PROTOCOL_OR_ARCHITECTURE": {
        "signals": ["configuration", "workflow"],
        "suggested_activation_targets": ["cognitive_fabrics"],
    },
    "PROJECT_CONTROL_LIST": {
        "signals": ["configuration", "workflow"],
        "suggested_activation_targets": ["cognitive_fabrics"],
    },
    "MODEL_OR_PROJECT_ARTIFACT": {
        "signals": ["model", "module"],
        "suggested_activation_targets": ["learning", "memory", "cognitive_fabrics"],
    },
    "SIMULATION_OR_SANDBOX": {
        "signals": ["processor", "model"],
        "suggested_activation_targets": ["learning", "cognitive_fabrics"],
    },
    "FORECAST_OR_PREDICTION": {
        "signals": ["model", "processor"],
        "suggested_activation_targets": ["learning", "cognitive_fabrics"],
    },
}


def learning_thor_system_profile(
    artifact_class: str,
) -> dict[str, Any]:
    key = str(artifact_class or "").strip().upper()
    profile = _SYSTEM_PROFILES.get(key) or {
        "signals": ["system"],
        "suggested_activation_targets": ["cognitive_fabrics"],
    }
    return {
        "artifact_class": key,
        "signals": list(profile["signals"]),
        "suggested_activation_targets": list(
            profile["suggested_activation_targets"]
        ),
        "activation_requires_owner_confirmation": True,
    }


def adapter_state() -> dict[str, Any]:
    return {
        "ok": True,
        "schema": SCHEMA,
        "summary": {
            "adapters": len(ADAPTERS),
            "owner_review_gated": sum(
                1 for item in ADAPTERS if item.owner_review_required
            ),
        },
        "adapters": [item.public() for item in ADAPTERS],
    }


def get_adapter(adapter_id: str) -> NativeAdapterSpec:
    try:
        return _BY_ID[str(adapter_id or "").strip()]
    except KeyError as exc:
        raise KeyError(adapter_id) from exc


def _package(artifact: dict[str, Any]) -> dict[str, Any]:
    metadata = (
        artifact.get("metadata")
        if isinstance(artifact.get("metadata"), dict)
        else {}
    )
    return (
        metadata.get("package")
        if isinstance(metadata.get("package"), dict)
        else {}
    )


def _system_definition_class_match(
    artifact_class: str,
    relative_path: str,
    content_analysis: dict[str, Any],
) -> bool:
    artifact_class = str(artifact_class or "").strip().upper()
    path = str(relative_path or "").replace("\\", "/").lower()
    if artifact_class in {
        "DECODER",
        "PROTOCOL_OR_ARCHITECTURE",
        "PROJECT_CONTROL_LIST",
    }:
        return True
    if artifact_class in {
        "CALIBRATION",
        "MODEL_OR_PROJECT_ARTIFACT",
        "SIMULATION_OR_SANDBOX",
        "FORECAST_OR_PREDICTION",
    }:
        definition_markers = (
            "protocol",
            "architecture",
            "schema",
            "config",
            "engine",
            "simulator",
            "decoder",
            "registry",
        )
        # Model/calibration outputs are not system definitions merely because
        # they were produced by a system.
        if artifact_class == "FORECAST_OR_PREDICTION":
            return False
        return any(token in path for token in definition_markers)
    if artifact_class not in {
        "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
        "PERSONAL_GROWTH_RUNTIME",
    }:
        return False
    # Runtime telemetry/log/state files are not definitions. Config/contracts/
    # manifests/schemas and explicit architecture/handoff files are.
    blocked_segments = (
        "/daily/",
        "/logs/",
        "/state/",
        "/eod/",
        "/timeline/",
        "current_day_event_register",
        "daily_state",
        "persistence_journal",
        "health_and_errors",
        "final_run_receipt",
    )
    if any(token in path for token in blocked_segments):
        return False
    definition_markers = (
        "/config/",
        "/manifests/",
        "/schemas/",
        "contract",
        "architecture",
        "handoff",
        "feature_registry",
        "execution_plan",
        "boot_manifest",
        "subengine_config",
        "dashboard_schema",
    )
    return (
        any(token in path for token in definition_markers)
        or bool(content_analysis.get("system_definition_candidate"))
    )


def matching_artifact_adapters(
    job: dict[str, Any],
    artifact: dict[str, Any],
    content_analysis: dict[str, Any] | None = None,
) -> list[str]:
    """Return executable native adapter IDs for one trusted LT artifact."""
    if str(job.get("source_project") or "").strip().lower() != "learning thor":
        return []
    package = _package(artifact)
    if not bool(package.get("trusted_package_manifest")):
        return []

    artifact_class = str(package.get("artifact_class") or "").strip().upper()
    analysis = content_analysis if isinstance(content_analysis, dict) else {}
    relative_path = str(artifact.get("relative_path") or "")
    prediction_register = (
        analysis.get("learning_thor_prediction_register_candidate")
        if isinstance(
            analysis.get("learning_thor_prediction_register_candidate"),
            dict,
        )
        else {}
    )
    action_register = (
        analysis.get("learning_thor_current_day_action_register_candidate")
        if isinstance(
            analysis.get(
                "learning_thor_current_day_action_register_candidate"
            ),
            dict,
        )
        else {}
    )
    control = (
        analysis.get("learning_thor_control_state_candidate")
        if isinstance(
            analysis.get("learning_thor_control_state_candidate"),
            dict,
        )
        else {}
    )
    calibration = (
        analysis.get("learning_thor_calibration_state_candidate")
        if isinstance(
            analysis.get("learning_thor_calibration_state_candidate"),
            dict,
        )
        else {}
    )
    control_schema = str(control.get("schema") or "").strip()
    calibration_schema = str(calibration.get("schema") or "").strip()
    action_register_schema = str(
        action_register.get("source_schema") or ""
    ).strip()

    matched: list[str] = []
    for spec in ADAPTERS:
        if not spec.package_required:
            continue
        if spec.match_all_trusted:
            matched.append(spec.adapter_id)
            continue
        if spec.adapter_id == "lt-interaction-action-sensor":
            interaction_candidate = analysis.get(
                "learning_thor_interaction_candidate"
            )
            parsed_interaction = bool(
                isinstance(interaction_candidate, dict)
                and interaction_candidate.get("status") == "candidate_ready"
                and int(
                    interaction_candidate.get("observation_count") or 0
                ) > 0
            )
            canonical_screenshot_decode = bool(
                artifact_class in {
                    "RAW_SCREENSHOT",
                    "RAW_SCREENSHOT_CURRENT_RECOVERED",
                    "RAW_SCREENSHOT_HISTORICAL_RECOVERED",
                }
                and package.get(
                    "canonical_interaction_decode_available"
                )
            )
            if parsed_interaction or canonical_screenshot_decode:
                matched.append(spec.adapter_id)
            continue
        if spec.adapter_id == "lt-boundary-consent-authority":
            boundary_candidate = analysis.get(
                "learning_thor_boundary_gate_candidate"
            )
            registry_candidate = analysis.get(
                "learning_thor_boundary_registry_candidate"
            )
            gate_ready = (
                isinstance(boundary_candidate, dict)
                and boundary_candidate.get("status") == "candidate_ready"
                and int(boundary_candidate.get("gate_count") or 0) > 0
            )
            registry_ready = (
                isinstance(registry_candidate, dict)
                and registry_candidate.get("status") == "candidate_ready"
                and int(registry_candidate.get("definition_count") or 0) == 19
                and int(registry_candidate.get("preference_count") or 0) == 62
            )
            if gate_ready or registry_ready:
                matched.append(spec.adapter_id)
            continue
        if spec.adapter_id == "lt-longitudinal-manual-report":
            report_candidate = analysis.get(
                "learning_thor_longitudinal_report_candidate"
            )
            if (
                isinstance(report_candidate, dict)
                and report_candidate.get("status") == "candidate_ready"
                and str(report_candidate.get("source_tier") or "").lower()
                == "tier2"
                and str(report_candidate.get("report_text") or "")
            ):
                matched.append(spec.adapter_id)
            continue
        if spec.adapter_id == "lt-sirius-behavioral-envelope":
            sirius_candidate = analysis.get(
                "learning_thor_sirius_behavioral_envelope_candidate"
            )
            if (
                isinstance(sirius_candidate, dict)
                and sirius_candidate.get("status") == "candidate_ready"
                and str(sirius_candidate.get("candidate_kind") or "")
                in {"envelope_policy", "historical_competition"}
            ):
                matched.append(spec.adapter_id)
            continue
        if spec.adapter_id == "lt-wall-recalculation":
            wall_candidate = analysis.get(
                "learning_thor_wall_candidate"
            )
            if (
                artifact_class == "CURRENT_WALL_OR_RECALCULATION"
                and isinstance(wall_candidate, dict)
                and wall_candidate.get("status") == "candidate_ready"
                and int(wall_candidate.get("coordinate_count") or 0) > 0
            ):
                matched.append(spec.adapter_id)
            continue
        if spec.adapter_id == "lt-timeline-historian":
            timeline_candidate = analysis.get(
                "learning_thor_timeline_candidate"
            )
            if (
                isinstance(timeline_candidate, dict)
                and timeline_candidate.get("status") == "candidate_ready"
                and int(timeline_candidate.get("event_count") or 0) > 0
            ):
                matched.append(spec.adapter_id)
            continue
        if spec.adapter_id == "lt-prediction-register":
            if (
                artifact_class == "FORECAST_OR_PREDICTION"
                and int(
                    prediction_register.get(
                        "complete_prediction_count"
                    )
                    or 0
                ) > 0
            ):
                matched.append(spec.adapter_id)
            continue
        if spec.adapter_id == "lt-system-definition":
            if _system_definition_class_match(
                artifact_class,
                relative_path,
                analysis,
            ):
                matched.append(spec.adapter_id)
            continue
        if spec.artifact_classes and artifact_class in spec.artifact_classes:
            matched.append(spec.adapter_id)
            continue
        if spec.control_schemas and (
            control_schema in spec.control_schemas
            or calibration_schema in spec.control_schemas
            or action_register_schema in spec.control_schemas
        ):
            matched.append(spec.adapter_id)
    return matched


def project_level_adapters() -> list[str]:
    return [
        spec.adapter_id
        for spec in ADAPTERS
        if not spec.package_required
    ]
