#!/usr/bin/env python3
"""Canonical portable MSC runtime.

This host-neutral entrypoint layers stable application routes and deployment
status on top of the current cognitive integrated runtime. The Secure Connector
is a separate edge service; Master talks to its internal admin API with a
host-local token but never opens the Connector database directly.
"""
from __future__ import annotations

import hmac
import html
import json
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

from pathlib import Path
from services.system.msc_master_ownership import claim_entrypoint, owned_path
from services.system.msc_master_config import startup_value
from services.system.msc_master_entrypoint import CONTRACT_PATH, runtime_contract, serve_master

if __name__ == "__main__":
    claim_entrypoint("server_runtime", Path(__file__).resolve().parent)

import server_attention_integrated as cognitive
from services.fabric.msc_uncertainty_preservation import (
    UncertaintyPreservationStore,
)
from services.notifications.msc_notification_router import NotificationRouter
from services.identity.msc_identity_store import HumanIdentityStore
from services.learning.msc_learning_store import LearningFabricStore
from services.medical.msc_medical_store import MedicalStore
from services.generation.msc_generation_store import GenerationStore
from services.generation.msc_generation_provider import GenerationProviderRegistry, GenerationProviderError
from services.migrations.msc_migration_store import MigrationStore
from services.migrations.msc_learning_thor_boot_readback import verify_migration_bootstrap
from services.migrations.msc_source_discovery import MigrationSourceDiscovery, roots_from_env
from services.migrations.msc_identity_translation import IdentitySourceTranslator
from services.migrations.msc_learning_thor_translation import (
    BUNDLE_SCHEMA as LEARNING_THOR_BUNDLE_SCHEMA,
    LearningThorSourceTranslator,
)
from services.migrations.msc_learning_thor_execution import (
    LearningThorMigrationExecutionError,
    execute_learning_thor_migration,
)
from services.migrations.msc_learning_thor_bootstrap import (
    bootstrap_learning_thor_project,
    preview_learning_thor_bootstrap,
)
from services.migrations.msc_learning_thor_replay import (
    materialize_learning_thor_replay_candidate,
)
from services.migrations.msc_learning_thor_timeline import (
    materialize_learning_thor_timeline_candidate,
)
from services.migrations.msc_learning_thor_interaction import (
    interaction_candidate_from_raw_screenshot,
    materialize_learning_thor_interaction_candidate,
)
from services.migrations.msc_learning_thor_wall import (
    materialize_learning_thor_wall_candidate,
)
from services.migrations.msc_learning_thor_boot_manifest import (
    materialize_learning_thor_boot_manifest,
)
from services.migrations.msc_learning_thor_current_heads import (
    materialize_learning_thor_current_heads,
)
from services.migrations.msc_learning_thor_runtime_state import (
    materialize_learning_thor_runtime_checkpoint,
)
from services.migrations.msc_learning_thor_eod_close import (
    materialize_learning_thor_eod_close,
)
from services.migrations.msc_learning_thor_project_state import (
    CANDIDATE_SCHEMA as LEARNING_THOR_PROJECT_STATE_CANDIDATE_SCHEMA,
    materialize_learning_thor_measurement_cutover,
    materialize_learning_thor_project_state_candidate,
    state_kind_for_schema,
)
from services.migrations.msc_learning_thor_calibration import (
    materialize_learning_thor_calibration_candidate,
    materialize_learning_thor_r6_calibration_overlays,
)
from services.migrations.msc_learning_thor_boundary import (
    materialize_learning_thor_boundary_candidate,
)
from services.migrations.msc_learning_thor_growth import (
    materialize_learning_thor_growth_observation,
)
from services.migrations.msc_learning_thor_context import (
    materialize_learning_thor_longitudinal_report,
)
from services.migrations.msc_learning_thor_sirius import (
    materialize_learning_thor_sirius_observation,
)
from services.migrations.msc_learning_thor_adapters import (
    adapter_state as learning_thor_adapter_state,
    learning_thor_system_profile,
    matching_artifact_adapters,
    project_level_adapters as learning_thor_project_level_adapters,
)
from services.migrations.msc_learning_thor_action_register import (
    materialize_trusted_current_day_action_register,
)
from services.migrations.msc_learning_thor_prediction import (
    CANDIDATE_SCHEMA as LEARNING_THOR_PREDICTION_CANDIDATE_SCHEMA,
    materialize_learning_thor_predictions,
)
from services.ingest.msc_ingest_projection_store import IngestProjectionStore
from services.system.msc_system_registry import SystemRegistry
from services.system.msc_local_fault_router import route_local_fault
from services.system.msc_regression_fixture_registry import (
    build_fixture_registry, preview_fixture_for_fault,
)
from services.system.msc_focused_regression_runner import preview_focused_regression
from services.system.msc_cross_regression_runner import preview_cross_regression
from services.system.msc_pending_live_validation import PendingLiveValidationStore
from services.system.msc_growth_engine_v2_command import execute_growth_engine_v2_command
from services.system.msc_morning_start_alias import MorningStartNeedsContext, execute_morning_start_alias
from services.system.msc_eod_close_alias import EODCloseNeedsContext, execute_eod_close_alias
from services.system.msc_naughty_test_command import execute_naughty_test_command
from services.system.msc_contextual_simulator_rerun import ContextualRerunBindings, execute_contextual_rerun
from services.system.msc_available_historical_wall_command import execute_available_historical_wall_command
from services.system.msc_live_wall_recalculation_command import LiveWallRecalculationCommand
from services.system.msc_historical_live_comparison_command import execute_historical_live_comparison_command
from services.system.msc_current_status_shorthand import execute_current_status_shorthand
from services.system.msc_packet_auto_ingest_shorthand import PacketAutoIngestShorthand
from services.system.msc_save_update_integrate_command import execute_save_update_integrate
from services.system.msc_repair_command import execute_repair_command
from services.system.msc_recalibrate_command import execute_recalibrate_command
from services.system.msc_timeline_only_command import execute_timeline_only_command
from services.system.msc_wall_mode_command import execute_wall_mode_command
from services.system.msc_bias_challenge_command import execute_bias_challenge_command
from services.system.msc_source_trace_command import execute_source_trace_command
from services.system.msc_contextual_continuation_command import execute_contextual_continuation_command
from services.relational.msc_house_diagnostic_metaphor import record_house_diagnostic
from services.relational.msc_fuel_tank_metaphor import record_fuel_tank_metaphor
from services.relational.msc_data_center_metaphor import record_data_center_metaphor
from services.system.msc_migration_freeze_defect_register import MigrationFreezeDefectRegister
from services.storage.msc_ingest_candidates import ingest_candidate_counts_for_artifacts
from services.financial.msc_financial_store import FinancialStore
from services.calendar.msc_calendar_store import CalendarStore
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore
from services.relational.msc_context_manual_engine import ContextManualEngine
from services.relational.msc_communication_style_prior import (
    CommunicationStylePriorEngine,
)
from services.relational.msc_autonomy_preference_prior import (
    AutonomyPreferencePriorEngine,
)
from services.relational.msc_ordinary_life_pattern_prior import (
    OrdinaryLifePatternPriorEngine,
)
from services.relational.msc_implementation_reliability import (
    ImplementationReliabilityEngine,
)
from services.relational.msc_ordinary_life_integration import (
    OrdinaryLifeIntegrationEngine,
)
from services.relational.msc_family_child_bridge import (
    FamilyChildBridgeEngine,
)
from services.relational.msc_topic_lane_state import (
    TopicLaneStateEngine,
)
from services.relational.msc_external_social_circle_integration import (
    ExternalSocialCircleIntegrationEngine,
)
from services.relational.msc_formal_selection_hold import (
    FormalSelectionHoldEngine,
)
from services.relational.msc_relationship_system_title_ontology import (
    RelationshipSystemTitleOntologyEngine,
)
from services.relational.msc_dyadic_attention_priority_candidate import (
    DyadicAttentionPriorityCandidateEngine,
)
from services.relational.msc_shared_interface_ontology import (
    SharedInterfaceOntologyEngine,
)
from services.relational.msc_c_shared_interface_state import (
    CSharedInterfaceStateEngine,
)
from services.relational.msc_f_friendship_state import (
    FFriendshipStateEngine,
)
from services.relational.msc_i_intimacy_state import (
    IIntimacyStateEngine,
)
from services.relational.msc_cp_chosen_person_state import (
    CPChosenPersonStateEngine,
)
from services.relational.msc_aff_affection_state import (
    AffectionStateEngine,
)
from services.relational.msc_private_affection_coregulation import (
    PrivateAffectionCoregulationEngine,
)
from services.relational.msc_r_five_band_wall import (
    RFiveBandWallEngine,
)
from services.relational.msc_s_five_band_wall import (
    SFiveBandWallEngine,
)
from services.relational.msc_rc_controller_vector import (
    RCControllerVectorEngine,
)
from services.relational.msc_dc_r6_diagnostic import (
    DCR6DiagnosticEngine,
)
from services.relational.msc_rel_r6_diagnostic import (
    RELR6DiagnosticEngine,
)
from services.relational.msc_gi_r6_diagnostic import (
    GIR6DiagnosticEngine,
)
from services.relational.msc_ch_r6_diagnostic import (
    CHR6DiagnosticEngine,
)
from services.relational.msc_behavioral_selection_coordinate import (
    BehavioralSelectionCoordinateEngine,
)
from services.relational.msc_formal_selection_coordinate import (
    FormalSelectionCoordinateEngine,
)
from services.relational.msc_known_observed_shadow_overlay import (
    KnownObservedShadowOverlayEngine,
)
from services.relational.msc_local_nonproof_aggregate_absence import (
    LocalNonProofAggregateAbsenceEngine,
)
from services.relational.msc_love_observed_known_shadow import (
    LoveObservedKnownShadowEngine,
)
from services.relational.msc_structural_floor_level import (
    StructuralFloorLevelEngine,
)
from services.relational.msc_floor_confidence import (
    FloorConfidenceEngine,
)
from services.relational.msc_settlement_density import (
    SettlementDensityEngine,
)
from services.relational.msc_frontier_model import (
    FrontierModelEngine,
)
from services.relational.msc_vapor_field import (
    VaporFieldEngine,
)
from services.relational.msc_inspectable_depth import (
    InspectableDepthEngine,
)
from services.relational.msc_state_valence_orthogonality import (
    StateValenceOrthogonalityEngine,
)
from services.relational.msc_selection_orthogonality import (
    SelectionOrthogonalityEngine,
)
from services.relational.msc_enactment_orthogonality import (
    EnactmentOrthogonalityEngine,
)
from services.relational.msc_actor_resolved_romantic_enactment import (
    ActorResolvedRomanticEnactmentEngine,
)
from services.relational.msc_physical_enactment_channel import (
    PhysicalEnactmentChannelEngine,
)
from services.relational.msc_relationship_enactment_channel import (
    RelationshipEnactmentChannelEngine,
)
from services.relational.msc_band_gap_calculation import (
    BandGapCalculationEngine,
)
from services.relational.msc_local_global_escalation import (
    LocalGlobalEscalationEngine,
)
from services.relational.msc_high_state_settlement_policy import (
    HighStateSettlementPolicyEngine,
)
from services.relational.msc_support_mode_consent_guard import (
    SupportModeConsentGuard,
)
from services.relational.msc_distress_discussion_boundary_guard import (
    DistressDiscussionBoundaryGuard,
)
from services.relational.msc_boundary_respect_continuity import (
    BoundaryRespectContinuityEngine,
)
from services.relational.msc_relational_runtime import RelationalRuntimeController
from services.relational.msc_relational_calibration_registry import RelationalCalibrationRegistry
from services.relational.msc_canonical_dashboard import build_canonical_dashboard
from services.relational.msc_rs_threshold_calibration import (
    RSThresholdCalibrationEngine,
)
from services.relational.msc_calibration_freeze_policy import (
    CalibrationFreezePolicyEngine,
)
from services.relational.msc_automatic_center_hold import (
    AutomaticCenterHoldEngine,
)
from services.relational.msc_confidence_strengthening_under_hold import (
    ConfidenceStrengtheningUnderHoldEngine,
)
from services.relational.msc_calibration_residual_tracking import (
    CalibrationResidualTrackingEngine,
)
from services.relational.msc_calibration_candidate_staging import (
    CalibrationCandidateStagingEngine,
)
from services.relational.msc_calibration_historical_replay_validation import (
    CalibrationHistoricalReplayValidationEngine,
)
from services.relational.msc_calibration_append_only_promotion import (
    CalibrationAppendOnlyPromotionEngine,
)
from services.relational.msc_thor_activation_alarm import (
    ThorActivationAlarmStateEngine,
)
from services.relational.msc_thor_regulation_state import (
    ThorRegulationStateEngine,
)
from services.relational.msc_suppression_regulation_distinction import (
    SuppressionRegulationDistinctionEngine,
)
from services.relational.msc_thor_recovery_state import (
    ThorRecoveryStateEngine,
)
from services.relational.msc_thor_ordinary_life_functioning import (
    ThorOrdinaryLifeFunctioningEngine,
)
from services.relational.msc_thor_growth_skill_state import (
    ThorGrowthSkillStateEngine,
)
from services.relational.msc_skill_automaticity_progression import (
    SkillAutomaticityProgressionEngine,
)
from services.relational.msc_readiness_competency_check import (
    ReadinessCompetencyCheckEngine,
)
from services.relational.msc_thor_growth_processing_loop import (
    ThorGrowthProcessingLoopEngine,
)
from services.relational.msc_growth_candidate_generation import (
    GrowthCandidateGenerationEngine,
)
from services.relational.msc_growth_candidate_competition import (
    GrowthCandidateCompetitionEngine,
)
from services.relational.msc_sirius_independent_benefit import (
    SiriusIndependentBenefitEngine,
)
from services.relational.msc_sirius_relationship_enabling import (
    SiriusRelationshipEnablingEngine,
)
from services.relational.msc_sirius_compatibility import (
    SiriusCompatibilityEngine,
)
from services.relational.msc_sirius_self_erasure import (
    SiriusSelfErasureRejectionEngine,
)
from services.relational.msc_weekly_growth_objective import (
    WeeklyGrowthObjectiveEngine,
)
from services.relational.msc_weekly_band_consolidation import (
    WeeklyBandConsolidationEngine,
)
from services.relational.msc_eta_r_aff_transmission import (
    EtaRGivenAffTransmissionEngine,
)
from services.relational.msc_conversation_meter import (
    ConversationMeterEngine,
)
from services.relational.msc_target_language_word_of_day import (
    TargetLanguageWordOfDayEngine,
)
from services.relational.msc_language_retention_credit import (
    LanguageRetentionCreditEngine,
)
from services.relational.msc_vocabulary_weekly_state import (
    VocabularyWeeklyStateEngine,
)
from services.relational.msc_growth_acceptance_feedback import (
    GrowthAcceptanceFeedbackEngine,
)
from services.relational.msc_accepted_system_freeze import (
    AcceptedSystemFreezeEngine,
)
from services.relational.msc_friends_not_telemetry import (
    FriendsNotTelemetryGuardrailEngine,
)
from services.relational.msc_care_control_distinction import (
    CareControlDistinctionEngine,
)
from services.relational.msc_do_not_chase_guardrail import (
    DoNotChaseGuardrailEngine,
)
from services.relational.msc_relational_calibration_overlay import RelationalCalibrationOverlay
from services.relational.msc_relational_historian import RelationalHistorian
from services.relational.msc_relational_growth import RelationalGrowthEngine
from services.relational.msc_relational_eod import RelationalEODCoordinator
from services.relational.msc_relational_prediction_register import (
    RelationalPredictionRegister,
)
from services.relational.msc_prediction_register import (
    PredictionRegisterEngine,
)
from services.relational.msc_forecast_outcome_scoring import (
    ForecastOutcomeScoringEngine,
)
from services.relational.msc_forecast_error_learning import (
    ForecastErrorLearningEngine,
)
from services.relational.msc_forecast_prediction_type import (
    ForecastPredictionTypeEngine,
)
from services.relational.msc_forecast_simulation_firewall import (
    ForecastSimulationFirewallEngine,
)
from services.relational.msc_frozen_daily_forecast import (
    FrozenDailyForecastEngine,
)
from services.relational.msc_frozen_seven_day_forecast import (
    FrozenSevenDayForecastEngine,
)
from services.relational.msc_frozen_long_range_forecast import (
    FrozenLongRangeForecastEngine,
)
from services.projects.msc_project_registry import ProjectRegistry
from services.projects.msc_project_namespace import PREFIX as PROJECT_SCOPE_PREFIX, scoped_http
from services.storage.msc_sqlite import sqlite_health


REMOTE_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "remote" / "index.html"
CONNECTOR_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "connector" / "index.html"
NOTIFICATIONS_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "notifications" / "index.html"
CAPABILITIES_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "capabilities" / "index.html"
AUDIT_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "audit" / "index.html"
LEARNING_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "learning" / "index.html"
MEDICAL_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "medical" / "index.html"
GENERATORS_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "generators" / "index.html"
MIGRATIONS_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "migrations" / "index.html"
FINANCIAL_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "financial" / "index.html"
CALENDAR_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "calendar" / "index.html"
RELATIONAL_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "relational" / "index.html"

DASHBOARD_SCRIPTS = [
    "/assets/dashboard-attention.js",
    "/assets/dashboard-decision.js",
    "/assets/dashboard-homeostasis.js",
    "/assets/dashboard-skills.js",
    "/assets/dashboard-remote.js",
    "/assets/dashboard-readiness.js",
]
BRAIN_SCRIPTS = [
    "/assets/brain-attention.js",
    "/assets/brain-decision.js",
    "/assets/brain-homeostasis.js",
    "/assets/brain-skills.js",
]
ATTENTION_SCRIPTS = [
    "/assets/attention-curiosity.js",
    "/assets/attention-conflicts.js",
]
GLOBAL_PAGE_SCRIPTS = ["/assets/msc-nav.js"]

# Canonical owner-facing routes. Anything under /master that is not listed
# here is deliberately not allowed to fall through to the pre-integration
# generic shell in server.py.
CANONICAL_PAGES = {
    "/master/dashboard": (cognitive.integrated.DASHBOARD_PAGE, DASHBOARD_SCRIPTS),
    "/master/node": (cognitive.integrated.NODE_PAGE, []),
    "/master/control": (cognitive.integrated.CONTROL_PAGE, []),
    "/master/ingest": (cognitive.integrated.INGEST_PAGE, []),
    "/master/people": (cognitive.integrated.PEOPLE_PAGE, []),
    "/master/handoff-lab": (cognitive.integrated.HANDOFF_LAB_PAGE, []),
    "/master/updates": (cognitive.integrated.UPDATES_PAGE, []),
    "/master/fabrics": (cognitive.integrated.FABRICS_PAGE, []),
    "/master/brain": (cognitive.integrated.BRAIN_PAGE, BRAIN_SCRIPTS),
    "/master/memory": (cognitive.integrated.MEMORY_PAGE, []),
    "/master/world": (cognitive.integrated.WORLD_PAGE, []),
    "/master/attention": (cognitive.ATTENTION_PAGE, ATTENTION_SCRIPTS),
    "/master/decision": (cognitive.DECISION_PAGE, []),
    "/master/homeostasis": (cognitive.HOMEOSTASIS_PAGE, []),
    "/master/skills": (cognitive.SKILLS_PAGE, []),
    "/master/capabilities": (CAPABILITIES_PAGE, []),
    "/master/audit": (AUDIT_PAGE, []),
    "/master/learning": (LEARNING_PAGE, []),
    "/master/medical": (MEDICAL_PAGE, []),
    "/master/generators": (GENERATORS_PAGE, []),
    "/master/migrations": (MIGRATIONS_PAGE, []),
    "/master/financial": (FINANCIAL_PAGE, []),
    "/master/calendar": (CALENDAR_PAGE, []),
    "/master/relational": (RELATIONAL_PAGE, []),
}
IDENTITY_STORE = HumanIdentityStore(owned_path(cognitive.integrated.master.STATE_DIR, "server_runtime", "human-identity.sqlite3"))
LEARNING_STORE = LearningFabricStore(owned_path(cognitive.integrated.master.STATE_DIR, "server_runtime", "learning-fabric.sqlite3"))
MEDICAL_STORE = MedicalStore(owned_path(cognitive.integrated.master.STATE_DIR, "server_runtime", "medical-node.sqlite3"))
GENERATION_STORE = GenerationStore(owned_path(cognitive.integrated.master.STATE_DIR, "server_runtime", "generation-jobs.sqlite3"))
MIGRATION_STORE = MigrationStore(owned_path(cognitive.integrated.master.STATE_DIR, "server_runtime", "migration-plans.sqlite3"))
INGEST_PROJECTION_STORE = IngestProjectionStore(owned_path(cognitive.integrated.master.STATE_DIR, "server_runtime", "ingest-projections.sqlite3"))
SYSTEM_REGISTRY = SystemRegistry(owned_path(cognitive.integrated.master.STATE_DIR, "server_runtime", "system-registry.sqlite3"))
PENDING_LIVE_VALIDATIONS = PendingLiveValidationStore(owned_path(cognitive.integrated.master.STATE_DIR, "server_runtime", "repair-pending-live-validation.sqlite3"))
MIGRATION_FREEZE_DEFECTS = MigrationFreezeDefectRegister(owned_path(cognitive.integrated.master.STATE_DIR, "server_runtime", "repair-migration-freeze-defects.sqlite3"))
FINANCIAL_STORE = FinancialStore(owned_path(cognitive.integrated.master.STATE_DIR, "server_runtime", "financial-node.sqlite3"))
CALENDAR_STORE = CalendarStore(owned_path(cognitive.integrated.master.STATE_DIR, "server_runtime", "calendar-node.sqlite3"))
RELATIONAL_STORE = RelationalCalibrationStore(owned_path(cognitive.integrated.master.STATE_DIR, "server_runtime", "relational-calibration.sqlite3"))
RELATIONAL_CONTEXT_MANUAL = ContextManualEngine(RELATIONAL_STORE)
RELATIONAL_COMMUNICATION_STYLE = CommunicationStylePriorEngine(RELATIONAL_STORE)
RELATIONAL_AUTONOMY_PREFERENCE = AutonomyPreferencePriorEngine(RELATIONAL_STORE)
RELATIONAL_ORDINARY_LIFE_PATTERN = OrdinaryLifePatternPriorEngine(RELATIONAL_STORE)
RELATIONAL_IMPLEMENTATION_RELIABILITY = ImplementationReliabilityEngine(
    RELATIONAL_STORE
)
RELATIONAL_ORDINARY_LIFE_INTEGRATION = OrdinaryLifeIntegrationEngine(
    RELATIONAL_STORE
)
RELATIONAL_FAMILY_CHILD_BRIDGE = FamilyChildBridgeEngine(
    RELATIONAL_STORE
)
RELATIONAL_TOPIC_LANE_STATE = TopicLaneStateEngine(
    RELATIONAL_STORE
)
RELATIONAL_EXTERNAL_SOCIAL_CIRCLE_INTEGRATION = ExternalSocialCircleIntegrationEngine(
    RELATIONAL_STORE
)
RELATIONAL_FORMAL_SELECTION_HOLD = FormalSelectionHoldEngine(
    RELATIONAL_STORE
)
RELATIONAL_RELATIONSHIP_SYSTEM_TITLE = RelationshipSystemTitleOntologyEngine(
    RELATIONAL_STORE
)
RELATIONAL_DYADIC_ATTENTION_PRIORITY = DyadicAttentionPriorityCandidateEngine(
    RELATIONAL_STORE
)
RELATIONAL_SHARED_INTERFACE_ONTOLOGY = SharedInterfaceOntologyEngine(
    RELATIONAL_STORE
)
RELATIONAL_C_SHARED_INTERFACE_STATE = CSharedInterfaceStateEngine(
    RELATIONAL_STORE,
    ontology_engine=RELATIONAL_SHARED_INTERFACE_ONTOLOGY,
)
RELATIONAL_F_FRIENDSHIP_STATE = FFriendshipStateEngine(
    RELATIONAL_STORE
)
RELATIONAL_I_INTIMACY_STATE = IIntimacyStateEngine(
    RELATIONAL_STORE
)
RELATIONAL_CP_CHOSEN_PERSON_STATE = CPChosenPersonStateEngine(
    RELATIONAL_STORE
)
RELATIONAL_AFF_AFFECTION_STATE = AffectionStateEngine(
    RELATIONAL_STORE
)
RELATIONAL_PRIVATE_AFFECTION_COREGULATION = PrivateAffectionCoregulationEngine(
    RELATIONAL_STORE
)
RELATIONAL_R_FIVE_BAND_WALL = RFiveBandWallEngine(
    RELATIONAL_STORE
)
RELATIONAL_S_FIVE_BAND_WALL = SFiveBandWallEngine(
    RELATIONAL_STORE
)
RELATIONAL_RC_CONTROLLER_VECTOR = RCControllerVectorEngine(
    RELATIONAL_STORE
)
RELATIONAL_DC_R6_DIAGNOSTIC = DCR6DiagnosticEngine(
    RELATIONAL_STORE
)
RELATIONAL_REL_R6_DIAGNOSTIC = RELR6DiagnosticEngine(
    RELATIONAL_STORE
)
RELATIONAL_GI_R6_DIAGNOSTIC = GIR6DiagnosticEngine(
    RELATIONAL_STORE
)
RELATIONAL_CH_R6_DIAGNOSTIC = CHR6DiagnosticEngine(
    RELATIONAL_STORE
)
RELATIONAL_BEHAVIORAL_SELECTION = BehavioralSelectionCoordinateEngine(
    RELATIONAL_STORE
)
RELATIONAL_FORMAL_SELECTION = FormalSelectionCoordinateEngine(
    RELATIONAL_STORE
)
RELATIONAL_KNOWN_OBSERVED_SHADOW = KnownObservedShadowOverlayEngine(
    RELATIONAL_STORE
)
RELATIONAL_LOCAL_NONPROOF_AGGREGATE_ABSENCE = (
    LocalNonProofAggregateAbsenceEngine(RELATIONAL_STORE)
)
RELATIONAL_LOVE_OBSERVED_KNOWN_SHADOW = (
    LoveObservedKnownShadowEngine(RELATIONAL_STORE)
)
RELATIONAL_STRUCTURAL_FLOOR_LEVEL = (
    StructuralFloorLevelEngine(RELATIONAL_STORE)
)
RELATIONAL_FLOOR_CONFIDENCE = (
    FloorConfidenceEngine(RELATIONAL_STORE)
)
RELATIONAL_SETTLEMENT_DENSITY = (
    SettlementDensityEngine(RELATIONAL_STORE)
)
RELATIONAL_FRONTIER_MODEL = (
    FrontierModelEngine(RELATIONAL_STORE)
)
RELATIONAL_VAPOR_FIELD = (
    VaporFieldEngine(RELATIONAL_STORE)
)
RELATIONAL_INSPECTABLE_DEPTH = (
    InspectableDepthEngine(RELATIONAL_STORE)
)
RELATIONAL_STATE_VALENCE_ORTHOGONALITY = (
    StateValenceOrthogonalityEngine(RELATIONAL_STORE)
)
RELATIONAL_SELECTION_ORTHOGONALITY = (
    SelectionOrthogonalityEngine(RELATIONAL_STORE)
)
RELATIONAL_ENACTMENT_ORTHOGONALITY = (
    EnactmentOrthogonalityEngine(RELATIONAL_STORE)
)
RELATIONAL_ACTOR_ROMANTIC_ENACTMENT = (
    ActorResolvedRomanticEnactmentEngine(RELATIONAL_STORE)
)
RELATIONAL_PHYSICAL_ENACTMENT_CHANNEL = (
    PhysicalEnactmentChannelEngine(RELATIONAL_STORE)
)
RELATIONAL_RELATIONSHIP_ENACTMENT_CHANNEL = (
    RelationshipEnactmentChannelEngine(RELATIONAL_STORE)
)
RELATIONAL_BAND_GAP_CALCULATION = BandGapCalculationEngine(RELATIONAL_STORE)
RELATIONAL_LOCAL_GLOBAL_ESCALATION = LocalGlobalEscalationEngine(RELATIONAL_STORE)
RELATIONAL_HIGH_STATE_SETTLEMENT_POLICY = HighStateSettlementPolicyEngine(
    RELATIONAL_STORE
)
RELATIONAL_SUPPORT_MODE_CONSENT_GUARD = SupportModeConsentGuard(
    RELATIONAL_STORE
)
RELATIONAL_DISTRESS_DISCUSSION_BOUNDARY_GUARD = DistressDiscussionBoundaryGuard(
    RELATIONAL_STORE
)
RELATIONAL_BOUNDARY_RESPECT_CONTINUITY = BoundaryRespectContinuityEngine(
    RELATIONAL_STORE
)
PROJECT_REGISTRY = ProjectRegistry(owned_path(cognitive.integrated.master.STATE_DIR, "server_runtime", "projects.sqlite3"))
RELATIONAL_PREDICTIONS = RelationalPredictionRegister(RELATIONAL_STORE)
RELATIONAL_CAP191_PREDICTIONS = PredictionRegisterEngine(
    RELATIONAL_STORE
)
RELATIONAL_CAP192_OUTCOME_SCORING = ForecastOutcomeScoringEngine(
    RELATIONAL_STORE
)
RELATIONAL_CAP193_ERROR_LEARNING = ForecastErrorLearningEngine(
    RELATIONAL_STORE,
    learning_store=LEARNING_STORE,
)
RELATIONAL_CAP194_FORECAST_PREDICTION_TYPE = ForecastPredictionTypeEngine(
    RELATIONAL_STORE
)
RELATIONAL_CAP195_FORECAST_SIMULATION_FIREWALL = (
    ForecastSimulationFirewallEngine(RELATIONAL_STORE)
)
RELATIONAL_FROZEN_DAILY_FORECAST = FrozenDailyForecastEngine(
    RELATIONAL_STORE
)
RELATIONAL_FROZEN_SEVEN_DAY_FORECAST = FrozenSevenDayForecastEngine(
    RELATIONAL_STORE
)
RELATIONAL_FROZEN_LONG_RANGE_FORECAST = FrozenLongRangeForecastEngine(
    RELATIONAL_STORE
)
RELATIONAL_HISTORIAN = RelationalHistorian(RELATIONAL_STORE)
RELATIONAL_GROWTH = RelationalGrowthEngine(
    RELATIONAL_STORE,
    skill_store=cognitive.SKILL_STORE,
    homeostasis_store=cognitive.HOMEOSTASIS_STORE,
    learning_store=LEARNING_STORE,
)
RELATIONAL_OVERLAY = RelationalCalibrationOverlay(RELATIONAL_STORE)
RELATIONAL_RUNTIME = RelationalRuntimeController(
    RELATIONAL_STORE,
    historian=RELATIONAL_HISTORIAN,
    growth=RELATIONAL_GROWTH,
    overlay=RELATIONAL_OVERLAY,
)
RELATIONAL_CAP007_LIVE_WALL_COMMAND = LiveWallRecalculationCommand(RELATIONAL_STORE, RELATIONAL_RUNTIME)
RELATIONAL_CALIBRATION = RelationalCalibrationRegistry(RELATIONAL_STORE)
RELATIONAL_CAP200_NT_DEPENDENCIES = (
    RELATIONAL_CALIBRATION.dependency_resolver
)
RELATIONAL_CAP201_NT_MONTE_CARLO = (
    RELATIONAL_CALIBRATION.seeded_monte_carlo
)
RELATIONAL_CAP202_NT_MILLION_RUN = (
    RELATIONAL_CALIBRATION.million_run
)
RELATIONAL_CAP203_NT_S_LATTICE = (
    RELATIONAL_CALIBRATION.s_lattice
)
RELATIONAL_CAP204_NT_R_RUNG_DISTRIBUTION = (
    RELATIONAL_CALIBRATION.r_rung_distribution
)
RELATIONAL_CAP205_NT_S_RUNG_DISTRIBUTION = (
    RELATIONAL_CALIBRATION.s_rung_distribution
)
RELATIONAL_CAP206_NT_CONTROLLER_INITIATOR_METRICS = (
    RELATIONAL_CALIBRATION.controller_initiator_metrics
)
RELATIONAL_CAP207_NT_CONVERGENCE_CHECK = (
    RELATIONAL_CALIBRATION.convergence_check
)
RELATIONAL_CAP208_NT_ZERO_MUTATION_RECEIPT = (
    RELATIONAL_CALIBRATION.zero_mutation_receipt
)
RELATIONAL_CAP005_RERUN_CONTEXT = ContextualRerunBindings(RELATIONAL_STORE)
RELATIONAL_CAP010_PACKET_INTAKE = PacketAutoIngestShorthand(RELATIONAL_STORE, INGEST_PROJECTION_STORE)
RELATIONAL_CAP209_HYDRAULIC_PRESSURE = (
    RELATIONAL_CALIBRATION.hydraulic_pressure
)
RELATIONAL_CAP210_HYDRAULIC_DIAMETER = (
    RELATIONAL_CALIBRATION.hydraulic_diameter
)
RELATIONAL_CAP211_HYDRAULIC_STRENGTH = (
    RELATIONAL_CALIBRATION.hydraulic_strength
)
RELATIONAL_CAP212_HYDRAULIC_QUALIFIED_FLOW = (
    RELATIONAL_CALIBRATION.hydraulic_qualified_flow
)
RELATIONAL_CAP213_HYDRAULIC_UNCERTAINTY_ENVELOPE = (
    RELATIONAL_CALIBRATION.hydraulic_uncertainty_envelope
)
RELATIONAL_RS_THRESHOLD_CALIBRATION = RSThresholdCalibrationEngine(
    RELATIONAL_STORE,
    RELATIONAL_CALIBRATION,
)
RELATIONAL_CALIBRATION_FREEZE_POLICY = CalibrationFreezePolicyEngine(
    RELATIONAL_STORE
)
RELATIONAL_AUTOMATIC_CENTER_HOLD = AutomaticCenterHoldEngine(
    RELATIONAL_STORE
)
RELATIONAL_CONFIDENCE_STRENGTHENING_HOLD = (
    ConfidenceStrengtheningUnderHoldEngine(RELATIONAL_STORE)
)
RELATIONAL_CALIBRATION_RESIDUAL_TRACKING = (
    CalibrationResidualTrackingEngine(RELATIONAL_STORE)
)
RELATIONAL_CALIBRATION_CANDIDATE_STAGING = (
    CalibrationCandidateStagingEngine(RELATIONAL_STORE)
)
RELATIONAL_CALIBRATION_HISTORICAL_REPLAY = (
    CalibrationHistoricalReplayValidationEngine(
        RELATIONAL_STORE,
        RELATIONAL_CALIBRATION_CANDIDATE_STAGING,
    )
)
RELATIONAL_CALIBRATION_APPEND_ONLY_PROMOTION = (
    CalibrationAppendOnlyPromotionEngine(
        RELATIONAL_STORE,
        RELATIONAL_CALIBRATION_HISTORICAL_REPLAY,
    )
)
RELATIONAL_THOR_ACTIVATION_ALARM = ThorActivationAlarmStateEngine(
    RELATIONAL_STORE
)
RELATIONAL_THOR_REGULATION = ThorRegulationStateEngine(
    RELATIONAL_STORE
)
RELATIONAL_SUPPRESSION_REGULATION = SuppressionRegulationDistinctionEngine(
    RELATIONAL_STORE
)
RELATIONAL_THOR_RECOVERY = ThorRecoveryStateEngine(
    RELATIONAL_STORE
)
RELATIONAL_THOR_ORDINARY_LIFE = ThorOrdinaryLifeFunctioningEngine(
    RELATIONAL_STORE
)
RELATIONAL_THOR_GROWTH_SKILL = ThorGrowthSkillStateEngine(
    RELATIONAL_STORE
)
RELATIONAL_SKILL_AUTOMATICITY = SkillAutomaticityProgressionEngine(
    RELATIONAL_STORE
)
RELATIONAL_READINESS_COMPETENCY = ReadinessCompetencyCheckEngine(
    RELATIONAL_STORE
)
RELATIONAL_THOR_GROWTH_PROCESS = ThorGrowthProcessingLoopEngine(
    RELATIONAL_STORE
)
RELATIONAL_GROWTH_CANDIDATES = GrowthCandidateGenerationEngine(
    RELATIONAL_STORE
)
RELATIONAL_CANDIDATE_COMPETITION = GrowthCandidateCompetitionEngine(
    RELATIONAL_STORE
)
RELATIONAL_SIRIUS_INDEPENDENT_BENEFIT = SiriusIndependentBenefitEngine(
    RELATIONAL_STORE
)
RELATIONAL_SIRIUS_RELATIONSHIP_ENABLING = SiriusRelationshipEnablingEngine(
    RELATIONAL_STORE
)
RELATIONAL_SIRIUS_COMPATIBILITY = SiriusCompatibilityEngine(
    RELATIONAL_STORE
)
RELATIONAL_SIRIUS_SELF_ERASURE = SiriusSelfErasureRejectionEngine(
    RELATIONAL_STORE
)
RELATIONAL_WEEKLY_GROWTH_OBJECTIVE = WeeklyGrowthObjectiveEngine(
    RELATIONAL_STORE
)
RELATIONAL_WEEKLY_BAND_CONSOLIDATION = WeeklyBandConsolidationEngine(
    RELATIONAL_STORE
)
RELATIONAL_ETA_R_GIVEN_AFF = EtaRGivenAffTransmissionEngine(
    RELATIONAL_STORE
)
RELATIONAL_CONVERSATION_METER = ConversationMeterEngine(
    RELATIONAL_STORE
)
RELATIONAL_TARGET_LANGUAGE_WORD_OF_DAY = TargetLanguageWordOfDayEngine(
    RELATIONAL_STORE
)
RELATIONAL_LANGUAGE_RETENTION_CREDIT = LanguageRetentionCreditEngine(
    RELATIONAL_STORE
)
RELATIONAL_VOCABULARY_WEEKLY_STATE = VocabularyWeeklyStateEngine(
    RELATIONAL_STORE
)
RELATIONAL_GROWTH_ACCEPTANCE_FEEDBACK = GrowthAcceptanceFeedbackEngine(
    RELATIONAL_STORE
)
RELATIONAL_ACCEPTED_SYSTEM_FREEZE = AcceptedSystemFreezeEngine(
    RELATIONAL_STORE,
    acceptance_feedback=RELATIONAL_GROWTH_ACCEPTANCE_FEEDBACK,
)
RELATIONAL_FRIENDS_NOT_TELEMETRY = FriendsNotTelemetryGuardrailEngine(
    RELATIONAL_STORE
)
RELATIONAL_CARE_CONTROL_DISTINCTION = CareControlDistinctionEngine(
    RELATIONAL_STORE
)
RELATIONAL_DO_NOT_CHASE_GUARDRAIL = DoNotChaseGuardrailEngine(
    RELATIONAL_STORE
)
DECISION_UNCERTAINTY_PRESERVATION = UncertaintyPreservationStore(
    cognitive.DECISION_STORE.db_path
)
RELATIONAL_EOD = RelationalEODCoordinator(
    RELATIONAL_STORE,
    runtime=RELATIONAL_RUNTIME,
    growth=RELATIONAL_GROWTH,
    calibration=RELATIONAL_CALIBRATION,
    overlay=RELATIONAL_OVERLAY,
)
_NOTIFICATION_ROUTER: NotificationRouter | None = None


def storage_health_state() -> dict:
    """Read-only health view of Master-owned durable SQLite stores."""
    stores = {
        "identity": IDENTITY_STORE.db_path,
        "learning": LEARNING_STORE.db_path,
        "medical": MEDICAL_STORE.db_path,
        "generation": GENERATION_STORE.db_path,
        "migration": MIGRATION_STORE.db_path,
        "ingest_projections": INGEST_PROJECTION_STORE.db_path,
        "system_registry": SYSTEM_REGISTRY.db_path,
        "financial": FINANCIAL_STORE.db_path,
        "calendar": CALENDAR_STORE.db_path,
        "relational_calibration": RELATIONAL_STORE.db_path,
        "projects": PROJECT_REGISTRY.db_path,
        "memory": cognitive.integrated.MEMORY_STORE.db_path,
        "world": cognitive.integrated.WORLD_STORE.db_path,
        "cognitive_fabric": cognitive.integrated.FABRIC_STORE.db_path,
        "logic": cognitive.integrated.LOGIC_STORE.db_path,
        "cycles": cognitive.integrated.CYCLE_ENGINE.db_path,
    }
    reports = {name: sqlite_health(path) for name, path in stores.items()}
    unhealthy = [
        name
        for name, report in reports.items()
        if not bool(report.get("ok"))
    ]
    policy_drift = [
        name
        for name, report in reports.items()
        if report.get("exists")
        and (
            report.get("journal_mode") != "wal"
            or report.get("synchronous") != 2
            or report.get("foreign_keys") is not True
        )
    ]
    return {
        "ok": not unhealthy and not policy_drift,
        "schema": "MSC-STORAGE-HEALTH-1.0",
        "summary": {
            "stores": len(reports),
            "healthy": len(reports) - len(unhealthy),
            "unhealthy": len(unhealthy),
            "policy_drift": len(policy_drift),
        },
        "unhealthy": unhealthy,
        "policy_drift": policy_drift,
        "stores": reports,
        "read_only": True,
    }


def _bool_env(name: str, default: bool = False) -> bool:
    def legacy():
        value = os.environ.get(name)
        if value is None:
            return default
        return value.strip().lower() in {"1", "true", "yes", "on"}
    if name in {"MSC_REQUIRE_CONNECTOR_ADMIN_ROLE", "MSC_REQUIRE_PERSON_AUTH", "MSC_REMOTE_PUBLIC"}:
        return startup_value(name, legacy)
    return legacy()


def remote_status() -> dict:
    mode = startup_value("MSC_REMOTE_ACCESS_MODE", lambda: os.environ.get("MSC_REMOTE_ACCESS_MODE", "disabled").strip().lower() or "disabled")
    remote_url = os.environ.get("MSC_REMOTE_ACCESS_URL", "").strip()
    lan_url = os.environ.get("MSC_LAN_URL", "").strip()
    hostname = os.environ.get("MSC_REMOTE_HOSTNAME", "").strip()
    deployment_host = os.environ.get("MSC_DEPLOYMENT_HOST", "portable-docker").strip() or "portable-docker"
    direct_modes = {"secure-connector", "connector", "direct-https", "https-device-key"}
    public_enabled = _bool_env("MSC_REMOTE_PUBLIC", False) and mode in direct_modes
    private_overlay = mode in {"tailscale", "tailnet"}
    connector_configured = bool(startup_value("MSC_CONNECTOR_INTERNAL_URL", lambda: os.environ.get("MSC_CONNECTOR_INTERNAL_URL", "")).strip())
    configured = public_enabled if mode in direct_modes else (private_overlay and bool(remote_url))
    return {
        "ok": True,
        "schema": "MSC-REMOTE-ACCESS-2.1",
        "deployment_host": deployment_host,
        "stable_entrypoint": "/msc",
        "lan_url": lan_url or None,
        "remote": {
            "mode": mode,
            "configured": configured,
            "hostname": hostname or None,
            "url": remote_url or None,
            "private_overlay_required": private_overlay,
            "public_exposure": public_enabled,
            "public_component": "https-edge-to-secure-connector" if public_enabled else None,
            "device_bound_authentication": mode in direct_modes or private_overlay,
            "reachability_verified": False,
            "configuration_only": True,
            "new_device_enrollment_remote": _bool_env("MSC_CONNECTOR_ALLOW_REMOTE_ENROLLMENT", False),
            "vpn_required": False if mode in direct_modes else private_overlay,
        },
        "portability": {
            "container_runtime": True,
            "host_identity_required_by_clients": False,
            "persistent_state_externalized": True,
        },
        "safety": {
            "router_port_forward_required": public_enabled,
            "master_publicly_exposed": False,
            "connector_configured": connector_configured,
            "device_private_keys_stored_by_master": False,
            "docker_socket_exposed_to_master": False,
            "connector_database_opened_by_master": False,
            "remote_enrollment_disabled_by_default": True,
            "https_transport_required_for_public_edge": True,
        },
    }


def _json_get(url: str, timeout: float = 4.0) -> tuple[int, dict]:
    request = urllib.request.Request(url, method="GET", headers={"Accept": "application/json", "User-Agent": "MSC-Master/data-readiness"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return int(response.status), json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8") or "{}")
        except Exception:
            payload = {"ok": False, "error": "http_error", "status": exc.code}
        return int(exc.code), payload
    except Exception as exc:
        return 0, {"ok": False, "error": "unavailable", "detail": str(exc)}


def _json_post(
    url: str,
    payload: dict,
    timeout: float = 4.0,
) -> tuple[int, dict]:
    data = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "MSC-Master/ingest-workflow",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return int(response.status), json.loads(
                response.read().decode("utf-8") or "{}"
            )
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8") or "{}")
        except Exception:
            body = {"ok": False, "error": "http_error", "status": exc.code}
        return int(exc.code), body
    except Exception as exc:
        return 0, {"ok": False, "error": "unavailable", "detail": str(exc)}


def _json_delete(
    url: str,
    timeout: float = 4.0,
) -> tuple[int, dict]:
    request = urllib.request.Request(
        url,
        method="DELETE",
        headers={
            "Accept": "application/json",
            "User-Agent": "MSC-Master/ingest-workflow",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return int(response.status), json.loads(
                response.read().decode("utf-8") or "{}"
            )
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8") or "{}")
        except Exception:
            body = {"ok": False, "error": "http_error", "status": exc.code}
        return int(exc.code), body
    except Exception as exc:
        return 0, {"ok": False, "error": "unavailable", "detail": str(exc)}


def data_readiness() -> dict:
    """Describe whether MSC is empty because data is absent or because a service is broken."""
    master = cognitive.integrated.master
    fabric = cognitive.integrated.FABRIC_STORE.snapshot(event_limit=1, memory_limit=1)
    memory = cognitive.integrated.MEMORY_STORE.state(limit=1)
    memory_health = cognitive.integrated.MEMORY_STORE.health(deep=False)
    world = cognitive.integrated.WORLD_STORE.state(limit=1)
    brain = cognitive.COGNITIVE_RUNTIME.state()

    ingest_base = cognitive.integrated.INGEST_UPSTREAM
    ingest_status, ingest_health = _json_get(ingest_base + "/api/health")
    people_status, people = _json_get(ingest_base + "/api/ingest/people?limit=1")

    master_snapshot = master.snapshot()
    people_summary = people.get("summary") if people_status == 200 else {}
    people_summary = people_summary if isinstance(people_summary, dict) else {}
    queue = ingest_health.get("queue") if ingest_status == 200 else {}
    queue = queue if isinstance(queue, dict) else {}

    state_files = []
    for candidate in sorted(master.STATE_DIR.glob("*.sqlite3")) + [master.DB]:
        if candidate.is_file() and not any(x["name"] == candidate.name for x in state_files):
            state_files.append({"name": candidate.name, "size_bytes": candidate.stat().st_size})

    identity_state = IDENTITY_STORE.state()
    learning_state = LEARNING_STORE.state(limit=1)
    medical_state = MEDICAL_STORE.state()
    generation_state = GENERATION_STORE.state(limit=1)
    financial_state = FINANCIAL_STORE.state(limit=1)
    calendar_state = CALENDAR_STORE.state(limit=1)
    relational_state = RELATIONAL_STORE.state(limit=1)

    counts = {
        "master_decisions": int(master_snapshot.get("decisions") or 0),
        "master_proposals": int(master_snapshot.get("proposals") or 0),
        "master_tasks": int(master_snapshot.get("tasks") or 0),
        "fabric_memories": int((fabric.get("totals") or {}).get("memories") or 0),
        "memory_active": int((memory.get("summary") or {}).get("active") or 0),
        "world_entities": int((world.get("summary") or {}).get("entities") or 0),
        "brain_cycles": int((brain.get("summary") or {}).get("cycles") or 0),
        "identity_people": int((identity_state.get("summary") or {}).get("people") or 0),
        "identity_assertions": int((identity_state.get("summary") or {}).get("assertions") or 0),
        "learning_sources": int((learning_state.get("summary") or {}).get("sources") or 0),
        "learning_observations": int((learning_state.get("summary") or {}).get("observations") or 0),
        "medical_events": int((medical_state.get("summary") or {}).get("events") or 0),
        "medical_people": int((medical_state.get("summary") or {}).get("people") or 0),
        "generation_jobs": int((generation_state.get("summary") or {}).get("jobs") or 0),
        "financial_accounts": int((financial_state.get("summary") or {}).get("accounts") or 0),
        "financial_transactions": int((financial_state.get("summary") or {}).get("transactions") or 0),
        "calendar_events": int((calendar_state.get("summary") or {}).get("events") or 0),
        "calendar_candidates": int((calendar_state.get("summary") or {}).get("pending_candidates") or 0),
        "relational_relations": int((relational_state.get("summary") or {}).get("relations") or 0),
        "relational_events": int((relational_state.get("summary") or {}).get("events") or 0),
        "people_known": int(people_summary.get("people_known") or 0),
        "ingest_artifacts": int(people_summary.get("artifacts_total") or 0),
        "ingest_queued": sum(int(v or 0) for v in queue.values()) if queue else 0,
    }
    substantive = sum(counts.values())
    fresh = substantive == 0
    reasons = []
    if fresh:
        reasons.append("Runtime stores are initialized but contain no substantive owner data yet.")
    if counts["identity_people"] == 0:
        reasons.append("The authoritative Human Identity store is initialized but has no people yet.")
    if counts["people_known"] == 0:
        reasons.append("The transitional ingest routing inventory has no person references yet.")
    if (master.ROOT / ".test-runtime3" / "master.db").is_file():
        reasons.append("A repository test-runtime database exists, but production does not auto-import test fixtures.")
    if people_status != 200:
        reasons.append("Ingest person-routing inventory is unavailable.")
    if not memory_health.get("ok"):
        reasons.append("Memory Fabric database health check is failing.")

    return {
        "ok": True,
        "schema": "MSC-DATA-READINESS-1.0",
        "state_root": str(master.STATE_DIR),
        "fresh_install_likely": fresh,
        "counts": counts,
        "state_files": state_files,
        "services": {
            "ingest": {"reachable": ingest_status == 200, "status": ingest_status},
            "people_routing": {"reachable": people_status == 200, "status": people_status, "mode": people.get("mode") if people_status == 200 else None},
            "memory_database": {
                "reachable": True,
                "healthy": bool(memory_health.get("ok")),
                "status": memory_health.get("status"),
                "check": memory_health.get("check"),
                "missing_content_hashes": memory_health.get("missing_content_hashes"),
                "foreign_key_violations": len(memory_health.get("foreign_key_violations") or []),
            },
        },
        "identity": {
            "authoritative_person_store": True,
            "schema": identity_state.get("schema"),
            "people": counts["identity_people"],
            "assertions": counts["identity_assertions"],
            "transitional_ingest_people": counts["people_known"],
            "automatic_legacy_import": False,
        },
        "learning": {
            "schema": learning_state.get("schema"),
            "sources": counts["learning_sources"],
            "observations": counts["learning_observations"],
            "automatic_authoritative_promotion": False,
        },
        "medical": {
            "schema": medical_state.get("schema"),
            "events": counts["medical_events"],
            "people": counts["medical_people"],
            "diagnostic_engine": False,
        },
        "generation": {
            "schema": generation_state.get("schema"),
            "jobs": counts["generation_jobs"],
            "provider_bundled": False,
            "medical_context_default": "excluded",
        },
        "financial": {
            "schema": financial_state.get("schema"),
            "accounts": counts["financial_accounts"],
            "transactions": counts["financial_transactions"],
            "money_storage": "integer_minor_units",
            "automatic_bank_actions": False,
        },
        "calendar": {
            "schema": calendar_state.get("schema"),
            "events": counts["calendar_events"],
            "pending_candidates": counts["calendar_candidates"],
            "extracted_dates_are_candidates": True,
            "automatic_external_calendar_actions": False,
        },
        "migration": {
            "legacy_test_db_detected": (master.ROOT / ".test-runtime3" / "master.db").is_file(),
            "required_for_existing_owner_data": fresh,
            "automatic_import_allowed": False,
        },
        "reasons": reasons,
    }


def _ingest_artifact_inventory(
    ingest_base: str,
    *,
    page_size: int = 5000,
    max_pages: int = 1000,
) -> dict:
    """Fetch an exact artifact-id inventory without a single-response size cap."""
    page_size = max(1, min(int(page_size), 10000))
    max_pages = max(1, min(int(max_pages), 1000))
    artifact_ids: set[str] = set()
    projectable_ids: set[str] = set()
    review_ids: set[str] = set()
    retired_ids: set[str] = set()
    state_aware = False
    offset = 0
    total: int | None = None
    last_status = 0

    for _page in range(max_pages):
        last_status, payload = _json_get(
            ingest_base
            + "/api/ingest/inventory?limit="
            + str(page_size)
            + "&offset="
            + str(offset),
            timeout=8.0,
        )
        if last_status != 200 or not isinstance(payload, dict):
            return {
                "available": False,
                "complete": False,
                "http_status": last_status,
                "total": total,
                "artifact_ids": sorted(artifact_ids),
                "projectable_artifact_ids": sorted(projectable_ids),
                "review_artifact_ids": sorted(review_ids),
                "retired_artifact_ids": sorted(retired_ids),
                "state_aware": False,
                "error": "inventory_endpoint_unavailable",
            }

        try:
            reported_total = max(0, int(payload.get("total") or 0))
        except (TypeError, ValueError):
            return {
                "available": True,
                "complete": False,
                "http_status": last_status,
                "total": total,
                "artifact_ids": sorted(artifact_ids),
                "projectable_artifact_ids": sorted(projectable_ids),
                "review_artifact_ids": sorted(review_ids),
                "retired_artifact_ids": sorted(retired_ids),
                "state_aware": False,
                "error": "invalid_inventory_total",
            }
        total = reported_total if total is None else max(total, reported_total)

        page_ids = payload.get("artifact_ids")
        if not isinstance(page_ids, list):
            return {
                "available": True,
                "complete": False,
                "http_status": last_status,
                "total": total,
                "artifact_ids": sorted(artifact_ids),
                "projectable_artifact_ids": sorted(projectable_ids),
                "review_artifact_ids": sorted(review_ids),
                "retired_artifact_ids": sorted(retired_ids),
                "state_aware": False,
                "error": "invalid_inventory_page",
            }
        for value in page_ids:
            artifact_id = str(value or "").strip()
            if artifact_id:
                artifact_ids.add(artifact_id)

        page_artifacts = payload.get("artifacts")
        state_aware_page = isinstance(page_artifacts, list)
        if state_aware_page:
            state_aware = True
            for item in page_artifacts:
                if not isinstance(item, dict):
                    continue
                artifact_id = str(item.get("id") or "").strip()
                if not artifact_id:
                    continue
                status = str(item.get("status") or "").strip().upper()
                disposition = str(item.get("disposition") or "").strip().upper()
                if status == "APPROVED" or (
                    status == "STAGED" and disposition == "AUTO_STAGE"
                ):
                    projectable_ids.add(artifact_id)
                if status == "STAGED" and disposition == "REVIEW_REQUIRED":
                    review_ids.add(artifact_id)
                if status in {"REJECTED", "SUPERSEDED"}:
                    retired_ids.add(artifact_id)

        next_offset = payload.get("next_offset")
        if next_offset is None:
            complete = len(artifact_ids) == int(total or 0)
            return {
                "available": True,
                "complete": complete,
                "http_status": last_status,
                "total": int(total or 0),
                "artifact_ids": sorted(artifact_ids),
                "projectable_artifact_ids": sorted(projectable_ids),
                "review_artifact_ids": sorted(review_ids),
                "retired_artifact_ids": sorted(retired_ids),
                "state_aware": state_aware,
                "error": None if complete else "inventory_count_mismatch",
            }
        try:
            next_value = int(next_offset)
        except (TypeError, ValueError):
            next_value = -1
        if next_value <= offset:
            return {
                "available": True,
                "complete": False,
                "http_status": last_status,
                "total": int(total or 0),
                "artifact_ids": sorted(artifact_ids),
                "error": "inventory_pagination_stalled",
            }
        offset = next_value

    return {
        "available": True,
        "complete": False,
        "http_status": last_status,
        "total": int(total or 0),
        "artifact_ids": sorted(artifact_ids),
        "projectable_artifact_ids": sorted(projectable_ids),
        "review_artifact_ids": sorted(review_ids),
        "retired_artifact_ids": sorted(retired_ids),
        "state_aware": state_aware,
        "error": "inventory_page_limit_exceeded",
    }


def ingest_acceptance_state() -> dict:
    """Reconcile ingest intake against native MSC projections and review queues."""
    ingest_base = cognitive.integrated.INGEST_UPSTREAM.rstrip("/")
    summary_status, ingest_summary = _json_get(
        ingest_base + "/api/ingest/summary",
        timeout=6.0,
    )
    people_status, routing = _json_get(
        ingest_base + "/api/ingest/people?limit=10000",
        timeout=6.0,
    )
    ready_status, ready_payload = _json_get(
        ingest_base + "/api/ingest/ready?limit=10000",
        timeout=6.0,
    )
    inventory = _ingest_artifact_inventory(ingest_base)

    queue = (
        ingest_summary.get("queue")
        if summary_status == 200 and isinstance(ingest_summary.get("queue"), dict)
        else {}
    )
    routing_summary = (
        routing.get("summary")
        if people_status == 200 and isinstance(routing.get("summary"), dict)
        else {}
    )
    native = INGEST_PROJECTION_STORE.state(limit=1)
    native_summary = native.get("summary") if isinstance(native.get("summary"), dict) else {}
    learning = LEARNING_STORE.state(limit=1)
    learning_summary = learning.get("summary") if isinstance(learning.get("summary"), dict) else {}
    identity = IDENTITY_STORE.state()
    identity_summary = identity.get("summary") if isinstance(identity.get("summary"), dict) else {}
    systems = SYSTEM_REGISTRY.state(limit=1)
    system_summary = systems.get("summary") if isinstance(systems.get("summary"), dict) else {}
    fallback_routing_ids = (
        routing.get("artifact_ids")
        if people_status == 200 and isinstance(routing.get("artifact_ids"), list)
        else None
    )
    if inventory.get("available"):
        routing_ids = list(inventory.get("artifact_ids") or [])
        ingest_artifacts = int(inventory.get("total") or 0)
        routing_inventory_truncated = not bool(inventory.get("complete"))
        projectable_ids = (
            list(inventory.get("projectable_artifact_ids") or [])
            if inventory.get("state_aware")
            else list(routing_ids)
        )
        review_inventory_ids = list(inventory.get("review_artifact_ids") or [])
        retired_inventory_ids = list(inventory.get("retired_artifact_ids") or [])
    else:
        routing_ids = fallback_routing_ids
        ingest_artifacts = int(routing_summary.get("artifacts_total") or 0)
        routing_inventory_truncated = bool(
            routing_summary.get("inventory_truncated")
        )
        # Older ingest nodes do not expose artifact lifecycle metadata.
        projectable_ids = list(routing_ids or [])
        review_inventory_ids = []
        retired_inventory_ids = []
    inventory_unverified = (
        max(0, ingest_artifacts - len(routing_ids))
        if routing_ids is not None
        else ingest_artifacts
    )
    native_candidate_stores = {
        "financial": FINANCIAL_STORE,
        "medical": MEDICAL_STORE,
        "calendar": CALENDAR_STORE,
        "relational": RELATIONAL_STORE,
    }
    if routing_ids is not None:
        native_candidate_pending_by_domain = {
            domain: ingest_candidate_counts_for_artifacts(
                store.connect,
                routing_ids,
            )["pending"]
            for domain, store in native_candidate_stores.items()
        }
        native_candidate_inventory_scoped = True
    else:
        native_candidate_pending_by_domain = {
            domain: int(
                (
                    store.state().get("summary")
                    if isinstance(store.state().get("summary"), dict)
                    else {}
                ).get("pending_ingest_candidates")
                or 0
            )
            for domain, store in native_candidate_stores.items()
        }
        native_candidate_inventory_scoped = False
    native_candidate_pending = sum(
        native_candidate_pending_by_domain.values()
    )
    if routing_ids is not None:
        coverage = INGEST_PROJECTION_STORE.coverage(projectable_ids)
        native_artifacts = int(coverage.get("evidence_present") or 0)
        native_complete = int(coverage.get("core_complete") or 0)
        native_retired = int(coverage.get("retired") or 0)
        native_incomplete = int(coverage.get("core_incomplete") or 0)
        missing_native = int(coverage.get("missing") or 0)
        failure_counts: dict[tuple[str, str], int] = {}
        for item in coverage.get("core_failures") or []:
            if not isinstance(item, dict):
                continue
            key = (
                str(item.get("destination") or ""),
                str(item.get("status") or ""),
            )
            failure_counts[key] = failure_counts.get(key, 0) + 1
        projection_failures = [
            {
                "destination": destination,
                "status": status,
                "count": count,
            }
            for (destination, status), count in sorted(failure_counts.items())
        ]
        core_failed = sum(failure_counts.values())
    else:
        # Compatibility fallback for older ingest services that do not yet
        # expose an explicit artifact inventory.
        native_artifacts = int(native_summary.get("artifacts") or 0)
        native_complete = int(native_summary.get("core_complete") or 0)
        native_retired = int(native_summary.get("retired") or 0)
        native_incomplete = int(native_summary.get("core_incomplete") or 0)
        missing_native = max(0, len(projectable_ids) - native_artifacts)
        core_failed = 0
        projection_failures = []
        for row in native_summary.get("by_destination") or []:
            if not isinstance(row, dict):
                continue
            destination = str(row.get("destination") or "")
            status = str(row.get("status") or "")
            count = int(row.get("count") or 0)
            if destination in {"evidence", "learning", "memory_provenance"} and status in {
                "failed", "blocked", "analysis_failed"
            }:
                core_failed += count
                projection_failures.append(
                    {
                        "destination": destination,
                        "status": status,
                        "count": count,
                    }
                )

    # An explicit active zero must not fall back to historical review counts.
    review_required = int(
        queue["artifacts_active_review_required"]
        if "artifacts_active_review_required" in queue
        else (queue.get("artifacts_review_required") or routing_summary.get("review_required") or 0)
    )
    quarantine = int(queue.get("artifacts_active_quarantine", queue.get("artifacts_quarantine")) or 0)
    failed_jobs = int(queue.get("jobs_failed") or 0)
    workflow_reporting_available = any(
        key in queue
        for key in (
            "work_active",
            "work_review",
            "work_blocked",
            "work_dead_letter",
            "work_completed",
            "work_retired",
            "work_active_queue",
        )
    )
    workflow_active = int(queue.get("work_active") or 0)
    workflow_review = int(queue.get("work_review") or 0)
    workflow_blocked = int(queue.get("work_blocked") or 0)
    workflow_dead_letter = int(queue.get("work_dead_letter") or 0)
    workflow_completed = int(queue.get("work_completed") or 0)
    workflow_retired = int(queue.get("work_retired") or 0)
    workflow_active_queue = int(
        queue.get("work_active_queue")
        or (
            workflow_active
            + workflow_review
            + workflow_blocked
            + workflow_dead_letter
        )
    )

    ingest_learning_pending = int(learning_summary.get("ingest_pending") or 0)
    ingest_training_waiting = int(
        learning_summary.get("ingest_training_waiting") or 0
    )
    ingest_training_pending = int(
        learning_summary.get("ingest_training_pending") or 0
    )
    unresolved_mentions = int(
        identity_summary.get("ingest_unresolved_mentions") or 0
    )
    system_pending = int(system_summary.get("pending_owner_review") or 0)

    ready_rows = (
        ready_payload.get("envelopes")
        if ready_status == 200 and isinstance(ready_payload.get("envelopes"), list)
        else []
    )
    external_ready = sum(
        1 for row in ready_rows
        if isinstance(row, dict)
        and isinstance(row.get("adapter"), dict)
        and bool(row["adapter"].get("configured"))
    )
    external_unconfigured = sum(
        1 for row in ready_rows
        if isinstance(row, dict)
        and (
            not isinstance(row.get("adapter"), dict)
            or not bool(row["adapter"].get("configured"))
        )
    )

    upstream_ok = summary_status == 200 and people_status == 200
    blockers = []
    if not upstream_ok:
        blockers.append("ingest_service_unavailable")
    if ingest_artifacts and not workflow_reporting_available:
        blockers.append("ingest_workflow_state_unavailable")
    if routing_inventory_truncated:
        blockers.append("ingest_artifact_inventory_truncated")
    if inventory_unverified:
        blockers.append("ingest_artifact_inventory_unverified")
    if failed_jobs:
        blockers.append("failed_ingest_jobs")
    if quarantine:
        blockers.append("quarantined_artifacts")
    if missing_native:
        blockers.append("artifacts_missing_native_projection")
    if native_incomplete:
        blockers.append("incomplete_native_projection")
    if core_failed:
        blockers.append("failed_core_projection")
    if workflow_blocked:
        blockers.append("blocked_ingest_workflow")
    if workflow_dead_letter:
        blockers.append("dead_letter_ingest_workflow")

    attention = []
    if workflow_active:
        attention.append("ingest_workflow_processing")
    if workflow_review:
        attention.append("ingest_workflow_review")
    if review_required:
        attention.append("routing_or_classification_review")
    if ingest_learning_pending:
        attention.append("learning_candidates_pending")
    if ingest_training_waiting or ingest_training_pending:
        attention.append("training_curation_pending")
    if unresolved_mentions:
        attention.append("identity_mentions_unresolved")
    if system_pending:
        attention.append("system_definitions_pending_owner_review")
    if native_candidate_pending:
        attention.append("native_domain_candidates_pending_owner_review")

    if blockers:
        status = "BLOCKED"
    elif ingest_artifacts == 0:
        status = "EMPTY_READY"
    elif workflow_active:
        status = "PROCESSING"
    elif attention:
        status = "OWNER_REVIEW"
    else:
        status = "COMPLETE"

    checks = [
        {
            "name": "ingest_service",
            "status": "pass" if upstream_ok else "fail",
            "detail": {
                "summary_http_status": summary_status,
                "routing_http_status": people_status,
                "inventory_http_status": inventory.get("http_status"),
                "inventory_endpoint_available": bool(
                    inventory.get("available")
                ),
                "inventory_complete": bool(inventory.get("complete"))
                if inventory.get("available")
                else not routing_inventory_truncated,
                "artifacts_total": ingest_artifacts,
                "artifacts_projectable": len(projectable_ids),
                "artifacts_owner_review": len(review_inventory_ids),
                "artifacts_retired": len(retired_inventory_ids),
            },
        },
        {
            "name": "native_projection",
            "status": "fail"
            if (
                routing_inventory_truncated
                or inventory_unverified
                or missing_native
                or native_incomplete
                or core_failed
            )
            else "pass",
            "detail": {
                "ingest_artifacts": ingest_artifacts,
                "native_artifacts": native_artifacts,
                "core_complete": native_complete,
                "retired": native_retired,
                "core_incomplete": native_incomplete,
                "missing_native": missing_native,
                "id_reconciliation": routing_ids is not None,
                "inventory_unverified": inventory_unverified,
                "inventory_truncated": routing_inventory_truncated,
                "core_projection_failures": core_failed,
            },
        },
        {
            "name": "workflow_queue",
            "status": (
                "fail"
                if (
                    not workflow_reporting_available
                    or workflow_blocked
                    or workflow_dead_letter
                )
                else "attention"
                if (workflow_active or workflow_review)
                else "pass"
            ),
            "detail": {
                "active_queue": workflow_active_queue,
                "processing": workflow_active,
                "review": workflow_review,
                "blocked": workflow_blocked,
                "dead_letter": workflow_dead_letter,
                "completed": workflow_completed,
                "retired": workflow_retired,
                "reporting_available": workflow_reporting_available,
                "drained": (
                    workflow_reporting_available
                    and workflow_active_queue == 0
                ),
            },
        },
        {
            "name": "routing_review",
            "status": (
                "fail"
                if (quarantine or failed_jobs)
                else "attention"
                if review_required
                else "pass"
            ),
            "detail": {
                "review_required": review_required,
                "quarantine": quarantine,
                "failed_jobs": failed_jobs,
            },
        },
        {
            "name": "learning_review",
            "status": "attention" if ingest_learning_pending else "pass",
            "detail": {
                "pending": ingest_learning_pending,
                "approved": int(learning_summary.get("ingest_approved") or 0),
            },
        },
        {
            "name": "training_curation",
            "status": "attention"
            if (ingest_training_waiting or ingest_training_pending)
            else "pass",
            "detail": {
                "waiting_for_learning_review": ingest_training_waiting,
                "pending_owner_curation": ingest_training_pending,
                "training_execution_performed": False,
            },
        },
        {
            "name": "identity_resolution",
            "status": "attention" if unresolved_mentions else "pass",
            "detail": {
                "unresolved_ingest_mentions": unresolved_mentions,
            },
        },
        {
            "name": "system_registry",
            "status": "attention" if system_pending else "pass",
            "detail": {
                "pending_owner_review": system_pending,
                "confirmed": int(system_summary.get("confirmed") or 0),
            },
        },
        {
            "name": "native_domain_review",
            "status": "attention"
            if native_candidate_pending
            else "pass",
            "detail": {
                "pending_total": native_candidate_pending,
                **{
                    domain + "_pending": count
                    for domain, count
                    in native_candidate_pending_by_domain.items()
                },
                "artifact_inventory_scoped": (
                    native_candidate_inventory_scoped
                ),
                "authoritative_write_performed": False,
            },
        },
    ]

    return {
        "ok": not bool(blockers),
        "schema": "MSC-INGEST-ACCEPTANCE-1.0",
        "status": status,
        "blockers": blockers,
        "attention": attention,
        "counts": {
            "ingest_artifacts": ingest_artifacts,
            "projectable_artifacts": len(projectable_ids),
            "owner_review_artifacts": len(review_inventory_ids),
            "retired_artifacts": len(retired_inventory_ids),
            "native_core_complete": native_complete,
            "native_retired": native_retired,
            "native_core_incomplete": native_incomplete,
            "native_missing": missing_native,
            "inventory_unverified": inventory_unverified,
            "review_required": review_required,
            "quarantine": quarantine,
            "failed_jobs": failed_jobs,
            "workflow_active_queue": workflow_active_queue,
            "workflow_processing": workflow_active,
            "workflow_review": workflow_review,
            "workflow_blocked": workflow_blocked,
            "workflow_dead_letter": workflow_dead_letter,
            "workflow_completed": workflow_completed,
            "workflow_retired": workflow_retired,
            "learning_pending": ingest_learning_pending,
            "training_waiting": ingest_training_waiting,
            "training_pending": ingest_training_pending,
            "identity_mentions_unresolved": unresolved_mentions,
            "system_definitions_pending": system_pending,
            "native_domain_candidates_pending": native_candidate_pending,
            "native_domain_candidates_pending_by_domain": (
                native_candidate_pending_by_domain
            ),
            "external_handoffs_ready": external_ready,
            "external_handoffs_unconfigured": external_unconfigured,
        },
        "projection_failures": projection_failures,
        "checks": checks,
        "external_adapter_policy": {
            "required_for_native_completion": False,
            "unconfigured_external_handoffs": external_unconfigured,
        },
        "success_definition": (
            "Every projectable ingest artifact (APPROVED or deterministic AUTO_STAGE) "
            "has completed Evidence, Learning-source, and provenance-Memory projection; "
            "no required core projection silently failed or dead-lettered. Artifacts "
            "that still require owner routing/classification review are reported as "
            "OWNER_REVIEW rather than falsely counted as projection failures."
        ),
    }


def fabric_ingest_lineage_state(limit: int = 25) -> dict:
    """Build a bounded cross-Fabric lineage graph without opening ingest SQLite."""
    limit = max(1, min(int(limit), 100))
    ingest_base = cognitive.integrated.INGEST_UPSTREAM.rstrip("/")
    status, payload = _json_get(
        ingest_base + "/api/ingest/jobs?limit=" + str(limit),
        timeout=8.0,
    )
    if status != 200:
        return {
            "ok": False,
            "schema": "MSC-FABRIC-VISUALIZER-1.0",
            "mode": "ingest_lineage",
            "error": "ingest_inventory_unavailable",
            "upstream_status": status,
            "nodes": [],
            "edges": [],
            "summary": {"jobs": 0, "artifacts": 0, "nodes": 0, "edges": 0},
        }

    jobs = payload.get("jobs") if isinstance(payload.get("jobs"), list) else []
    nodes: list[dict] = []
    edges: list[dict] = []
    node_index: dict[str, dict] = {}
    edge_ids: set[str] = set()
    artifact_ids: set[str] = set()
    job_ids: set[str] = set()

    def add_node(node_id: str, kind: str, title: str, status_value: str = "", **detail) -> None:
        node_id = str(node_id or "").strip()
        if not node_id:
            return
        if node_id in node_index:
            current = node_index[node_id]
            if not str(current.get("status") or "") and status_value:
                current["status"] = str(status_value)
            if isinstance(current.get("detail"), dict):
                current["detail"].update(detail)
            return
        item = {
            "id": node_id,
            "kind": kind,
            "title": str(title or node_id),
            "status": str(status_value or ""),
            "detail": detail,
        }
        nodes.append(item)
        node_index[node_id] = item

    def add_edge(source: str, target: str, kind: str, **detail) -> None:
        source = str(source or "").strip()
        target = str(target or "").strip()
        if not source or not target:
            return
        edge_id = f"{source}->{target}:{kind}"
        if edge_id in edge_ids:
            return
        edge_ids.add(edge_id)
        edges.append({
            "id": edge_id,
            "source": source,
            "target": target,
            "kind": kind,
            "detail": detail,
        })

    for job_row in jobs[:limit]:
        if not isinstance(job_row, dict):
            continue
        job_id = str(job_row.get("id") or job_row.get("job_id") or "").strip()
        if not job_id or job_id in job_ids:
            continue
        detail_status, detail_payload = _json_get(
            ingest_base + "/api/ingest/jobs/" + urllib.parse.quote(job_id, safe=""),
            timeout=8.0,
        )
        job = (
            detail_payload.get("job")
            if detail_status == 200 and isinstance(detail_payload.get("job"), dict)
            else job_row
        )
        job_ids.add(job_id)
        job_node = "job:" + job_id
        add_node(
            job_node,
            "ingest_job",
            job.get("source_name") or job_id,
            job.get("status") or job.get("disposition") or "",
            job_id=job_id,
            source_project=job.get("source_project"),
            disposition=job.get("disposition"),
            source_sha256=job.get("source_sha256"),
        )

        for artifact in job.get("artifacts") or []:
            if not isinstance(artifact, dict):
                continue
            artifact_id = str(artifact.get("id") or "").strip()
            if not artifact_id:
                continue
            artifact_ids.add(artifact_id)
            artifact_node = "artifact:" + artifact_id
            add_node(
                artifact_node,
                "artifact",
                artifact.get("relative_path") or artifact_id,
                artifact.get("status") or artifact.get("disposition") or "",
                artifact_id=artifact_id,
                domain=artifact.get("domain"),
                artifact_type=artifact.get("artifact_type"),
                disposition=artifact.get("disposition"),
                sha256=artifact.get("sha256"),
            )
            add_edge(job_node, artifact_node, "contains")

            native = INGEST_PROJECTION_STORE.artifact_state(artifact_id)
            lineage = (
                native.get("provenance_lineage")
                if isinstance(native.get("provenance_lineage"), dict)
                else {}
            )
            for lineage_node in lineage.get("nodes") or []:
                if not isinstance(lineage_node, dict):
                    continue
                add_node(
                    str(lineage_node.get("id") or ""),
                    str(lineage_node.get("kind") or "provenance"),
                    str(lineage_node.get("title") or lineage_node.get("id") or ""),
                    str(lineage_node.get("status") or ""),
                    **(
                        lineage_node.get("detail")
                        if isinstance(lineage_node.get("detail"), dict)
                        else {}
                    ),
                )
            for lineage_edge in lineage.get("edges") or []:
                if not isinstance(lineage_edge, dict):
                    continue
                add_edge(
                    str(lineage_edge.get("source") or ""),
                    str(lineage_edge.get("target") or ""),
                    str(lineage_edge.get("kind") or "provenance"),
                    **(
                        lineage_edge.get("detail")
                        if isinstance(lineage_edge.get("detail"), dict)
                        else {}
                    ),
                )
            for projection in native.get("projections") or []:
                if not isinstance(projection, dict):
                    continue
                destination = str(projection.get("destination") or "").strip()
                if not destination:
                    continue
                projection_node = f"projection:{artifact_id}:{destination}"
                add_node(
                    projection_node,
                    "native_projection",
                    destination.replace("_", " ").title(),
                    projection.get("status") or "",
                    artifact_id=artifact_id,
                    destination=destination,
                    projection_detail=projection.get("detail") or {},
                )
                add_edge(artifact_node, projection_node, "projects_to")

    if artifact_ids:
        learning = LEARNING_STORE.state(limit=500)
        source_by_id = {}
        for source in learning.get("sources") or []:
            if not isinstance(source, dict):
                continue
            source_ref = str(source.get("source_ref") or "")
            if source_ref in artifact_ids:
                source_by_id[str(source.get("source_id") or "")] = source_ref

        for observation in learning.get("observations") or []:
            if not isinstance(observation, dict):
                continue
            source_ref = source_by_id.get(str(observation.get("source_id") or ""))
            observation_id = str(observation.get("observation_id") or "")
            if not source_ref or not observation_id:
                continue
            node_id = "learning:" + observation_id
            add_node(
                node_id,
                "learning_candidate",
                observation.get("feature_type") or observation_id,
                observation.get("review_state") or "",
                observation_id=observation_id,
                artifact_id=source_ref,
                training_status=observation.get("training_status"),
                confidence=observation.get("confidence"),
                derivation_type=observation.get("derivation_type"),
                extractor=observation.get("extractor"),
            )
            add_edge("artifact:" + source_ref, node_id, "learning_candidate")

        for memory in cognitive.integrated.MEMORY_STORE.by_source_refs(
            "ingest_artifact",
            artifact_ids,
            kind="provenance",
            include_archived=True,
            limit=max(100, min(800, len(artifact_ids) * 3)),
        ):
            if not isinstance(memory, dict):
                continue
            artifact_id = str(memory.get("source_ref") or "")
            memory_id = str(memory.get("memory_id") or "")
            if artifact_id not in artifact_ids or not memory_id:
                continue
            node_id = "memory:" + memory_id
            add_node(
                node_id,
                "memory_record",
                memory.get("subject") or memory_id,
                memory.get("status") or "",
                memory_id=memory_id,
                artifact_id=artifact_id,
                memory_kind=memory.get("kind"),
                person_ref=memory.get("person_ref"),
                source_kind=memory.get("source_kind"),
                source_ref=memory.get("source_ref"),
            )
            projection_node = f"projection:{artifact_id}:memory_provenance"
            if any(node.get("id") == projection_node for node in nodes):
                add_edge(projection_node, node_id, "materialized_as")
            else:
                add_edge("artifact:" + artifact_id, node_id, "provenance_memory")

        for mention in IDENTITY_STORE.list_mentions(limit=2000):
            if not isinstance(mention, dict):
                continue
            source_ref = str(mention.get("source_ref") or "")
            if (
                str(mention.get("source_kind") or "") != "ingest_artifact"
                or source_ref not in artifact_ids
            ):
                continue
            mention_id = str(mention.get("mention_id") or "")
            if not mention_id:
                continue
            node_id = "mention:" + mention_id
            add_node(
                node_id,
                "identity_mention",
                mention.get("raw_text") or mention_id,
                mention.get("status") or "",
                mention_id=mention_id,
                artifact_id=source_ref,
                relationship_role=mention.get("relationship_role"),
                resolved_person_id=mention.get("resolved_person_id"),
                resolution_basis=mention.get("resolution_basis"),
            )
            add_edge("artifact:" + source_ref, node_id, "identity_mention")

        systems = SYSTEM_REGISTRY.state(limit=1000)
        for system in systems.get("systems") or []:
            if not isinstance(system, dict):
                continue
            artifact_id = str(system.get("source_artifact_id") or "")
            system_id = str(system.get("system_id") or "")
            if artifact_id not in artifact_ids or not system_id:
                continue
            node_id = "system:" + system_id
            add_node(
                node_id,
                "system_candidate",
                system.get("title") or system_id,
                system.get("status") or "",
                system_id=system_id,
                artifact_id=artifact_id,
                system_kind=system.get("system_kind"),
                relative_path=system.get("relative_path"),
                learning_observation_id=system.get("learning_observation_id"),
            )
            add_edge("artifact:" + artifact_id, node_id, "system_candidate")

    kinds: dict[str, int] = {}
    statuses: dict[str, int] = {}
    for node in nodes:
        kinds[node["kind"]] = kinds.get(node["kind"], 0) + 1
        status_value = str(node.get("status") or "unknown")
        statuses[status_value] = statuses.get(status_value, 0) + 1

    return {
        "ok": True,
        "schema": "MSC-FABRIC-VISUALIZER-1.0",
        "mode": "ingest_lineage",
        "nodes": nodes,
        "edges": edges,
        "summary": {
            "jobs": len(job_ids),
            "artifacts": len(artifact_ids),
            "nodes": len(nodes),
            "edges": len(edges),
            "by_kind": kinds,
            "by_status": statuses,
        },
        "policy": {
            "ingest_access": "http_api_only",
            "master_owned_projection_stores": True,
            "provenance_lineage_schema": "MSC-PROVENANCE-LINEAGE-GRAPH-1.0",
            "source_fact_authority": "evidence_engine",
            "derived_engines_may_rewrite_source_facts": False,
            "raw_source_bytes_embedded": False,
            "external_adapters_required": False,
        },
    }


def generation_provider_registry() -> GenerationProviderRegistry:
    return GenerationProviderRegistry.from_env()


def generation_context(person_ids: list[str]) -> dict:
    people = []
    learning = []
    for person_id in sorted(set(str(x).strip() for x in person_ids if str(x).strip())):
        profile = IDENTITY_STORE.resolved_profile(person_id)
        people.append({
            "person_id": person_id,
            "profile": profile.get("profile") or {},
            "unresolved_conflicts": profile.get("unresolved_conflicts") or [],
        })
        approved = LEARNING_STORE.context(person_id=person_id, limit=200)
        learning.extend(approved.get("items") or [])
    return {
        "schema": "MSC-GENERATION-CONTEXT-1.0",
        "human_identity": people,
        "approved_learning": learning,
        "medical_included": False,
        "policy": {
            "identity_projection_with_provenance": True,
            "learning_approved_only": True,
            "medical_excluded_by_default": True,
            "raw_source_bytes_included": False,
        },
    }


def migration_source_discovery() -> MigrationSourceDiscovery:
    roots = roots_from_env(os.environ.get("MSC_MIGRATION_SOURCE_ROOTS"))
    hash_limit = int(os.environ.get("MSC_MIGRATION_DISCOVERY_HASH_LIMIT", str(64 * 1024 * 1024)))
    parse_limit = int(os.environ.get("MSC_MIGRATION_DISCOVERY_PARSE_LIMIT", str(8 * 1024 * 1024)))
    return MigrationSourceDiscovery(
        roots,
        deny_roots=[cognitive.integrated.master.STATE_DIR],
        hash_limit_bytes=hash_limit,
        parse_limit_bytes=parse_limit,
    )


def migration_source_inventory(max_files: int = 500) -> dict:
    return migration_source_discovery().discover(max_files=max_files)



def register_learning_thor_project_record(
    plan: dict,
    bootstrap: dict,
    *,
    actor: str = "owner-admin",
) -> dict:
    if str(plan.get("migration_type") or "") != "learning_thor":
        raise ValueError("plan is not a Learning Thor migration")
    bundle = plan.get("bundle") if isinstance(plan.get("bundle"), dict) else {}
    project = bundle.get("project") if isinstance(bundle.get("project"), dict) else {}
    project_id = str(project.get("project_id") or "learning-thor").strip()
    relation = (
        bootstrap.get("relation")
        if isinstance(bootstrap.get("relation"), dict)
        else {}
    )
    relation_id = str(relation.get("relation_id") or "").strip() or None
    record = PROJECT_REGISTRY.register_project(
        project_id=project_id,
        title=str(project.get("title") or "Learning Thor"),
        project_kind="chatgpt_project_migration",
        source_project_label="Learning Thor",
        source_migration_plan_id=str(plan.get("plan_id") or "") or None,
        primary_relation_id=relation_id,
        metadata={
            "blueprint_schema": project.get("schema"),
            "migration_strategy": project.get("migration_strategy"),
            "architecture_markers": project.get("architecture_markers") or [],
            "runtime_contract": project.get("runtime_contract") or {},
            "identity_policy": project.get("identity_policy") or {},
            "source_gaps": project.get("gaps") or [],
            "source_package_version": (
                (bundle.get("package") or {}).get("version")
                if isinstance(bundle.get("package"), dict)
                else None
            ),
        },
        actor=actor,
    )
    label_bindings = (
        bootstrap.get("source_label_bindings")
        if isinstance(bootstrap.get("source_label_bindings"), dict)
        else {}
    )
    actor_person = (
        bootstrap.get("actor")
        if isinstance(bootstrap.get("actor"), dict)
        else {}
    )
    counterpart = (
        bootstrap.get("counterpart")
        if isinstance(bootstrap.get("counterpart"), dict)
        else {}
    )
    actor_id = str(actor_person.get("person_id") or "").strip()
    counterpart_id = str(counterpart.get("person_id") or "").strip()
    if actor_id:
        PROJECT_REGISTRY.bind_person(
            project_id,
            role="actor",
            person_id=actor_id,
            source_labels=[
                label
                for label, person_id in label_bindings.items()
                if str(person_id or "").strip() == actor_id
            ],
            metadata={"canonical": True, "global_aliases_created": False},
            actor=actor,
        )
    if counterpart_id:
        PROJECT_REGISTRY.bind_person(
            project_id,
            role="counterpart",
            person_id=counterpart_id,
            source_labels=[
                label
                for label, person_id in label_bindings.items()
                if str(person_id or "").strip() == counterpart_id
            ],
            metadata={"canonical": True, "global_aliases_created": False},
            actor=actor,
        )
    for component in bootstrap.get("components") or []:
        if not isinstance(component, dict):
            continue
        component_id = str(component.get("component_id") or "").strip()
        if not component_id:
            continue
        PROJECT_REGISTRY.bind_component(
            project_id,
            component_id=component_id,
            title=str(component.get("title") or component_id),
            binding_kind=str(component.get("binding_kind") or "native"),
            implementation=component.get("implementation") or [],
            source_status=str(component.get("source_status") or "unknown"),
            owner_review_required=bool(
                component.get("owner_review_required")
            ),
            metadata={
                "runtime_binding": component.get("runtime_binding"),
                "source_artifact_count": component.get("source_artifact_count"),
                "source_artifacts": component.get("source_artifacts") or [],
                "required_source": bool(component.get("required_source")),
                "match_mode": component.get("match_mode"),
            },
            actor=actor,
        )
    return PROJECT_REGISTRY.get_project(project_id)


def _learning_thor_runtime_completion(runtime_runs: list[dict], *, plan_id=None, relation_id=None) -> dict:
    runs = [item for item in runtime_runs if isinstance(item, dict)]
    latest_run = runs[-1] if runs else None
    latest_status = str(((latest_run or {}).get("metadata") or {}).get("status") or "").upper()
    readback = None
    passing_runs = []
    if latest_status == "PASS":
        readback = verify_migration_bootstrap(
            RELATIONAL_RUNTIME, plan_id=plan_id, relation_id=relation_id,
            run_id=latest_run.get("target_ref"),
        )
        state = "PASS" if readback["ok"] else "UNVERIFIED"
        if readback["ok"]:
            passing_runs = [latest_run]
    elif latest_status in {"FAIL", "FAILED", "ERROR", "BLOCKED"}:
        state = "FAILED"
    else:
        state = "PENDING"
    return {
        "state": state,
        "passing_runs": passing_runs,
        "latest_run": latest_run,
        "latest_status": latest_status or None,
        "readback": readback,
        "retryable": state == "FAILED" or not runs,
    }


def _latest_learning_thor_runtime_attempt(
    plan_id: str,
    relation_id: str,
) -> dict | None:
    with RELATIONAL_STORE.connect() as c:
        rows = c.execute(
            """
            SELECT run_id,metadata_json
            FROM relational_runtime_runs
            WHERE relation_id=?
            ORDER BY started_at DESC
            LIMIT 50
            """,
            (relation_id,),
        ).fetchall()
    for row in rows:
        try:
            metadata = json.loads(row["metadata_json"] or "{}")
        except Exception:
            metadata = {}
        if str(metadata.get("migration_plan_id") or "") != plan_id:
            continue
        try:
            return RELATIONAL_RUNTIME.run_state(str(row["run_id"]))
        except KeyError:
            continue
    return None


def _record_learning_thor_runtime_attempt(
    plan_id: str,
    project: dict,
    relation_id: str,
    actor: str,
    runtime: dict,
) -> tuple[dict, dict]:
    updated = MIGRATION_STORE.record_learning_thor_runtime_bootstrap(
        plan_id,
        actor,
        runtime,
    )
    run = runtime.get("run") if isinstance(runtime.get("run"), dict) else {}
    project_id = str(project.get("project_id") or "learning-thor")
    runtime_metadata = {
        "migration_plan_id": plan_id,
        "mode": run.get("mode"),
        "boot_receipt_id": run.get("boot_receipt_id"),
        "writeback_receipt_id": run.get("writeback_receipt_id"),
        "error_code": run.get("error_code"),
        "verification": runtime.get("verification") or {},
    }
    try:
        PROJECT_REGISTRY.record_runtime_run(
            project_id,
            run_id=str(run.get("run_id") or ""),
            runtime_kind="relational_v2_2",
            relation_id=relation_id,
            status=run.get("status"),
            local_date=run.get("local_date"),
            metadata=runtime_metadata,
            actor=actor,
        )
    except KeyError:
        PROJECT_REGISTRY.register_project(
            project_id=project_id,
            title=str(project.get("title") or "Learning Thor"),
            project_kind="chatgpt_project_migration",
            source_project_label="Learning Thor",
            source_migration_plan_id=plan_id,
            primary_relation_id=relation_id,
            metadata={
                "blueprint_schema": project.get("schema"),
                "migration_strategy": project.get("migration_strategy"),
            },
            actor=actor,
        )
        PROJECT_REGISTRY.record_runtime_run(
            project_id,
            run_id=str(run.get("run_id") or ""),
            runtime_kind="relational_v2_2",
            relation_id=relation_id,
            status=run.get("status"),
            local_date=run.get("local_date"),
            metadata=runtime_metadata,
            actor=actor,
        )
    return updated, run


def start_learning_thor_project_runtime(
    plan_id: str,
    *,
    actor: str = "owner-admin",
    local_date: str | None = None,
) -> dict:
    plan = MIGRATION_STORE.get_plan(plan_id)
    if plan.get("migration_type") != "learning_thor":
        raise ValueError("plan is not a Learning Thor migration")
    if plan.get("status") not in {"running", "applied"}:
        raise ValueError("Learning Thor migration must be started before runtime bootstrap")

    existing_runs = [
        item
        for item in (plan.get("targets") or [])
        if item.get("target_kind") == "relational_runtime_run"
    ]
    bound_relation = next(
        (t.get("target_ref") for t in (plan.get("targets") or [])
         if t.get("target_kind") == "relational_project"), None
    )
    runtime_completion = _learning_thor_runtime_completion(
        existing_runs, plan_id=plan_id, relation_id=bound_relation,
    )
    if runtime_completion["state"] == "UNVERIFIED":
        return {
            "ok": False, "schema": "MSC-LEARNING-THOR-RUNTIME-BOOTSTRAP-1.0",
            "deduplicated": False, "retryable": False, "plan_id": plan_id,
            "relation_id": bound_relation, "status": "UNVERIFIED",
            "readback": runtime_completion["readback"],
            "detail": "Prior PASS cannot be verified against current native heads; review required before replay.",
            "plan": plan,
        }
    if existing_runs and runtime_completion["state"] == "PENDING":
        raise ValueError("Existing native bootstrap attempt is pending; review before retry")
    if runtime_completion["state"] == "PASS":
        latest = runtime_completion["passing_runs"][-1]
        return {
            "ok": True,
            "schema": "MSC-LEARNING-THOR-RUNTIME-BOOTSTRAP-1.0",
            "deduplicated": True,
            "plan_id": plan_id,
            "run_id": latest.get("target_ref"),
            "relation_id": (latest.get("metadata") or {}).get("relation_id"),
            "status": (latest.get("metadata") or {}).get("status"),
            "readback": runtime_completion["readback"],
            "detail": "Learning Thor migration already has a passing native runtime bootstrap with current readback",
            "plan": plan,
        }

    project = (
        (plan.get("bundle") or {}).get("project")
        if isinstance(plan.get("bundle"), dict)
        and isinstance((plan.get("bundle") or {}).get("project"), dict)
        else {}
    )
    gaps = [
        item
        for item in (project.get("gaps") or [])
        if isinstance(item, dict)
        and bool(item.get("blocks_project_bootstrap", True))
    ]
    if gaps:
        raise ValueError(
            "Learning Thor runtime bootstrap blocked by required project source gaps"
        )

    relation_target = next(
        (
            item
            for item in (plan.get("targets") or [])
            if item.get("target_kind") == "relational_project"
        ),
        None,
    )
    relation_id = (
        str(relation_target.get("target_ref") or "").strip()
        if isinstance(relation_target, dict)
        else ""
    )
    if not relation_id:
        raise ValueError("Learning Thor canonical relational project is not bound")

    ingest_target = next(
        (
            item
            for item in (plan.get("targets") or [])
            if item.get("target_kind") == "ingest_job"
        ),
        None,
    )
    job_id = (
        str(ingest_target.get("target_ref") or "").strip()
        if isinstance(ingest_target, dict)
        else ""
    )
    if not job_id:
        raise ValueError("Learning Thor migration has no ingest job target")

    pending = [
        item
        for item in RELATIONAL_STORE.list_ingest_candidates_for_job(
            job_id,
            status="pending",
            limit=10000,
        )
        if isinstance(item.get("payload"), dict)
        and item["payload"].get("schema")
        == "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0"
    ]
    if pending:
        raise ValueError(
            f"Learning Thor runtime bootstrap blocked by {len(pending)} pending relational replay candidate(s)"
        )

    project_pending = [
        item
        for item in PROJECT_REGISTRY.list_ingest_candidates_for_job(
            job_id,
            status="pending",
            limit=10000,
        )
        if isinstance(item.get("payload"), dict)
        and item["payload"].get("schema")
        == LEARNING_THOR_PROJECT_STATE_CANDIDATE_SCHEMA
    ]
    if project_pending:
        raise ValueError(
            f"Learning Thor runtime bootstrap blocked by {len(project_pending)} pending project-state candidate(s)"
        )

    materialization = materialize_learning_thor_approved_replays(
        job_id,
        actor=actor,
    )
    if int(materialization.get("failed") or 0):
        raise ValueError("Learning Thor replay materialization has failures")
    if int(materialization.get("waiting") or 0):
        raise ValueError(
            "Learning Thor replay materialization is still waiting on required source metadata or binding"
        )

    project_state_materialization = (
        materialize_learning_thor_approved_project_states(
            job_id,
            actor=actor,
        )
    )
    if int(project_state_materialization.get("failed") or 0):
        raise ValueError("Learning Thor project-state materialization has failures")
    if int(project_state_materialization.get("waiting") or 0):
        raise ValueError(
            "Learning Thor project-state materialization is still waiting"
        )
    try:
        project_record = PROJECT_REGISTRY.get_project(
            str(project.get("project_id") or "learning-thor")
        )
    except KeyError as exc:
        raise ValueError(
            "Learning Thor first-class Project Registry record is missing"
        ) from exc
    state_kinds = {
        str(item.get("state_kind") or "")
        for item in (project_record.get("historical_states") or [])
    }
    required_state_kinds = {
        "legacy_current_heads",
        "legacy_eod_close",
    }
    missing_state_kinds = sorted(required_state_kinds - state_kinds)
    if missing_state_kinds:
        raise ValueError(
            "Learning Thor runtime bootstrap requires reviewed frozen project "
            "state: " + ", ".join(missing_state_kinds)
        )

    relational_state = RELATIONAL_STORE.state(relation_id, limit=20)
    event_count = int(
        (relational_state.get("summary") or {}).get("events") or 0
    )
    with RELATIONAL_STORE.connect() as c:
        runtime_eligible_event_count = int(
            c.execute(
                """
                SELECT COUNT(*) FROM evidence_events
                WHERE relation_id=? AND runtime_eligible=1
                """,
                (relation_id,),
            ).fetchone()[0]
        )
    if runtime_eligible_event_count <= 0:
        raise ValueError(
            "Learning Thor runtime bootstrap requires at least one owner-approved "
            "current direct/raw evidence event eligible for live V2.2 runtime"
        )

    migration_head_seed = RELATIONAL_STORE.latest_migration_head_seed(
        relation_id
    )
    migration_runtime_checkpoint = RELATIONAL_RUNTIME.latest_migration_checkpoint(
        relation_id,
        usable_only=True,
    )
    runtime_metadata = {
        "migration_plan_id": plan_id,
        "source_project": "Learning Thor",
        "migration_head_seed_id": (
            migration_head_seed.get("seed_id")
            if isinstance(migration_head_seed, dict)
            else None
        ),
        "migration_runtime_horizon": (
            migration_head_seed.get("runtime_horizon")
            if isinstance(migration_head_seed, dict)
            else None
        ),
        "migration_runtime_checkpoint_id": (
            migration_runtime_checkpoint.get("checkpoint_id")
            if isinstance(migration_runtime_checkpoint, dict)
            else None
        ),
        "migration_runtime_checkpoint_schema": (
            migration_runtime_checkpoint.get("source_schema")
            if isinstance(migration_runtime_checkpoint, dict)
            else None
        ),
        "migration_legacy_run_id": (
            migration_runtime_checkpoint.get("legacy_run_id")
            if isinstance(migration_runtime_checkpoint, dict)
            else None
        ),
        "project_id": project.get("project_id") or "learning-thor",
        "project_blueprint_schema": project.get("schema"),
        "migrated_evidence_events": event_count,
        "runtime_eligible_migrated_evidence_events": (
            runtime_eligible_event_count
        ),
        "historical_or_nonlive_evidence_excluded": (
            event_count - runtime_eligible_event_count
        ),
        "replay_reinfers": False,
        "replay_recalibrates": False,
        "historical_wall_values_auto_applied": False,
        "calibration_values_auto_applied": False,
    }
    try:
        runtime = RELATIONAL_RUNTIME.cold_start(
            relation_id,
            local_date=local_date,
            mode="learning_thor_migration_bootstrap",
            metadata=runtime_metadata,
        )
    except Exception as exc:
        runtime = _latest_learning_thor_runtime_attempt(plan_id, relation_id)
        if runtime is None:
            raise
        updated, run = _record_learning_thor_runtime_attempt(
            plan_id,
            project,
            relation_id,
            actor,
            runtime,
        )
        return {
            "ok": False,
            "schema": "MSC-LEARNING-THOR-RUNTIME-BOOTSTRAP-1.0",
            "deduplicated": False,
            "retryable": True,
            "plan_id": plan_id,
            "relation_id": relation_id,
            "run_id": run.get("run_id"),
            "status": run.get("status"),
            "error": str(exc),
            "runtime": runtime,
            "materialization": materialization,
            "project_state_materialization": project_state_materialization,
            "plan": updated,
        }

    updated, run = _record_learning_thor_runtime_attempt(
        plan_id,
        project,
        relation_id,
        actor,
        runtime,
    )
    status = str(run.get("status") or "").upper()
    readback = (verify_migration_bootstrap(
        RELATIONAL_RUNTIME, plan_id=plan_id, relation_id=relation_id,
        run_id=run.get("run_id"),
    ) if status == "PASS" else None)
    if status == "PASS" and (not runtime.get("ok") or not readback["ok"]):
        status = "UNVERIFIED"
    return {
        "ok": status == "PASS",
        "readback": readback,
        "schema": "MSC-LEARNING-THOR-RUNTIME-BOOTSTRAP-1.0",
        "deduplicated": False,
        "retryable": status in {"FAIL", "FAILED", "ERROR", "BLOCKED"},
        "plan_id": plan_id,
        "relation_id": relation_id,
        "run_id": run.get("run_id"),
        "status": run.get("status"),
        "runtime": runtime,
        "materialization": materialization,
        "project_state_materialization": project_state_materialization,
        "plan": updated,
    }


def learning_thor_migration_reconcile(
    plan_id: str,
    actor: str = "owner-admin",
) -> dict:
    """Reconcile one Learning Thor migration against its own native Ingest job."""
    plan = MIGRATION_STORE.get_plan(plan_id)
    if plan.get("migration_type") != "learning_thor":
        raise ValueError("plan is not a Learning Thor migration")
    if plan.get("status") not in {"running", "failed", "applied"}:
        raise ValueError("Learning Thor plan has not started")

    ingest_targets = [
        item
        for item in (plan.get("targets") or [])
        if item.get("target_kind") == "ingest_job"
    ]
    if not ingest_targets:
        raise ValueError("Learning Thor plan has no ingest job target")
    job_id = str(ingest_targets[-1].get("target_ref") or "").strip()
    if not job_id:
        raise ValueError("Learning Thor ingest target has no job id")

    ingest_base = cognitive.integrated.INGEST_UPSTREAM.rstrip("/")
    job_status, payload = _json_get(
        ingest_base
        + "/api/ingest/jobs/"
        + urllib.parse.quote(job_id, safe=""),
        timeout=12.0,
    )
    job = payload.get("job") if isinstance(payload, dict) else None
    if job_status != 200 or not isinstance(job, dict):
        report = {
            "ok": False,
            "schema": "MSC-LEARNING-THOR-MIGRATION-RECONCILE-1.0",
            "plan_id": plan_id,
            "job_id": job_id,
            "status": "BLOCKED",
            "blockers": ["ingest_job_unavailable"],
            "attention": [],
            "summary": {
                "ingest_http_status": job_status,
                "artifacts_observed": 0,
            },
            "phases": {},
        }
        updated = MIGRATION_STORE.record_learning_thor_reconciliation(
            plan_id,
            actor,
            report,
            complete=False,
        )
        report["plan"] = updated
        return report

    # Repair idempotent native capture before measuring progress. This still uses
    # the Ingest HTTP contract; Master never opens ingest-owned SQLite.
    capture = capture_ingest_jobs([job_id])
    replay_materialization = materialize_learning_thor_approved_replays(
        job_id,
        actor=actor,
    )
    prediction_materialization = (
        materialize_learning_thor_approved_predictions(
            job_id,
            actor=actor,
        )
    )
    project_state_materialization = (
        materialize_learning_thor_approved_project_states(
            job_id,
            actor=actor,
        )
    )
    project_state_pending = [
        item
        for item in PROJECT_REGISTRY.list_ingest_candidates_for_job(
            job_id,
            status="pending",
            limit=10000,
        )
        if isinstance(item.get("payload"), dict)
        and item["payload"].get("schema")
        == LEARNING_THOR_PROJECT_STATE_CANDIDATE_SCHEMA
    ]
    refreshed_status, refreshed_payload = _json_get(
        ingest_base
        + "/api/ingest/jobs/"
        + urllib.parse.quote(job_id, safe=""),
        timeout=12.0,
    )
    refreshed_job = (
        refreshed_payload.get("job")
        if refreshed_status == 200 and isinstance(refreshed_payload, dict)
        else None
    )
    if isinstance(refreshed_job, dict):
        job = refreshed_job

    artifacts = [
        item for item in (job.get("artifacts") or [])
        if isinstance(item, dict) and str(item.get("id") or "").strip()
    ]
    artifact_ids = [str(item.get("id") or "").strip() for item in artifacts]
    projectable_ids = []
    review_ids = []
    retired_ids = []
    workflow_counts: dict[str, int] = {}
    for artifact in artifacts:
        artifact_id = str(artifact.get("id") or "").strip()
        status = str(artifact.get("status") or "").strip().upper()
        disposition = str(artifact.get("disposition") or "").strip().upper()
        if status == "APPROVED" or (
            status == "STAGED" and disposition == "AUTO_STAGE"
        ):
            projectable_ids.append(artifact_id)
        if status == "STAGED" and disposition == "REVIEW_REQUIRED":
            review_ids.append(artifact_id)
        if status in {"REJECTED", "SUPERSEDED"}:
            retired_ids.append(artifact_id)
        workflow = (
            artifact.get("workflow")
            if isinstance(artifact.get("workflow"), dict)
            else {}
        )
        work_state = str(workflow.get("work_state") or "").strip().lower()
        if work_state:
            workflow_counts[work_state] = workflow_counts.get(work_state, 0) + 1

    coverage = INGEST_PROJECTION_STORE.coverage(projectable_ids)
    artifact_set = set(artifact_ids)

    mentions = [
        item
        for item in IDENTITY_STORE.list_mentions(limit=10000)
        if str(item.get("source_kind") or "") == "ingest_artifact"
        and str(item.get("source_ref") or "") in artifact_set
    ]
    unresolved_rows = [
        item
        for item in mentions
        if str(item.get("status") or "").strip().lower() == "unresolved"
    ]
    reconcile_binding = (
        MIGRATION_STORE.learning_thor_project_binding_for_job(job_id)
        or {}
    )
    scoped_labels = (
        reconcile_binding.get("source_label_bindings")
        if isinstance(reconcile_binding.get("source_label_bindings"), dict)
        else {}
    )
    scoped_normalized_labels = set()
    for label in scoped_labels:
        try:
            normalized = str(
                IDENTITY_STORE.resolve_reference(label).get("normalized")
                or ""
            ).strip()
        except Exception:
            normalized = ""
        if normalized:
            scoped_normalized_labels.add(normalized)
    project_scoped_identity_resolved = sum(
        1
        for item in unresolved_rows
        if str(item.get("normalized_text") or "").strip()
        in scoped_normalized_labels
    )
    unresolved_mentions = max(
        0,
        len(unresolved_rows) - project_scoped_identity_resolved,
    )

    source_ids: set[str] = set()
    learning_pending = 0
    training_waiting = 0
    training_pending = 0
    if artifact_ids:
        with LEARNING_STORE.connect() as c:
            for offset in range(0, len(artifact_ids), 400):
                chunk = artifact_ids[offset:offset + 400]
                placeholders = ",".join("?" for _ in chunk)
                rows = c.execute(
                    f"""
                    SELECT source_id FROM sources
                    WHERE source_kind='ingest_artifact'
                      AND source_ref IN ({placeholders})
                    """,
                    chunk,
                ).fetchall()
                source_ids.update(str(row["source_id"]) for row in rows)
            if source_ids:
                refs = sorted(source_ids)
                for offset in range(0, len(refs), 400):
                    chunk = refs[offset:offset + 400]
                    placeholders = ",".join("?" for _ in chunk)
                    learning_pending += int(
                        c.execute(
                            f"""
                            SELECT COUNT(*) FROM observations
                            WHERE source_id IN ({placeholders})
                              AND review_state='pending'
                            """,
                            chunk,
                        ).fetchone()[0]
                    )
                    training_waiting += int(
                        c.execute(
                            f"""
                            SELECT COUNT(*) FROM training_candidates t
                            JOIN observations o
                              ON o.observation_id=t.observation_id
                            WHERE o.source_id IN ({placeholders})
                              AND t.status='waiting_learning_review'
                            """,
                            chunk,
                        ).fetchone()[0]
                    )
                    training_pending += int(
                        c.execute(
                            f"""
                            SELECT COUNT(*) FROM training_candidates t
                            JOIN observations o
                              ON o.observation_id=t.observation_id
                            WHERE o.source_id IN ({placeholders})
                              AND t.status='pending'
                            """,
                            chunk,
                        ).fetchone()[0]
                    )

    system_review = 0
    system_failed = 0
    if artifact_ids:
        with INGEST_PROJECTION_STORE.connect() as c:
            for offset in range(0, len(artifact_ids), 400):
                chunk = artifact_ids[offset:offset + 400]
                placeholders = ",".join("?" for _ in chunk)
                rows = c.execute(
                    f"""
                    SELECT status,COUNT(*) AS n
                    FROM ingest_projections
                    WHERE artifact_id IN ({placeholders})
                      AND destination='system_registry'
                    GROUP BY status
                    """,
                    chunk,
                ).fetchall()
                for row in rows:
                    status = str(row["status"] or "")
                    count = int(row["n"] or 0)
                    if status in {
                        "candidate_ready_for_owner_review",
                        "pending_content_analysis",
                    }:
                        system_review += count
                    elif status in {"analysis_failed", "failed", "blocked"}:
                        system_failed += count

    native_candidate_pending_by_domain = {}
    for domain, store in _NATIVE_DOMAIN_CANDIDATE_STORES.items():
        native_candidate_pending_by_domain[domain] = (
            ingest_candidate_counts_for_artifacts(
                store.connect,
                artifact_ids,
            )["pending"]
            if artifact_ids
            else 0
        )
    native_candidate_pending = sum(native_candidate_pending_by_domain.values())

    project = (
        (plan.get("bundle") or {}).get("project")
        if isinstance(plan.get("bundle"), dict)
        and isinstance((plan.get("bundle") or {}).get("project"), dict)
        else {}
    )
    project_summary = (
        project.get("summary")
        if isinstance(project.get("summary"), dict)
        else {}
    )
    try:
        project_registry_record = PROJECT_REGISTRY.get_project(
            str(project.get("project_id") or "learning-thor")
        )
    except KeyError:
        project_registry_record = {}
    boot_profiles = [
        item
        for item in (project_registry_record.get("boot_profiles") or [])
        if isinstance(item, dict)
    ]
    ready_boot_profiles = [
        item for item in boot_profiles
        if str(item.get("status") or "").strip().lower() == "ready"
    ]
    incomplete_boot_profiles = [
        item for item in boot_profiles
        if str(item.get("status") or "").strip().lower()
        in {"incomplete", "blocked"}
    ]
    project_gaps = [
        item for item in (project.get("gaps") or [])
        if isinstance(item, dict)
    ]
    relation_target = next(
        (
            item
            for item in (plan.get("targets") or [])
            if item.get("target_kind") == "relational_project"
        ),
        None,
    )
    relation_id = (
        str(relation_target.get("target_ref") or "").strip()
        if isinstance(relation_target, dict)
        else ""
    )
    component_binding_count = sum(
        1
        for item in (plan.get("targets") or [])
        if item.get("target_kind") == "project_component_binding"
    )
    expected_component_bindings = int(
        project_summary.get("components") or 0
    )
    runtime_runs = [
        item
        for item in (plan.get("targets") or [])
        if item.get("target_kind") == "relational_runtime_run"
    ]
    runtime_completion = _learning_thor_runtime_completion(
        runtime_runs, plan_id=plan_id, relation_id=relation_id,
    )
    passing_runtime_runs = runtime_completion["passing_runs"]
    latest_runtime_run = runtime_completion["latest_run"]
    latest_runtime_status = runtime_completion["latest_status"]
    runtime_passed = runtime_completion["state"] == "PASS"
    runtime_failed = runtime_completion["state"] == "FAILED"
    runtime_pending = bool(runtime_runs) and runtime_completion["state"] == "PENDING"

    blockers = []
    if not artifacts:
        blockers.append("ingest_job_has_no_artifacts")
    if not capture.get("ok"):
        blockers.append("native_capture_errors")
    if int(coverage.get("missing") or 0):
        blockers.append("projectable_artifacts_missing_native_projection")
    if int(coverage.get("core_incomplete") or 0):
        blockers.append("projectable_artifacts_incomplete_native_projection")
    if coverage.get("core_failures"):
        blockers.append("failed_core_projection")
    if workflow_counts.get("blocked", 0):
        blockers.append("blocked_ingest_workflow")
    if workflow_counts.get("dead_letter", 0):
        blockers.append("dead_letter_ingest_workflow")
    if system_failed:
        blockers.append("failed_system_candidate_analysis")
    if project_gaps:
        blockers.append("project_runtime_source_gaps")
    if incomplete_boot_profiles and not ready_boot_profiles:
        blockers.append("boot_manifest_native_profile_incomplete")
    if (
        relation_id
        and expected_component_bindings
        and component_binding_count < expected_component_bindings
    ):
        blockers.append("project_component_bindings_incomplete")

    attention = []
    if workflow_counts.get("active", 0) or workflow_counts.get("processing", 0):
        attention.append("ingest_processing")
    if workflow_counts.get("review", 0) or review_ids:
        attention.append("ingest_owner_review")
    if learning_pending:
        attention.append("learning_review")
    if training_waiting or training_pending:
        attention.append("training_curation")
    if unresolved_mentions:
        attention.append("identity_resolution")
    if system_review:
        attention.append("system_candidate_review")
    if native_candidate_pending:
        attention.append("native_domain_review")
    if int(replay_materialization.get("waiting") or 0):
        attention.append("relational_replay_materialization")
    if int(replay_materialization.get("failed") or 0):
        blockers.append("relational_replay_materialization_failed")
    if int(prediction_materialization.get("waiting") or 0):
        attention.append("prediction_register_materialization")
    if int(prediction_materialization.get("failed") or 0):
        blockers.append("prediction_register_materialization_failed")
    if project_state_pending:
        attention.append("project_state_review")
    if int(project_state_materialization.get("waiting") or 0):
        attention.append("project_state_materialization")
    if int(project_state_materialization.get("failed") or 0):
        blockers.append("project_state_materialization_failed")
    if not relation_id:
        attention.append("project_identity_binding")
    if runtime_failed:
        blockers.append("native_runtime_bootstrap_failed")
    elif runtime_completion["state"] == "UNVERIFIED":
        blockers.append("native_runtime_bootstrap_readback_unverified")
    elif not runtime_passed:
        attention.append(
            "native_runtime_bootstrap_pending"
            if runtime_pending
            else "native_runtime_bootstrap"
        )

    expected_artifacts = int(
        ((plan.get("summary") or {}).get("artifacts") or 0)
    )
    if expected_artifacts and len(artifacts) < expected_artifacts:
        blockers.append("ingest_artifact_inventory_incomplete")

    complete = not blockers and not attention
    if blockers:
        migration_status = "BLOCKED"
    elif attention:
        migration_status = "OWNER_REVIEW"
    elif complete:
        migration_status = "COMPLETE"
    else:
        migration_status = "PROCESSING"

    phases = {
        "source_verify": {
            "status": "complete",
            "detail": "approved bundle hash remains the migration source contract",
        },
        "trusted_ingest": {
            "status": "blocked"
            if "ingest_job_has_no_artifacts" in blockers
            else "complete"
            if artifacts
            else "processing",
            "artifacts_observed": len(artifacts),
            "artifacts_expected": expected_artifacts,
        },
        "native_projection": {
            "status": "blocked"
            if any(
                item in blockers
                for item in (
                    "native_capture_errors",
                    "projectable_artifacts_missing_native_projection",
                    "projectable_artifacts_incomplete_native_projection",
                    "failed_core_projection",
                )
            )
            else "complete"
            if coverage.get("ok")
            else "processing",
            "coverage": {
                key: coverage.get(key)
                for key in (
                    "artifacts_requested",
                    "evidence_present",
                    "core_complete",
                    "retired",
                    "core_incomplete",
                    "missing",
                )
            },
        },
        "identity_resolution": {
            "status": "review" if unresolved_mentions else "complete",
            "mentions": len(mentions),
            "unresolved": unresolved_mentions,
            "project_scoped_resolved": project_scoped_identity_resolved,
            "global_aliases_created_by_migration": False,
        },
        "system_candidate_review": {
            "status": "blocked"
            if system_failed
            else "review"
            if system_review
            else "complete",
            "pending_review": system_review,
            "failed": system_failed,
        },
        "project_runtime_bindings": {
            "status": "blocked"
            if (
                project_gaps
                or (
                    relation_id
                    and expected_component_bindings
                    and component_binding_count < expected_component_bindings
                )
                or int(project_state_materialization.get("failed") or 0)
            )
            else "review"
            if (
                not relation_id
                or project_state_pending
                or int(project_state_materialization.get("waiting") or 0)
            )
            else "complete",
            "project_id": project.get("project_id") or "learning-thor",
            "relation_id": relation_id or None,
            "components": expected_component_bindings,
            "component_bindings": component_binding_count,
            "source_gaps": project_gaps,
            "owner_explicit_identity_binding_required": not bool(relation_id),
            "prediction_register_materialization": {
                "attempted": int(
                    prediction_materialization.get("attempted") or 0
                ),
                "materialized": int(
                    prediction_materialization.get("materialized") or 0
                ),
                "prediction_count": int(
                    prediction_materialization.get("prediction_count") or 0
                ),
                "waiting": int(
                    prediction_materialization.get("waiting") or 0
                ),
                "failed": int(
                    prediction_materialization.get("failed") or 0
                ),
                "by_status": (
                    prediction_materialization.get("by_status") or {}
                ),
            },
            "project_state_review_pending": len(project_state_pending),
            "project_state_materialization": {
                "attempted": int(
                    project_state_materialization.get("attempted") or 0
                ),
                "materialized": int(
                    project_state_materialization.get("materialized") or 0
                ),
                "waiting": int(
                    project_state_materialization.get("waiting") or 0
                ),
                "failed": int(
                    project_state_materialization.get("failed") or 0
                ),
            },
            "legacy_runtime_cloned": False,
        },
        "learning_review": {
            "status": "review"
            if (learning_pending or training_waiting or training_pending)
            else "complete",
            "learning_pending": learning_pending,
            "training_waiting": training_waiting,
            "training_pending": training_pending,
        },
        "relational_replay": {
            "status": "waiting"
            if (
                unresolved_mentions
                or learning_pending
                or training_waiting
                or training_pending
            )
            else "complete",
            "owner_review_gated": True,
        },
        "native_runtime_bootstrap": {
            "status": runtime_completion["state"],
            "required": True,
            "passing_run_id": (
                passing_runtime_runs[-1].get("target_ref")
                if passing_runtime_runs
                else None
            ),
            "latest_run_id": (
                latest_runtime_run.get("target_ref")
                if isinstance(latest_runtime_run, dict)
                else None
            ),
            "latest_status": latest_runtime_status,
            "retry_allowed_after_failed_run": runtime_completion["retryable"],
            "readback": runtime_completion["readback"],
        },
        "acceptance_reconcile": {
            "status": "complete" if complete else migration_status.lower(),
            "blockers": blockers,
            "attention": attention,
        },
    }
    report = {
        "ok": not bool(blockers),
        "schema": "MSC-LEARNING-THOR-MIGRATION-RECONCILE-1.0",
        "plan_id": plan_id,
        "job_id": job_id,
        "status": migration_status,
        "blockers": blockers,
        "attention": attention,
        "summary": {
            "artifacts_expected": expected_artifacts,
            "artifacts_observed": len(artifacts),
            "projectable": len(projectable_ids),
            "owner_review": len(review_ids),
            "retired": len(retired_ids),
            "native_core_complete": int(coverage.get("core_complete") or 0),
            "native_core_incomplete": int(coverage.get("core_incomplete") or 0),
            "native_missing": int(coverage.get("missing") or 0),
            "identity_mentions": len(mentions),
            "identity_unresolved": unresolved_mentions,
            "identity_project_scoped_resolved": (
                project_scoped_identity_resolved
            ),
            "identity_global_aliases_created_by_migration": False,
            "learning_sources": len(source_ids),
            "learning_pending": learning_pending,
            "training_waiting": training_waiting,
            "training_pending": training_pending,
            "system_review": system_review,
            "system_failed": system_failed,
            "native_domain_pending": native_candidate_pending,
            "native_domain_pending_by_domain": native_candidate_pending_by_domain,
            "project_components": expected_component_bindings,
            "project_component_bindings": component_binding_count,
            "project_gaps": len(project_gaps),
            "project_relation_id": relation_id or None,
            "project_bootstrap_ready": bool(
                project_summary.get("project_bootstrap_ready")
            ),
            "boot_profiles": len(boot_profiles),
            "ready_boot_profiles": len(ready_boot_profiles),
            "incomplete_boot_profiles": len(incomplete_boot_profiles),
            "native_runtime_runs": len(runtime_runs),
            "native_runtime_state": runtime_completion["state"],
            "native_runtime_latest_status": latest_runtime_status,
            "native_runtime_passed": runtime_passed,
            "native_runtime_run_id": (
                passing_runtime_runs[-1].get("target_ref")
                if passing_runtime_runs
                else None
            ),
            "relational_replay_materialization": {
                "attempted": int(replay_materialization.get("attempted") or 0),
                "materialized": int(
                    replay_materialization.get("materialized") or 0
                ),
                "waiting": int(replay_materialization.get("waiting") or 0),
                "failed": int(replay_materialization.get("failed") or 0),
                "by_status": replay_materialization.get("by_status") or {},
            },
            "project_state_review_pending": len(project_state_pending),
            "project_state_materialization": {
                "attempted": int(
                    project_state_materialization.get("attempted") or 0
                ),
                "materialized": int(
                    project_state_materialization.get("materialized") or 0
                ),
                "waiting": int(
                    project_state_materialization.get("waiting") or 0
                ),
                "failed": int(
                    project_state_materialization.get("failed") or 0
                ),
                "by_status": (
                    project_state_materialization.get("by_status") or {}
                ),
            },
            "workflow": workflow_counts,
        },
        "capture": capture,
        "phases": phases,
        "external_adapter_policy": {
            "required_for_native_completion": False,
        },
    }
    updated = MIGRATION_STORE.record_learning_thor_reconciliation(
        plan_id,
        actor,
        report,
        complete=complete,
    )
    report["plan"] = updated
    return report


def connector_admin_request(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    base = startup_value("MSC_CONNECTOR_INTERNAL_URL", lambda: os.environ.get("MSC_CONNECTOR_INTERNAL_URL", "")).strip().rstrip("/")
    token = startup_value("MSC_CONNECTOR_INTERNAL_TOKEN", lambda: os.environ.get("MSC_CONNECTOR_INTERNAL_TOKEN", ""))
    if not base or not token:
        return 503, {"ok": False, "error": "connector_admin_not_configured"}
    url = base + path
    raw = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=raw,
        method=method,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-MSC-Internal-Token": token,
            "User-Agent": "MSC-Master/connector-admin",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8") or "{}")
            return int(response.status), payload
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8") or "{}")
        except Exception:
            payload = {"ok": False, "error": "connector_admin_http_error", "status": exc.code}
        return int(exc.code), payload
    except Exception as exc:
        return 502, {"ok": False, "error": "connector_admin_unavailable", "detail": str(exc)}


_NATIVE_DOMAIN_CANDIDATE_STORES = {
    "financial": FINANCIAL_STORE,
    "medical": MEDICAL_STORE,
    "calendar": CALENDAR_STORE,
    "relational": RELATIONAL_STORE,
}


def _native_candidate_projection_status(candidate_status: str) -> str:
    return {
        "pending": "candidate_ready_for_owner_review",
        "approved": "candidate_approved",
        "rejected": "candidate_rejected",
        "outdated": "outdated",
    }.get(str(candidate_status or "").strip().lower(), "candidate_unknown")


def _record_native_candidate_projection(
    domain: str,
    candidate: dict,
    *,
    current_fingerprint: str | None = None,
) -> dict:
    artifact_id = str(candidate.get("artifact_id") or "").strip()
    destination = str(domain or "").strip().lower() + "_candidate"
    if not artifact_id or destination == "_candidate":
        raise ValueError("native candidate projection requires domain and artifact_id")

    prior = INGEST_PROJECTION_STORE.artifact_state(artifact_id)
    existing = next(
        (
            item for item in (prior.get("projections") or [])
            if str(item.get("destination") or "") == destination
        ),
        None,
    )
    fingerprint = (
        str(current_fingerprint or "").strip()
        or str((existing or {}).get("fingerprint") or "").strip()
        or (destination + ":" + artifact_id)
    )
    candidate_status = str(candidate.get("status") or "").strip().lower()
    projection_status = _native_candidate_projection_status(candidate_status)
    return INGEST_PROJECTION_STORE.record_projection(
        artifact_id,
        destination,
        projection_status,
        fingerprint=fingerprint,
        detail={
            "candidate_id": candidate.get("candidate_id"),
            "candidate_status": candidate_status,
            "person_id": candidate.get("person_id"),
            "owner_review_required": candidate_status == "pending",
            "authoritative_domain_write_performed": False,
        },
    )


def _record_learning_thor_materialization_projection(
    candidate: dict,
    materialization: dict,
) -> None:
    artifact_id = str(candidate.get("artifact_id") or "").strip()
    if not artifact_id:
        return
    INGEST_PROJECTION_STORE.record_projection(
        artifact_id,
        "learning_thor_relational_materialization",
        str(materialization.get("status") or "failed"),
        fingerprint="learning-thor-materialization:" + artifact_id,
        detail={
            "candidate_id": candidate.get("candidate_id"),
            "relation_id": materialization.get("relation_id"),
            "event_id": materialization.get("event_id"),
            "event_count": int(materialization.get("event_count") or 0),
            "temporal_sample_count": int(
                materialization.get("temporal_sample_count") or 0
            ),
            "runtime_eligible_events": int(
                materialization.get("runtime_eligible_events") or 0
            ),
            "action_observation_count": int(
                materialization.get("action_observation_count") or 0
            ),
            "timeline_source_kind": materialization.get(
                "timeline_source_kind"
            ),
            "timeline_adapter": (
                materialization.get("timeline_adapter") or {}
            ),
            "interaction_adapter": (
                materialization.get("interaction_adapter") or {}
            ),
            "raw_source_adapter": (
                materialization.get("raw_source_adapter") or {}
            ),
            "wall_adapter": (
                materialization.get("wall_adapter") or {}
            ),
            "wall_snapshot_id": materialization.get("snapshot_id"),
            "wall_migration_import_id": materialization.get(
                "migration_wall_import_id"
            ),
            "wall_state_role": materialization.get("state_role"),
            "wall_usable_as_current_seed": bool(
                materialization.get("usable_as_current_seed")
            ),
            "wall_coordinate_count": int(
                materialization.get("coordinate_count") or 0
            ),
            "materialized": bool(materialization.get("materialized")),
            "writes": materialization.get("writes") or {},
            "measurement_cutover": (
                materialization.get("measurement_cutover") or {}
            ),
            "boot_manifest_adapter": (
                materialization.get("boot_manifest_adapter") or {}
            ),
            "current_heads_adapter": (
                materialization.get("current_heads_adapter") or {}
            ),
            "runtime_writeback_adapter": (
                materialization.get("runtime_writeback_adapter") or {}
            ),
            "eod_close_adapter": (
                materialization.get("eod_close_adapter") or {}
            ),
            "reason": materialization.get("reason"),
            "error": materialization.get("error"),
        },
    )


def materialize_learning_thor_approved_replays(
    job_id: str,
    *,
    actor: str = "owner-admin",
) -> dict:
    job_id = str(job_id or "").strip()
    if not job_id:
        return {
            "ok": True,
            "job_id": None,
            "approved_candidates": 0,
            "attempted": 0,
            "materialized": 0,
            "waiting": 0,
            "failed": 0,
            "by_status": {},
            "results": [],
        }
    candidates = RELATIONAL_STORE.list_ingest_candidates_for_job(
        job_id,
        status="approved",
        limit=10000,
    )
    selected = [
        item
        for item in candidates
        if isinstance(item.get("payload"), dict)
        and item["payload"].get("schema")
        == "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0"
    ]
    results = []
    by_status: dict[str, int] = {}
    materialized = 0
    failed = 0
    waiting = 0
    for candidate in selected:
        try:
            result = _materialize_learning_thor_relational_candidate(
                candidate,
                actor=actor,
            )
        except Exception as exc:
            result = {
                "ok": False,
                "schema": "MSC-LEARNING-THOR-RELATIONAL-MATERIALIZATION-1.0",
                "status": "failed",
                "materialized": False,
                "error": str(exc),
            }
        status = str(result.get("status") or "failed")
        by_status[status] = by_status.get(status, 0) + 1
        if result.get("materialized"):
            materialized += 1
        elif status == "failed":
            failed += 1
        elif status != "not_applicable":
            waiting += 1
        _record_learning_thor_materialization_projection(candidate, result)
        if len(results) < 200:
            results.append(
                {
                    "candidate_id": candidate.get("candidate_id"),
                    "artifact_id": candidate.get("artifact_id"),
                    **result,
                }
            )
    return {
        "ok": failed == 0,
        "job_id": job_id,
        "approved_candidates": len(candidates),
        "attempted": len(selected),
        "materialized": materialized,
        "waiting": waiting,
        "failed": failed,
        "by_status": dict(sorted(by_status.items())),
        "results": results,
    }


def _record_learning_thor_project_state_materialization_projection(
    candidate: dict,
    materialization: dict,
) -> None:
    artifact_id = str(candidate.get("artifact_id") or "").strip()
    if not artifact_id:
        return
    INGEST_PROJECTION_STORE.record_projection(
        artifact_id,
        "learning_thor_project_state_materialization",
        str(materialization.get("status") or "failed"),
        fingerprint="learning-thor-project-state-materialization:" + artifact_id,
        detail={
            "candidate_id": candidate.get("candidate_id"),
            "project_id": materialization.get("project_id"),
            "state_id": materialization.get("state_id"),
            "state_kind": materialization.get("state_kind"),
            "effective_date": materialization.get("effective_date"),
            "materialized": bool(materialization.get("materialized")),
            "writes": materialization.get("writes") or {},
            "reason": materialization.get("reason"),
            "error": materialization.get("error"),
        },
    )


def materialize_learning_thor_approved_project_states(
    job_id: str,
    *,
    actor: str = "owner-admin",
) -> dict:
    job_id = str(job_id or "").strip()
    if not job_id:
        return {
            "ok": True,
            "job_id": None,
            "approved_candidates": 0,
            "attempted": 0,
            "materialized": 0,
            "waiting": 0,
            "failed": 0,
            "by_status": {},
            "results": [],
        }
    candidates = PROJECT_REGISTRY.list_ingest_candidates_for_job(
        job_id,
        status="approved",
        limit=10000,
    )
    selected = [
        item
        for item in candidates
        if isinstance(item.get("payload"), dict)
        and item["payload"].get("schema")
        == LEARNING_THOR_PROJECT_STATE_CANDIDATE_SCHEMA
    ]
    results = []
    by_status: dict[str, int] = {}
    materialized = 0
    waiting = 0
    failed = 0
    for candidate in selected:
        try:
            result = materialize_learning_thor_project_state_candidate(
                candidate,
                project_registry=PROJECT_REGISTRY,
                actor=actor,
            )
            boot_manifest = materialize_learning_thor_boot_manifest(
                candidate,
                project_registry=PROJECT_REGISTRY,
                actor=actor,
            )
            result["boot_manifest_adapter"] = boot_manifest
            if (
                boot_manifest.get("status")
                == "materialized_boot_profile_incomplete"
            ):
                result["status"] = "failed"
                result["materialized"] = False
                result["ok"] = False
                result["error"] = (
                    "Learning Thor Boot Manifest is missing required V2.2 "
                    "control-plane declarations: "
                    + ", ".join(
                        boot_manifest.get("missing_legacy_roles") or []
                    )
                )
            current_heads = materialize_learning_thor_current_heads(
                candidate,
                migration_store=MIGRATION_STORE,
                relational_store=RELATIONAL_STORE,
                actor=actor,
            )
            result["current_heads_adapter"] = current_heads
            if str(current_heads.get("status") or "").startswith("waiting_"):
                result["status"] = str(current_heads.get("status"))
                result["materialized"] = False
            elif current_heads.get("ok") is False:
                raise ValueError(
                    current_heads.get("error")
                    or "Learning Thor Current Heads adapter failed"
                )
            runtime_checkpoint = materialize_learning_thor_runtime_checkpoint(
                candidate,
                migration_store=MIGRATION_STORE,
                relational_runtime=RELATIONAL_RUNTIME,
                actor=actor,
            )
            result["runtime_writeback_adapter"] = runtime_checkpoint
            runtime_checkpoint_status = str(
                runtime_checkpoint.get("status") or ""
            )
            if runtime_checkpoint_status.startswith("waiting_"):
                result["status"] = runtime_checkpoint_status
                result["materialized"] = False
            elif (
                runtime_checkpoint_status.startswith("rejected_")
                or runtime_checkpoint.get("ok") is False
            ):
                missing = [
                    str(value)
                    for value in (
                        runtime_checkpoint.get("missing_required") or []
                    )
                    if str(value or "").strip()
                ]
                result["status"] = "failed"
                result["materialized"] = False
                result["ok"] = False
                result["error"] = (
                    runtime_checkpoint.get("reason")
                    or "Learning Thor runtime/writeback state adapter failed"
                )
                if missing:
                    result["error"] += ": " + ", ".join(missing)
            eod_close = materialize_learning_thor_eod_close(
                candidate,
                migration_store=MIGRATION_STORE,
                relational_eod=RELATIONAL_EOD,
                actor=actor,
            )
            result["eod_close_adapter"] = eod_close
            eod_status = str(eod_close.get("status") or "")
            if eod_status.startswith("waiting_"):
                result["status"] = eod_status
                result["materialized"] = False
            elif (
                eod_status.startswith("rejected_")
                or eod_close.get("ok") is False
            ):
                missing = [
                    str(value)
                    for value in (
                        (eod_close.get("missing_required") or [])
                        + (eod_close.get("invalid_required") or [])
                    )
                    if str(value or "").strip()
                ]
                result["status"] = "failed"
                result["materialized"] = False
                result["ok"] = False
                result["error"] = (
                    eod_close.get("reason")
                    or "Learning Thor EOD close adapter failed"
                )
                if missing:
                    result["error"] += ": " + ", ".join(missing)
            cutover = materialize_learning_thor_measurement_cutover(
                candidate,
                migration_store=MIGRATION_STORE,
                relational_store=RELATIONAL_STORE,
                actor=actor,
            )
            result["measurement_cutover"] = cutover
            if (
                cutover.get("status") == "failed"
                or cutover.get("ok") is False
            ):
                raise ValueError(
                    cutover.get("error")
                    or "Learning Thor measurement cutover failed"
                )
            calibration_lineage = (
                materialize_learning_thor_calibration_candidate(
                    candidate,
                    migration_store=MIGRATION_STORE,
                    calibration_registry=RELATIONAL_CALIBRATION,
                    actor=actor,
                )
            )
            result["calibration_adapter"] = calibration_lineage
            r6_overlays = (
                materialize_learning_thor_r6_calibration_overlays(
                    candidate,
                    migration_store=MIGRATION_STORE,
                    calibration_overlay=RELATIONAL_OVERLAY,
                    actor=actor,
                )
            )
            result["r6_calibration_overlays"] = r6_overlays
            for calibration_result in (
                calibration_lineage,
                r6_overlays,
            ):
                calibration_status = str(
                    calibration_result.get("status") or ""
                )
                if calibration_status.startswith("waiting_"):
                    result["status"] = calibration_status
                    result["materialized"] = False
                elif calibration_result.get("ok") is False:
                    raise ValueError(
                        calibration_result.get("error")
                        or calibration_result.get("reason")
                        or "Learning Thor calibration adapter failed"
                    )
        except Exception as exc:
            result = {
                "ok": False,
                "schema": "MSC-LEARNING-THOR-PROJECT-STATE-MATERIALIZATION-1.0",
                "status": "failed",
                "materialized": False,
                "error": str(exc),
            }
        status = str(result.get("status") or "failed")
        by_status[status] = by_status.get(status, 0) + 1
        if result.get("materialized"):
            materialized += 1
        elif status == "failed":
            failed += 1
        elif status != "not_applicable":
            waiting += 1
        _record_learning_thor_project_state_materialization_projection(
            candidate,
            result,
        )
        if len(results) < 200:
            results.append(
                {
                    "candidate_id": candidate.get("candidate_id"),
                    "artifact_id": candidate.get("artifact_id"),
                    **result,
                }
            )
    return {
        "ok": failed == 0,
        "job_id": job_id,
        "approved_candidates": len(candidates),
        "attempted": len(selected),
        "materialized": materialized,
        "waiting": waiting,
        "failed": failed,
        "by_status": dict(sorted(by_status.items())),
        "results": results,
    }


def _review_project_ingest_candidate(
    candidate_id: str,
    action: str,
    *,
    reviewer: str,
    note: str = "",
) -> dict:
    normalized_action = {
        "approve": "approved",
        "approved": "approved",
        "reject": "rejected",
        "rejected": "rejected",
        "outdate": "outdated",
        "outdated": "outdated",
    }.get(str(action or "").strip().lower())
    if normalized_action is None:
        raise ValueError("unsupported project candidate review action")
    candidate = PROJECT_REGISTRY.review_ingest_candidate(
        candidate_id,
        normalized_action,
        reviewer=reviewer,
        note=note,
    )
    artifact_id = str(candidate.get("artifact_id") or "").strip()
    if artifact_id:
        INGEST_PROJECTION_STORE.record_projection(
            artifact_id,
            "learning_thor_project_state",
            _native_candidate_projection_status(normalized_action),
            fingerprint="learning-thor-project-state:" + artifact_id,
            detail={
                "candidate_id": candidate.get("candidate_id"),
                "candidate_status": normalized_action,
                "owner_review_required": normalized_action == "pending",
                "frozen_historical_reference_only": True,
                "authoritative_live_state_write_performed": False,
            },
        )
    if (
        normalized_action == "approved"
        and isinstance(candidate.get("payload"), dict)
        and candidate["payload"].get("schema")
        == LEARNING_THOR_PROJECT_STATE_CANDIDATE_SCHEMA
    ):
        try:
            materialization = materialize_learning_thor_project_state_candidate(
                candidate,
                project_registry=PROJECT_REGISTRY,
                actor=reviewer,
            )
            cutover = materialize_learning_thor_measurement_cutover(
                candidate,
                migration_store=MIGRATION_STORE,
                relational_store=RELATIONAL_STORE,
                actor=reviewer,
            )
            materialization["measurement_cutover"] = cutover
            materialization["calibration_adapter"] = (
                materialize_learning_thor_calibration_candidate(
                    candidate,
                    migration_store=MIGRATION_STORE,
                    calibration_registry=RELATIONAL_CALIBRATION,
                    actor=reviewer,
                )
            )
            materialization["r6_calibration_overlays"] = (
                materialize_learning_thor_r6_calibration_overlays(
                    candidate,
                    migration_store=MIGRATION_STORE,
                    calibration_overlay=RELATIONAL_OVERLAY,
                    actor=reviewer,
                )
            )
        except Exception as exc:
            materialization = {
                "ok": False,
                "schema": "MSC-LEARNING-THOR-PROJECT-STATE-MATERIALIZATION-1.0",
                "status": "failed",
                "materialized": False,
                "error": str(exc),
            }
        candidate["materialization"] = materialization
        _record_learning_thor_project_state_materialization_projection(
            candidate,
            materialization,
        )
    return candidate


def _record_learning_thor_prediction_materialization_projection(
    candidate: dict,
    materialization: dict,
) -> None:
    artifact_id = str(candidate.get("artifact_id") or "").strip()
    if not artifact_id:
        return
    INGEST_PROJECTION_STORE.record_projection(
        artifact_id,
        "learning_thor_prediction_materialization",
        str(materialization.get("status") or "failed"),
        fingerprint="learning-thor-prediction-materialization:" + artifact_id,
        detail={
            "candidate_id": candidate.get("candidate_id"),
            "relation_id": materialization.get("relation_id"),
            "prediction_count": materialization.get("prediction_count"),
            "materialized": bool(materialization.get("materialized")),
            "writes": materialization.get("writes") or {},
            "error": materialization.get("error"),
        },
    )


def materialize_learning_thor_approved_predictions(
    job_id: str,
    *,
    actor: str = "owner-admin",
) -> dict:
    job_id = str(job_id or "").strip()
    if not job_id:
        return {
            "ok": True,
            "job_id": None,
            "approved_candidates": 0,
            "attempted": 0,
            "materialized": 0,
            "waiting": 0,
            "failed": 0,
            "prediction_count": 0,
            "by_status": {},
            "results": [],
        }
    candidates = RELATIONAL_STORE.list_ingest_candidates_for_job(
        job_id,
        status="approved",
        limit=10000,
    )
    selected = [
        item
        for item in candidates
        if isinstance(item.get("payload"), dict)
        and item["payload"].get("schema")
        == LEARNING_THOR_PREDICTION_CANDIDATE_SCHEMA
    ]
    results = []
    by_status: dict[str, int] = {}
    materialized = 0
    waiting = 0
    failed = 0
    prediction_count = 0
    for candidate in selected:
        try:
            result = materialize_learning_thor_predictions(
                candidate,
                migration_store=MIGRATION_STORE,
                prediction_register=RELATIONAL_CAP191_PREDICTIONS,
                actor=actor,
            )
        except Exception as exc:
            result = {
                "ok": False,
                "schema": "MSC-LT-PREDICTION-MATERIALIZATION-1.0",
                "status": "failed",
                "materialized": False,
                "error": str(exc),
            }
        status = str(result.get("status") or "failed")
        by_status[status] = by_status.get(status, 0) + 1
        if result.get("materialized"):
            materialized += 1
            prediction_count += int(result.get("prediction_count") or 0)
        elif status == "failed":
            failed += 1
        elif status != "not_applicable":
            waiting += 1
        _record_learning_thor_prediction_materialization_projection(
            candidate,
            result,
        )
        if len(results) < 200:
            results.append(
                {
                    "candidate_id": candidate.get("candidate_id"),
                    "artifact_id": candidate.get("artifact_id"),
                    **result,
                }
            )
    return {
        "ok": failed == 0,
        "job_id": job_id,
        "approved_candidates": len(candidates),
        "attempted": len(selected),
        "materialized": materialized,
        "waiting": waiting,
        "failed": failed,
        "prediction_count": prediction_count,
        "by_status": dict(sorted(by_status.items())),
        "results": results,
    }


def _materialize_learning_thor_relational_candidate(
    candidate: dict,
    *,
    actor: str,
) -> dict:
    payload = (
        candidate.get("payload")
        if isinstance(candidate.get("payload"), dict)
        else {}
    )
    timeline = (
        payload.get("timeline_candidate")
        if isinstance(payload.get("timeline_candidate"), dict)
        else None
    )
    interaction = (
        payload.get("interaction_candidate")
        if isinstance(payload.get("interaction_candidate"), dict)
        else None
    )
    wall = (
        payload.get("wall_candidate")
        if isinstance(payload.get("wall_candidate"), dict)
        else None
    )
    boundary = (
        payload.get("boundary_gate_candidate")
        if isinstance(payload.get("boundary_gate_candidate"), dict)
        else None
    )
    boundary_registry = (
        payload.get("boundary_registry_candidate")
        if isinstance(payload.get("boundary_registry_candidate"), dict)
        else None
    )
    facets: dict[str, dict] = {}
    artifact_class = str(
        payload.get("artifact_class") or ""
    ).strip().upper()
    if artifact_class in {
        "RAW_SCREENSHOT",
        "RAW_SCREENSHOT_CURRENT_RECOVERED",
        "RAW_SCREENSHOT_HISTORICAL_RECOVERED",
    }:
        facets["raw_source_adapter"] = (
            materialize_learning_thor_replay_candidate(
                candidate,
                migration_store=MIGRATION_STORE,
                relational_store=RELATIONAL_STORE,
                actor=actor,
            )
        )
    if (
        isinstance(timeline, dict)
        and timeline.get("schema") == "MSC-LT-TIMELINE-CANDIDATE-1.0"
    ):
        facets["timeline_adapter"] = (
            materialize_learning_thor_timeline_candidate(
                candidate,
                migration_store=MIGRATION_STORE,
                relational_store=RELATIONAL_STORE,
                relational_runtime=RELATIONAL_RUNTIME,
                actor=actor,
            )
        )
    if (
        isinstance(interaction, dict)
        and interaction.get("schema") == "MSC-LT-INTERACTION-CANDIDATE-1.0"
    ):
        facets["interaction_adapter"] = (
            materialize_learning_thor_interaction_candidate(
                candidate,
                migration_store=MIGRATION_STORE,
                relational_store=RELATIONAL_STORE,
                actor=actor,
            )
        )
    if (
        isinstance(wall, dict)
        and wall.get("schema") == "MSC-LT-WALL-SNAPSHOT-CANDIDATE-1.0"
    ):
        facets["wall_adapter"] = (
            materialize_learning_thor_wall_candidate(
                candidate,
                migration_store=MIGRATION_STORE,
                relational_store=RELATIONAL_STORE,
                actor=actor,
            )
        )
    if (
        (
            isinstance(boundary, dict)
            and boundary.get("schema")
            == "MSC-LT-BOUNDARY-GATE-CANDIDATE-1.0"
        )
        or (
            isinstance(boundary_registry, dict)
            and boundary_registry.get("schema")
            == "MSC-LT-BOUNDARY-REGISTRY-CANDIDATE-1.0"
        )
    ):
        facets["boundary_consent_adapter"] = (
            materialize_learning_thor_boundary_candidate(
                candidate,
                migration_store=MIGRATION_STORE,
                relational_store=RELATIONAL_STORE,
                actor=actor,
            )
        )
    if not facets:
        return materialize_learning_thor_replay_candidate(
            candidate,
            migration_store=MIGRATION_STORE,
            relational_store=RELATIONAL_STORE,
            actor=actor,
        )
    if len(facets) == 1:
        return next(iter(facets.values()))

    values = list(facets.values())
    failures = [
        item
        for item in values
        if item.get("ok") is False
        or str(item.get("status") or "").startswith("rejected_")
        or str(item.get("status") or "") == "failed"
    ]
    waiting = [
        item
        for item in values
        if str(item.get("status") or "").startswith("waiting_")
    ]
    materialized = any(bool(item.get("materialized")) for item in values)
    writes: dict[str, bool] = {}
    for item in values:
        for key, value in (item.get("writes") or {}).items():
            writes[str(key)] = bool(writes.get(str(key))) or bool(value)
    relation_id = next(
        (
            item.get("relation_id")
            for item in values
            if item.get("relation_id")
        ),
        None,
    )
    if failures:
        status = "failed"
    elif waiting and not materialized:
        status = "waiting_relational_facets"
    else:
        status = "materialized_relational_facets"
    return {
        "ok": not failures,
        "schema": "MSC-LEARNING-THOR-RELATIONAL-FACETS-1.0",
        "status": status,
        "materialized": materialized and not failures,
        "relation_id": relation_id,
        "event_count": sum(
            int(item.get("event_count") or 0) for item in values
        ),
        "temporal_sample_count": sum(
            int(item.get("temporal_sample_count") or 0)
            for item in values
        ),
        "action_observation_count": sum(
            int(item.get("action_observation_count") or 0)
            for item in values
        ),
        "runtime_eligible_events": sum(
            int(item.get("runtime_eligible_events") or 0)
            for item in values
        ),
        "writes": writes,
        **facets,
        "error": (
            "; ".join(
                str(item.get("error") or item.get("reason") or "")
                for item in failures
                if str(item.get("error") or item.get("reason") or "").strip()
            )
            or None
        ),
    }


def _review_native_domain_ingest_candidate(
    domain: str,
    candidate_id: str,
    action: str,
    *,
    reviewer: str,
    note: str = "",
) -> dict:
    domain = str(domain or "").strip().lower()
    store = _NATIVE_DOMAIN_CANDIDATE_STORES.get(domain)
    if store is None:
        raise ValueError("unsupported native ingest candidate domain")
    normalized_action = {
        "approve": "approved",
        "approved": "approved",
        "reject": "rejected",
        "rejected": "rejected",
        "outdate": "outdated",
        "outdated": "outdated",
    }.get(str(action or "").strip().lower())
    if normalized_action is None:
        raise ValueError("unsupported ingest candidate review action")
    candidate = store.review_ingest_candidate(
        candidate_id,
        normalized_action,
        reviewer=reviewer,
        note=note,
    )
    _record_native_candidate_projection(
        domain,
        candidate,
    )
    if (
        domain == "relational"
        and normalized_action == "approved"
        and isinstance(candidate.get("payload"), dict)
        and candidate["payload"].get("schema")
        == "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0"
    ):
        try:
            materialization = _materialize_learning_thor_relational_candidate(
                candidate,
                actor=reviewer,
            )
        except Exception as exc:
            materialization = {
                "ok": False,
                "schema": "MSC-LEARNING-THOR-RELATIONAL-MATERIALIZATION-1.0",
                "status": "failed",
                "materialized": False,
                "error": str(exc),
            }
        candidate["materialization"] = materialization
        _record_learning_thor_materialization_projection(
            candidate,
            materialization,
        )
    elif (
        domain == "relational"
        and normalized_action == "approved"
        and isinstance(candidate.get("payload"), dict)
        and candidate["payload"].get("schema")
        == LEARNING_THOR_PREDICTION_CANDIDATE_SCHEMA
    ):
        try:
            materialization = materialize_learning_thor_predictions(
                candidate,
                migration_store=MIGRATION_STORE,
                prediction_register=RELATIONAL_PREDICTIONS,
                actor=reviewer,
            )
        except Exception as exc:
            materialization = {
                "ok": False,
                "schema": "MSC-LT-PREDICTION-MATERIALIZATION-1.0",
                "status": "failed",
                "materialized": False,
                "error": str(exc),
            }
        candidate["materialization"] = materialization
        _record_learning_thor_prediction_materialization_projection(
            candidate,
            materialization,
        )
    return candidate


def _project_native_domain_candidate(
    job: dict,
    artifact: dict,
    *,
    canonical_primary_person_id: str | None,
    canonical_person_ids: list[str],
    identity_mentions: list[dict],
    content_analysis: dict,
    projection_fingerprint: str,
) -> dict | None:
    """Project classified artifacts into native node candidate queues only."""
    domain = str(artifact.get("domain") or "").strip().lower()
    artifact_id = str(artifact.get("id") or "").strip()
    ingest_status = str(artifact.get("status") or "").upper()

    # Rerouting must retire any candidate left behind in a previous native
    # domain. Otherwise an owner edit can leave the same artifact pending in
    # two nodes at once.
    for candidate_domain, candidate_store in _NATIVE_DOMAIN_CANDIDATE_STORES.items():
        if candidate_domain == domain and ingest_status not in {"REJECTED", "SUPERSEDED"}:
            continue
        retired = candidate_store.retire_ingest_candidate(
            artifact_id,
            (
                "rejected"
                if ingest_status == "REJECTED"
                else "superseded"
                if ingest_status == "SUPERSEDED"
                else "rerouted"
            ),
            reviewer="ingest",
            note=(
                "source artifact rejected"
                if ingest_status == "REJECTED"
                else "source artifact superseded"
                if ingest_status == "SUPERSEDED"
                else f"artifact rerouted to {domain or 'non-native domain'}"
            ),
        )
        if isinstance(retired, dict):
            INGEST_PROJECTION_STORE.record_projection(
                artifact_id,
                candidate_domain + "_candidate",
                (
                    "rejected"
                    if ingest_status == "REJECTED"
                    else "superseded"
                    if ingest_status == "SUPERSEDED"
                    else "outdated"
                ),
                fingerprint=(
                    projection_fingerprint
                    or (candidate_domain + "_candidate:" + artifact_id)
                ),
                detail={
                    "candidate_id": retired.get("candidate_id"),
                    "rerouted_to_domain": domain or None,
                    "authoritative_domain_write_performed": False,
                },
            )

    store = _NATIVE_DOMAIN_CANDIDATE_STORES.get(domain)
    if store is None:
        return None

    destination = domain + "_candidate"
    if ingest_status in {"REJECTED", "SUPERSEDED"}:
        candidate = store.retire_ingest_candidate(
            artifact_id,
            "rejected" if ingest_status == "REJECTED" else "superseded",
            reviewer="ingest",
            note=(
                "source artifact rejected"
                if ingest_status == "REJECTED"
                else "source artifact superseded"
            ),
        )
        INGEST_PROJECTION_STORE.record_projection(
            artifact_id,
            destination,
            "rejected" if ingest_status == "REJECTED" else "superseded",
            fingerprint=projection_fingerprint or (destination + ":" + artifact_id),
            detail={
                "candidate_id": (
                    candidate.get("candidate_id")
                    if isinstance(candidate, dict)
                    else None
                ),
                "authoritative_domain_write_performed": False,
            },
        )
        return candidate

    payload = {
        "schema": "MSC-NATIVE-INGEST-DOMAIN-CANDIDATE-1.0",
        "domain": domain,
        "artifact_type": artifact.get("artifact_type"),
        "media_type": artifact.get("media_type"),
        "disposition": artifact.get("disposition"),
        "proposed_route": artifact.get("proposed_route"),
        "effective_route": artifact.get("effective_route"),
        "canonical_person_ids": canonical_person_ids,
        "identity_mentions": identity_mentions,
        "content_analysis": {
            "status": content_analysis.get("status"),
            "format": content_analysis.get("format"),
            "parser": content_analysis.get("parser"),
            "structure": content_analysis.get("structure") or {},
            "symbols": content_analysis.get("symbols") or {},
            "system_signals": content_analysis.get("system_signals") or [],
            "document_candidate_available": bool(
                isinstance(content_analysis.get("document_candidate"), dict)
                and str(
                    (content_analysis.get("document_candidate") or {}).get("text")
                    or ""
                ).strip()
            ),
        },
        "owner_review_required": True,
        "authoritative_domain_write_performed": False,
    }
    candidate = store.register_ingest_candidate(
        artifact_id=artifact_id,
        job_id=str(job.get("id") or artifact.get("job_id") or "") or None,
        source_name=job.get("source_name"),
        source_project=job.get("source_project"),
        relative_path=str(artifact.get("relative_path") or artifact_id),
        artifact_sha256=str(artifact.get("sha256") or ""),
        person_id=canonical_primary_person_id,
        confidence=float(artifact.get("confidence") or 0.5),
        payload=payload,
    )
    _record_native_candidate_projection(
        domain,
        candidate,
        current_fingerprint=projection_fingerprint or None,
    )
    return candidate



_LEARNING_THOR_PROJECT_CONTROL_KINDS = {
    "LT-GE-BOOT-MANIFEST-1.4": "legacy_boot_manifest",
    "LT-GE-CURRENT-HEADS-1.1": "legacy_current_heads",
    "LT-GE-EOD-CLOSE-1.2": "legacy_eod_close",
    "LT-GE-DAILY-STATE-1.1": "legacy_daily_state",
    "LT-GE-DAILY-STATE-1.2": "legacy_daily_state",
    "LT-GE-RUNTIME-STATE-1.2": "legacy_runtime_state",
    "LT-GE-RUNTIME-STATE-1.3": "legacy_runtime_state",
    "LT-GE-RUNTIME-STATE-1.4": "legacy_runtime_state",
    "LT-GE-WRITEBACK-STATE-1.1": "legacy_writeback_state",
    "LT-GE-WRITEBACK-STATE-1.2": "legacy_writeback_state",
    "LT-GE-WRITEBACK-STATE-1.3": "legacy_writeback_state",
    "LT-GE-WRITEBACK-STATE-1.4": "legacy_writeback_state",
}


def _project_learning_thor_project_state_candidate(
    job: dict,
    artifact: dict,
    *,
    canonical_primary_person_id: str | None,
    content_analysis: dict,
    projection_fingerprint: str,
) -> dict | None:
    if str(job.get("source_project") or "").strip().lower() != "learning thor":
        return None
    metadata = (
        artifact.get("metadata")
        if isinstance(artifact.get("metadata"), dict)
        else {}
    )
    package = (
        metadata.get("package")
        if isinstance(metadata.get("package"), dict)
        else {}
    )
    if not bool(package.get("trusted_package_manifest")):
        return None
    control = (
        content_analysis.get("learning_thor_control_state_candidate")
        if isinstance(
            content_analysis.get("learning_thor_control_state_candidate"),
            dict,
        )
        else None
    )
    calibration_state = (
        content_analysis.get("learning_thor_calibration_state_candidate")
        if isinstance(
            content_analysis.get("learning_thor_calibration_state_candidate"),
            dict,
        )
        else None
    )
    control = control or calibration_state
    if not control:
        return None
    source_schema = str(control.get("schema") or "").strip()
    state_kind = state_kind_for_schema(source_schema)
    if not state_kind:
        return None

    artifact_id = str(artifact.get("id") or "").strip()
    if not artifact_id:
        return None
    ingest_status = str(artifact.get("status") or "").strip().upper()
    if ingest_status in {"REJECTED", "SUPERSEDED"}:
        retired = PROJECT_REGISTRY.retire_ingest_candidate(
            artifact_id,
            "rejected" if ingest_status == "REJECTED" else "superseded",
            reviewer="ingest",
            note=(
                "Learning Thor project-state source rejected"
                if ingest_status == "REJECTED"
                else "Learning Thor project-state source superseded"
            ),
        )
        INGEST_PROJECTION_STORE.record_projection(
            artifact_id,
            "learning_thor_project_state",
            "rejected" if ingest_status == "REJECTED" else "superseded",
            fingerprint=(
                projection_fingerprint
                or ("learning-thor-project-state:" + artifact_id)
            ),
            detail={
                "candidate_id": (
                    retired.get("candidate_id")
                    if isinstance(retired, dict)
                    else None
                ),
                "source_state": (
                    "rejected"
                    if ingest_status == "REJECTED"
                    else "superseded"
                ),
                "authoritative_live_state_write_performed": False,
            },
        )
        return retired

    payload = {
        "schema": LEARNING_THOR_PROJECT_STATE_CANDIDATE_SCHEMA,
        "project_id": "learning-thor",
        "source_schema": source_schema,
        "state_kind": state_kind,
        "event_date_from_path": package.get("event_date_from_path"),
        "artifact_class": package.get("artifact_class"),
        "source_tier": package.get("source_tier"),
        "source_tier_assignment": (
            metadata.get("source_tier_assignment")
            if isinstance(metadata.get("source_tier_assignment"), dict)
            else {}
        ),
        "control_state_status": control.get("status"),
        "truncated": bool(control.get("truncated")),
        "redacted_secret_like_keys": int(
            control.get("redacted_secret_like_keys") or 0
        ),
        "data": control.get("data"),
        "migration_semantics": {
            "owner_review_required": True,
            "frozen_historical_reference_only": True,
            "promoted_to_live_runtime": False,
            "relational_wall_mutated": False,
            "calibration_mutated": False,
            "runtime_heads_mutated": False,
        },
    }
    candidate = PROJECT_REGISTRY.register_ingest_candidate(
        artifact_id=artifact_id,
        job_id=str(job.get("id") or artifact.get("job_id") or "") or None,
        source_name=job.get("source_name"),
        source_project=job.get("source_project"),
        relative_path=str(artifact.get("relative_path") or artifact_id),
        artifact_sha256=str(artifact.get("sha256") or ""),
        person_id=canonical_primary_person_id,
        confidence=float(artifact.get("confidence") or 0.99),
        payload=payload,
    )
    candidate_status = str(candidate.get("status") or "").strip().lower()
    INGEST_PROJECTION_STORE.record_projection(
        artifact_id,
        "learning_thor_project_state",
        _native_candidate_projection_status(candidate_status),
        fingerprint=(
            projection_fingerprint
            or ("learning-thor-project-state:" + artifact_id)
        ),
        detail={
            "candidate_id": candidate.get("candidate_id"),
            "candidate_status": candidate_status,
            "source_schema": source_schema,
            "state_kind": state_kind,
            "owner_review_required": candidate_status == "pending",
            "frozen_historical_reference_only": True,
            "authoritative_live_state_write_performed": False,
        },
    )
    return candidate


_LEARNING_THOR_RELATIONAL_REPLAY_ROLES = {
    "RAW_SCREENSHOT": "source_evidence",
    "RAW_SCREENSHOT_CURRENT_RECOVERED": "recovered_current_source_evidence",
    "RAW_SCREENSHOT_HISTORICAL_RECOVERED": "recovered_historical_source_evidence",
    "CURRENT_TIMELINE": "timeline_replay",
    "CURRENT_WALL_OR_RECALCULATION": "snapshot_or_wall_review",
    "CANONICAL_HISTORICAL_RECONSTRUCTION": "historical_reconstruction_review",
    "CALIBRATION": "calibration_review",
}


def _project_learning_thor_prediction_candidate(
    job: dict,
    artifact: dict,
    *,
    canonical_primary_person_id: str | None,
    content_analysis: dict,
    projection_fingerprint: str,
) -> dict | None:
    if str(job.get("source_project") or "").strip().lower() != "learning thor":
        return None
    metadata = (
        artifact.get("metadata")
        if isinstance(artifact.get("metadata"), dict)
        else {}
    )
    package = (
        metadata.get("package")
        if isinstance(metadata.get("package"), dict)
        else {}
    )
    if not bool(package.get("trusted_package_manifest")):
        return None
    parsed = (
        content_analysis.get("learning_thor_prediction_register_candidate")
        if isinstance(
            content_analysis.get(
                "learning_thor_prediction_register_candidate"
            ),
            dict,
        )
        else None
    )
    if (
        not parsed
        or parsed.get("schema")
        != LEARNING_THOR_PREDICTION_CANDIDATE_SCHEMA
        or int(parsed.get("complete_prediction_count") or 0) <= 0
    ):
        return None

    artifact_id = str(artifact.get("id") or "").strip()
    if not artifact_id:
        return None
    ingest_status = str(artifact.get("status") or "").strip().upper()
    if ingest_status in {"REJECTED", "SUPERSEDED"}:
        candidate = RELATIONAL_STORE.retire_ingest_candidate(
            artifact_id,
            "rejected" if ingest_status == "REJECTED" else "superseded",
            reviewer="ingest",
            note="Learning Thor prediction source retired",
        )
        INGEST_PROJECTION_STORE.record_projection(
            artifact_id,
            "learning_thor_prediction_register",
            "rejected" if ingest_status == "REJECTED" else "superseded",
            fingerprint=(
                projection_fingerprint
                or ("learning-thor-prediction:" + artifact_id)
            ),
            detail={
                "candidate_id": (
                    candidate.get("candidate_id")
                    if isinstance(candidate, dict)
                    else None
                ),
                "prediction_register_write_performed": False,
            },
        )
        return candidate

    payload = {
        "schema": LEARNING_THOR_PREDICTION_CANDIDATE_SCHEMA,
        "project_id": "learning-thor",
        "prediction_register": parsed,
        "artifact_class": package.get("artifact_class"),
        "event_date_from_path": package.get("event_date_from_path"),
        "source_tier": package.get("source_tier"),
        "source_tier_assignment": (
            metadata.get("source_tier_assignment")
            if isinstance(metadata.get("source_tier_assignment"), dict)
            else {}
        ),
        "migration_semantics": {
            "owner_review_required": True,
            "naturalistic_only": True,
            "model_output_is_observation": False,
            "prediction_output_moves_formal_state": False,
            "manufactured_behavior_allowed": False,
            "wall_state_mutated": False,
            "gate_state_mutated": False,
        },
    }
    candidate = RELATIONAL_STORE.register_ingest_candidate(
        artifact_id=artifact_id,
        job_id=str(job.get("id") or artifact.get("job_id") or "") or None,
        source_name=job.get("source_name"),
        source_project=job.get("source_project"),
        relative_path=str(artifact.get("relative_path") or artifact_id),
        artifact_sha256=str(artifact.get("sha256") or ""),
        person_id=canonical_primary_person_id,
        confidence=0.99,
        payload=payload,
    )
    _record_native_candidate_projection(
        "relational",
        candidate,
        current_fingerprint=projection_fingerprint or None,
    )
    candidate_status = str(candidate.get("status") or "").strip().lower()
    INGEST_PROJECTION_STORE.record_projection(
        artifact_id,
        "learning_thor_prediction_register",
        _native_candidate_projection_status(candidate_status),
        fingerprint=(
            projection_fingerprint
            or ("learning-thor-prediction:" + artifact_id)
        ),
        detail={
            "candidate_id": candidate.get("candidate_id"),
            "candidate_status": candidate_status,
            "complete_prediction_count": int(
                parsed.get("complete_prediction_count") or 0
            ),
            "incomplete_prediction_count": int(
                parsed.get("incomplete_prediction_count") or 0
            ),
            "owner_review_required": candidate_status == "pending",
            "prediction_register_write_performed": False,
        },
    )
    return candidate


def _project_learning_thor_relational_replay_candidate(
    job: dict,
    artifact: dict,
    *,
    canonical_primary_person_id: str | None,
    canonical_person_ids: list[str],
    identity_mentions: list[dict],
    content_analysis: dict,
    projection_fingerprint: str,
) -> dict | None:
    """Cross-project LT relational material without changing its primary route."""
    if str(job.get("source_project") or "").strip().lower() != "learning thor":
        return None
    metadata = (
        artifact.get("metadata")
        if isinstance(artifact.get("metadata"), dict)
        else {}
    )
    package = (
        metadata.get("package")
        if isinstance(metadata.get("package"), dict)
        else {}
    )
    source_tier_assignment = (
        metadata.get("source_tier_assignment")
        if isinstance(metadata.get("source_tier_assignment"), dict)
        else {}
    )
    if source_tier_assignment:
        package = {
            **package,
            "source_tier_assignment": source_tier_assignment,
        }
    if not bool(package.get("trusted_package_manifest")):
        return None

    artifact_class = str(package.get("artifact_class") or "").strip().upper()
    timeline_candidate = (
        content_analysis.get("learning_thor_timeline_candidate")
        if isinstance(
            content_analysis.get("learning_thor_timeline_candidate"),
            dict,
        )
        else None
    )
    interaction_candidate = (
        content_analysis.get("learning_thor_interaction_candidate")
        if isinstance(
            content_analysis.get("learning_thor_interaction_candidate"),
            dict,
        )
        else None
    )
    wall_candidate = (
        content_analysis.get("learning_thor_wall_candidate")
        if isinstance(
            content_analysis.get("learning_thor_wall_candidate"),
            dict,
        )
        else None
    )
    boundary_candidate = (
        content_analysis.get("learning_thor_boundary_gate_candidate")
        if isinstance(
            content_analysis.get("learning_thor_boundary_gate_candidate"),
            dict,
        )
        else None
    )
    boundary_registry_candidate = (
        content_analysis.get(
            "learning_thor_boundary_registry_candidate"
        )
        if isinstance(
            content_analysis.get(
                "learning_thor_boundary_registry_candidate"
            ),
            dict,
        )
        else None
    )
    if interaction_candidate is None and artifact_class in {
        "RAW_SCREENSHOT",
        "RAW_SCREENSHOT_CURRENT_RECOVERED",
        "RAW_SCREENSHOT_HISTORICAL_RECOVERED",
    }:
        interaction_candidate = interaction_candidate_from_raw_screenshot(
            package
        )
    replay_role = _LEARNING_THOR_RELATIONAL_REPLAY_ROLES.get(artifact_class)
    if not replay_role and timeline_candidate:
        replay_role = "timeline_historian_import"
    if not replay_role and interaction_candidate:
        replay_role = "interaction_action_sensor"
    if (
        not replay_role
        and (boundary_candidate or boundary_registry_candidate)
    ):
        replay_role = "boundary_consent_authority"
    if not replay_role:
        return None

    artifact_id = str(artifact.get("id") or "").strip()
    if not artifact_id:
        return None
    project_binding = (
        MIGRATION_STORE.learning_thor_project_binding_for_job(
            str(job.get("id") or artifact.get("job_id") or "")
        )
        or {}
    )
    ingest_status = str(artifact.get("status") or "").strip().upper()
    if ingest_status in {"REJECTED", "SUPERSEDED"}:
        candidate = RELATIONAL_STORE.retire_ingest_candidate(
            artifact_id,
            "rejected" if ingest_status == "REJECTED" else "superseded",
            reviewer="ingest",
            note="Learning Thor source artifact retired",
        )
        INGEST_PROJECTION_STORE.record_projection(
            artifact_id,
            "learning_thor_relational_replay",
            "rejected" if ingest_status == "REJECTED" else "superseded",
            fingerprint=(
                projection_fingerprint
                or ("learning-thor-relational:" + artifact_id)
            ),
            detail={
                "replay_role": replay_role,
                "candidate_id": (
                    candidate.get("candidate_id")
                    if isinstance(candidate, dict)
                    else None
                ),
                "authoritative_relational_write_performed": False,
            },
        )
        return candidate

    payload = {
        "schema": "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0",
        "source_project": "Learning Thor",
        "artifact_class": artifact_class,
        "replay_role": replay_role,
        "source_tier": package.get("source_tier"),
        "source_tier_assignment": source_tier_assignment,
        "event_date_from_path": package.get("event_date_from_path"),
        "era": package.get("era"),
        "raw_source": bool(package.get("raw_source")),
        "evidence_credit": package.get("evidence_credit"),
        "canonical_reference_paths": package.get("canonical_reference_paths") or [],
        "canonical_interaction_decode_available": bool(
            package.get("canonical_interaction_decode_available")
        ),
        "canonical_interaction_decode_group_count": len(
            package.get("canonical_interaction_decode")
            if isinstance(
                package.get("canonical_interaction_decode"),
                list,
            )
            else []
        ),
        "source_person_labels": package.get("related_person_refs") or [],
        "canonical_person_ids": canonical_person_ids,
        "project_role_binding": {
            "bound": bool(project_binding.get("bound")),
            "migration_plan_id": project_binding.get("plan_id"),
            "relation_id": project_binding.get("relation_id"),
            "actor_person_id": project_binding.get("actor_person_id"),
            "counterpart_person_id": project_binding.get(
                "counterpart_person_id"
            ),
            "source_aliases_mutated": False,
        },
        "identity_mentions": identity_mentions,
        "timeline_candidate": timeline_candidate,
        "interaction_candidate": interaction_candidate,
        "wall_candidate": wall_candidate,
        "boundary_gate_candidate": boundary_candidate,
        "boundary_registry_candidate":
            boundary_registry_candidate,
        "content_analysis": {
            "status": content_analysis.get("status"),
            "format": content_analysis.get("format"),
            "parser": content_analysis.get("parser"),
            "structure": content_analysis.get("structure") or {},
            "document_candidate_available": bool(
                isinstance(content_analysis.get("document_candidate"), dict)
                and str(
                    (content_analysis.get("document_candidate") or {}).get("text")
                    or ""
                ).strip()
            ),
        },
        "migration_semantics": {
            "primary_ingest_route_changed": False,
            "owner_review_required": True,
            "historical_state_auto_applied": False,
            "wall_values_auto_applied": False,
            "calibration_auto_applied": False,
            "forecast_created": False,
            "replay_reinfers": False,
            "replay_recalibrates": False,
            "derived_timeline_runtime_eligible": False,
            "historian_chronology_allowed_after_review": bool(
                timeline_candidate
            ),
            "interaction_action_sensor_allowed_after_review": bool(
                interaction_candidate
            ),
            "wall_snapshot_allowed_after_review": bool(
                isinstance(wall_candidate, dict)
                and wall_candidate.get("status") == "candidate_ready"
            ),
            "wall_current_seed_allowed": bool(
                isinstance(wall_candidate, dict)
                and wall_candidate.get("usable_as_current_seed")
            ),
            "boundary_gate_write_allowed_after_review": bool(
                isinstance(boundary_candidate, dict)
                and boundary_candidate.get("status") == "candidate_ready"
                and int(boundary_candidate.get("gate_count") or 0) > 0
            ),
            "boundary_registry_write_allowed_after_review": bool(
                isinstance(boundary_registry_candidate, dict)
                and boundary_registry_candidate.get("status")
                == "candidate_ready"
                and int(
                    boundary_registry_candidate.get(
                        "definition_count"
                    )
                    or 0
                )
                == 19
                and int(
                    boundary_registry_candidate.get(
                        "preference_count"
                    )
                    or 0
                )
                == 62
            ),
            "state_evidence_promoted_to_gate": False,
            "derived_interaction_runtime_eligible": bool(
                (
                    interaction_candidate.get("source_policy")
                    if isinstance(interaction_candidate, dict)
                    and isinstance(
                        interaction_candidate.get("source_policy"),
                        dict,
                    )
                    else {}
                ).get("runtime_eligible")
            ),
        },
    }
    candidate = RELATIONAL_STORE.register_ingest_candidate(
        artifact_id=artifact_id,
        job_id=str(job.get("id") or artifact.get("job_id") or "") or None,
        source_name=job.get("source_name"),
        source_project=job.get("source_project"),
        relative_path=str(artifact.get("relative_path") or artifact_id),
        artifact_sha256=str(artifact.get("sha256") or ""),
        person_id=canonical_primary_person_id,
        confidence=float(artifact.get("confidence") or 0.5),
        payload=payload,
    )
    _record_native_candidate_projection(
        "relational",
        candidate,
        current_fingerprint=projection_fingerprint or None,
    )
    candidate_status = str(candidate.get("status") or "").strip().lower()
    INGEST_PROJECTION_STORE.record_projection(
        artifact_id,
        "learning_thor_relational_replay",
        _native_candidate_projection_status(candidate_status),
        fingerprint=(
            projection_fingerprint
            or ("learning-thor-relational:" + artifact_id)
        ),
        detail={
            "candidate_id": candidate.get("candidate_id"),
            "candidate_status": candidate_status,
            "artifact_class": artifact_class,
            "replay_role": replay_role,
            "timeline_source_kind": (
                timeline_candidate.get("source_kind")
                if isinstance(timeline_candidate, dict)
                else None
            ),
            "timeline_event_count": int(
                (timeline_candidate or {}).get("event_count") or 0
            ),
            "interaction_observation_count": int(
                (interaction_candidate or {}).get("observation_count")
                or 0
            ),
            "interaction_episode_count": int(
                (interaction_candidate or {}).get("episode_count")
                or 0
            ),
            "interaction_longitudinal_anchor_count": int(
                (interaction_candidate or {}).get(
                    "longitudinal_anchor_count"
                )
                or 0
            ),
            "interaction_longitudinal_replication_unit": (
                (
                    (interaction_candidate or {}).get("source_policy")
                    or {}
                ).get("longitudinal_replication_unit")
            ),
            "raw_screenshot_decode_available": bool(
                package.get("canonical_interaction_decode_available")
                or (
                    isinstance(interaction_candidate, dict)
                    and interaction_candidate.get("source_kind")
                    == "raw_screenshot_canonical_decode"
                )
            ),
            "raw_screenshot_decode_group_count": int(
                (interaction_candidate or {}).get("decode_group_count")
                or len(
                    package.get("canonical_interaction_decode")
                    if isinstance(
                        package.get("canonical_interaction_decode"),
                        list,
                    )
                    else []
                )
            ),
            "interaction_runtime_eligible": bool(
                (
                    (interaction_candidate or {}).get("source_policy")
                    or {}
                ).get("runtime_eligible")
            ),
            "wall_candidate_status": (
                (wall_candidate or {}).get("status")
            ),
            "wall_state_role": (
                (wall_candidate or {}).get("state_role")
            ),
            "wall_coordinate_count": int(
                (wall_candidate or {}).get("coordinate_count") or 0
            ),
            "wall_usable_as_current_seed": bool(
                (wall_candidate or {}).get("usable_as_current_seed")
            ),
            "boundary_candidate_status": (
                (boundary_candidate or {}).get("status")
            ),
            "boundary_gate_count": int(
                (boundary_candidate or {}).get("gate_count") or 0
            ),
            "boundary_registry_status": (
                (boundary_registry_candidate or {}).get("status")
            ),
            "boundary_registry_definition_count": int(
                (boundary_registry_candidate or {}).get(
                    "definition_count"
                )
                or 0
            ),
            "boundary_registry_preference_count": int(
                (boundary_registry_candidate or {}).get(
                    "preference_count"
                )
                or 0
            ),
            "primary_ingest_route_changed": False,
            "owner_review_required": candidate_status == "pending",
            "authoritative_relational_write_performed": False,
        },
    )
    return candidate


def _learning_thor_existing_screenshot_decode(
    job: dict,
    artifact: dict,
    package: dict,
) -> list[dict]:
    """Recover canonical decode groups for pre-bridge staged screenshots."""
    if not isinstance(package, dict):
        return []
    artifact_class = str(
        package.get("artifact_class") or ""
    ).strip().upper()
    if artifact_class not in {
        "RAW_SCREENSHOT",
        "RAW_SCREENSHOT_CURRENT_RECOVERED",
        "RAW_SCREENSHOT_HISTORICAL_RECOVERED",
    }:
        return []
    if isinstance(package.get("canonical_interaction_decode"), list):
        values = [
            item
            for item in package["canonical_interaction_decode"]
            if isinstance(item, dict)
        ]
        if values:
            return values[:2]

    refs = {
        str(value or "").replace("\\", "/").strip("/")
        for value in (package.get("canonical_reference_paths") or [])
        if str(value or "").strip()
    }
    raw_path = str(
        package.get("project_relative_path")
        or artifact.get("relative_path")
        or ""
    ).replace("\\", "/")
    filename = raw_path.rsplit("/", 1)[-1].strip().casefold()
    if not filename:
        return []

    selected: list[dict] = []
    seen: set[str] = set()
    for sibling in job.get("artifacts") or []:
        if not isinstance(sibling, dict):
            continue
        sibling_meta = (
            sibling.get("metadata")
            if isinstance(sibling.get("metadata"), dict)
            else {}
        )
        sibling_package = (
            sibling_meta.get("package")
            if isinstance(sibling_meta.get("package"), dict)
            else {}
        )
        sibling_path = str(
            sibling_package.get("project_relative_path")
            or sibling.get("relative_path")
            or ""
        ).replace("\\", "/").strip("/")
        if refs and sibling_path not in refs:
            continue
        sibling_analysis = (
            sibling_meta.get("content_analysis")
            if isinstance(
                sibling_meta.get("content_analysis"),
                dict,
            )
            else {}
        )
        groups = (
            sibling_analysis.get(
                "learning_thor_screenshot_decode_groups"
            )
            if isinstance(
                sibling_analysis.get(
                    "learning_thor_screenshot_decode_groups"
                ),
                list,
            )
            else []
        )
        for group in groups:
            if not isinstance(group, dict):
                continue
            names = {
                str(value or "").casefold()
                for value in (
                    group.get("linked_screenshot_names") or []
                )
            }
            group_id = str(group.get("group_id") or "").strip()
            if (
                filename not in names
                or not group_id
                or group_id in seen
            ):
                continue
            seen.add(group_id)
            selected.append(group)
            if len(selected) >= 2:
                return selected
    return selected


def _learning_register_job(job: dict) -> int:
    """Project ingest provenance into native MSC stores.

    Evidence/provenance is always registered first. Learning registration is a
    separate projection with its own status so failures remain visible instead
    of making an ingest artifact look complete when Learning never received it.
    Raw source bytes remain owned by ingest.
    """
    registered = 0
    job_id = str(job.get("id") or "")
    artifact_count = 0
    identity_mention_count = 0
    unresolved_identity_mentions = 0
    resolved_identity_ids: set[str] = set()
    memory_provenance_stored = 0
    memory_extracted_content_stored = 0
    world_entities_stored = 0
    system_candidates_registered = 0
    native_domain_candidates_registered = 0
    project_state_candidates_registered = 0
    prediction_candidates_registered = 0
    learning_thor_adapter_matches: dict[str, int] = {}
    learning_thor_project_binding = {}
    if str(job.get("source_project") or "").strip().lower() == "learning thor":
        try:
            learning_thor_project_binding = (
                MIGRATION_STORE.learning_thor_project_binding_for_job(job_id)
                or {}
            )
        except Exception:
            learning_thor_project_binding = {}
    project_label_bindings = {
        str(label or "").strip().casefold(): str(person_id or "").strip()
        for label, person_id in (
            (
                learning_thor_project_binding.get("source_label_bindings")
                if isinstance(
                    learning_thor_project_binding.get("source_label_bindings"),
                    dict,
                )
                else {}
            ).items()
        )
        if str(label or "").strip() and str(person_id or "").strip()
    }
    learning_thor_project_id = None
    if str(job.get("source_project") or "").strip().lower() == "learning thor":
        learning_thor_project_id = "learning-thor"
        try:
            PROJECT_REGISTRY.register_project(
                project_id=learning_thor_project_id,
                title="Learning Thor",
                project_kind="chatgpt_project_migration",
                source_project_label="Learning Thor",
                source_migration_plan_id=(
                    learning_thor_project_binding.get("plan_id")
                    or None
                ),
                primary_relation_id=(
                    learning_thor_project_binding.get("relation_id")
                    or None
                ),
                metadata={
                    "ingest_job_id": job_id or None,
                    "source_name": job.get("source_name"),
                    "native_artifact_index_active": True,
                    "raw_bytes_owner": "ingest",
                    "raw_bytes_copied_to_project_registry": False,
                },
                actor="ingest",
            )
        except Exception as exc:
            print(
                "[project-registry] Learning Thor project registration "
                f"failed job={job_id}: {exc}",
                flush=True,
            )

    for artifact in job.get("artifacts") or []:
        if not isinstance(artifact, dict):
            continue
        artifact = dict(artifact)
        if str(artifact.get("effective_domain") or "").strip():
            artifact["domain"] = str(artifact["effective_domain"]).strip().lower()
        if str(artifact.get("effective_artifact_type") or "").strip():
            artifact["artifact_type"] = str(
                artifact["effective_artifact_type"]
            ).strip()
        if str(artifact.get("effective_route") or "").strip():
            artifact["proposed_route"] = str(artifact["effective_route"]).strip()
        if "effective_person_ref" in artifact:
            artifact["person_ref"] = (
                str(artifact.get("effective_person_ref") or "").strip()
                or None
            )
        artifact_id = str(artifact.get("id") or "")
        if not artifact_id:
            continue
        artifact_count += 1

        metadata = artifact.get("metadata") if isinstance(artifact.get("metadata"), dict) else {}
        evidence_governor = (
            metadata.get("evidence_governor")
            if isinstance(metadata.get("evidence_governor"), dict)
            else {}
        )
        duplicate_zero_credit = (
            str(evidence_governor.get("credit_status") or "")
            == "zero_incremental_duplicate"
            and float(
                evidence_governor.get("incremental_evidence_credit") or 0.0
            ) == 0.0
        )
        artifact["evidence_governor"] = evidence_governor
        artifact["duplicate_zero_credit"] = duplicate_zero_credit
        multimodal = metadata.get("multimodal") if isinstance(metadata.get("multimodal"), dict) else {}
        extraction = multimodal.get("extraction") if isinstance(multimodal.get("extraction"), dict) else {}
        modality = str(multimodal.get("modality") or "unknown")
        package = metadata.get("package") if isinstance(metadata.get("package"), dict) else {}
        conversation_recovery = (
            package.get("conversation_recovery")
            if isinstance(package.get("conversation_recovery"), dict)
            else {}
        )
        conversation_derived_supplement = bool(
            conversation_recovery.get("conversation_derived")
        )
        source_tier_assignment = (
            metadata.get("source_tier_assignment")
            if isinstance(metadata.get("source_tier_assignment"), dict)
            else {}
        )
        if source_tier_assignment:
            package = {
                **package,
                "source_tier_assignment": source_tier_assignment,
            }
        fallback_screenshot_decode = (
            _learning_thor_existing_screenshot_decode(
                job,
                artifact,
                package,
            )
            if str(job.get("source_project") or "").strip().lower()
            == "learning thor"
            else []
        )
        if (
            fallback_screenshot_decode
            and not package.get(
                "canonical_interaction_decode_available"
            )
        ):
            package = {
                **package,
                "canonical_interaction_decode": (
                    fallback_screenshot_decode
                ),
                "canonical_interaction_decode_available": True,
                "canonical_decode_reconstructed_from_staged_sibling": True,
            }
            metadata = {**metadata, "package": package}
            artifact["metadata"] = metadata
        content_analysis = (
            metadata.get("content_analysis")
            if isinstance(metadata.get("content_analysis"), dict)
            else {}
        )
        extracted_person_candidates = (
            content_analysis.get("person_candidates")
            if isinstance(content_analysis.get("person_candidates"), list)
            else []
        )

        people_are_curated = isinstance(artifact.get("people"), list)
        people_links = artifact.get("people") if people_are_curated else []
        curated_people = set()
        role_by_reference: dict[str, tuple[str, float]] = {}
        for item in people_links:
            if isinstance(item, dict):
                value = str(item.get("person_ref") or "").strip()
                if value:
                    curated_people.add(value)
                    role_by_reference[value] = (
                        str(item.get("relationship_role") or "related").strip().lower(),
                        float(item.get("confidence", 1.0)),
                    )
        metadata_related = metadata.get("related_person_refs")
        if not isinstance(metadata_related, list):
            metadata_related = (
                package.get("related_person_refs")
                if isinstance(package.get("related_person_refs"), list)
                else []
            )
        raw_mention_refs = sorted({
            str(value or "").strip()
            for value in metadata_related
            if str(value or "").strip()
        })
        extracted_mention_refs = sorted({
            str(item.get("raw_text") or "").strip()
            for item in extracted_person_candidates
            if isinstance(item, dict) and str(item.get("raw_text") or "").strip()
        })

        # Once the owner has edited the first-class people relationship list,
        # that curated list controls current Learning/Memory associations.
        # Original package/classifier mentions remain preserved separately as
        # source evidence and Identity mentions.
        related_people_list = (
            sorted(curated_people)
            if people_are_curated
            else raw_mention_refs
        )
        artifact["related_person_refs"] = related_people_list

        mention_inputs: dict[tuple[str, str], dict[str, Any]] = {}
        for value in raw_mention_refs:
            role, confidence = role_by_reference.get(
                value,
                (
                    "participant",
                    0.99 if package.get("trusted_package_manifest") else float(artifact.get("confidence") or 0.5),
                ),
            )
            mention_inputs[(value, role)] = {
                "raw_text": value,
                "relationship_role": role,
                "confidence": confidence,
                "provenance": {
                    "origin": "package_or_classifier_metadata",
                    "artifact_id": artifact_id,
                    "relative_path": artifact.get("relative_path"),
                    "source_project": job.get("source_project"),
                },
            }
        for item in extracted_person_candidates:
            if not isinstance(item, dict):
                continue
            value = str(item.get("raw_text") or "").strip()
            if not value:
                continue
            role = str(item.get("relationship_role") or "mentioned").strip().lower()
            if role not in {
                "subject", "participant", "sender", "recipient", "mentioned",
                "depicted", "author", "related", "uploader", "role_reference",
            }:
                role = "mentioned"
            mention_inputs[(value, role)] = {
                "raw_text": value,
                "relationship_role": role,
                "confidence": max(
                    0.0,
                    min(1.0, float(item.get("confidence", 0.72))),
                ),
                "provenance": {
                    "origin": "structured_content_extraction",
                    "artifact_id": artifact_id,
                    "relative_path": artifact.get("relative_path"),
                    "source_project": job.get("source_project"),
                    "source_path": str(item.get("source_path") or "")[:500],
                },
            }

        classifier_person_ref = str(
            (
                artifact.get("classification_person_ref")
                if "classification_person_ref" in artifact
                else artifact.get("person_ref")
            )
            or ""
        ).strip()
        source_raw_mentions = sorted({
            *raw_mention_refs,
            *extracted_mention_refs,
            *([classifier_person_ref] if classifier_person_ref else []),
        })
        if classifier_person_ref:
            classifier_key = (classifier_person_ref, "subject")
            if classifier_key not in mention_inputs:
                mention_inputs[classifier_key] = {
                    "raw_text": classifier_person_ref,
                    "relationship_role": "subject",
                    "confidence": float(artifact.get("confidence") or 0.5),
                    "provenance": {
                        "origin": "classifier_person_ref",
                        "artifact_id": artifact_id,
                        "relative_path": artifact.get("relative_path"),
                        "source_project": job.get("source_project"),
                    },
                }

        for item in people_links:
            if not isinstance(item, dict):
                continue
            value = str(item.get("person_ref") or "").strip()
            if not value:
                continue
            role = str(item.get("relationship_role") or "related").strip().lower()
            mention_inputs[(value, role)] = {
                "raw_text": value,
                "relationship_role": role,
                "confidence": float(item.get("confidence", 1.0)),
                "provenance": {
                    "origin": str(item.get("source") or "artifact_people"),
                    "artifact_id": artifact_id,
                    "relative_path": artifact.get("relative_path"),
                    "source_project": job.get("source_project"),
                    "owner_curated": people_are_curated,
                },
            }

        identity_mentions = []
        for mention in mention_inputs.values():
            try:
                identity_mentions.append(
                    IDENTITY_STORE.register_mention(
                        mention["raw_text"],
                        source_kind="ingest_artifact",
                        source_ref=artifact_id,
                        relationship_role=mention["relationship_role"],
                        confidence=mention["confidence"],
                        provenance=mention["provenance"],
                    )
                )
            except (KeyError, TypeError, ValueError) as exc:
                identity_mentions.append(
                    {
                        "raw_text": mention["raw_text"],
                        "relationship_role": mention["relationship_role"],
                        "confidence": mention["confidence"],
                        "status": "unresolved",
                        "registration_error": str(exc),
                    }
                )
        # Preserve original historical mention rows in the identity store, but
        # do not use an unverified legacy resolution as current consent.
        identity_mentions = [
            {**item, "status": "unresolved", "resolved_person_id": None,
             "resolution_basis": "scoped_consent_reference_validation_required"}
            if isinstance(item, dict) and item.get("status") == "resolved" else item
            for item in identity_mentions
        ]
        artifact["identity_mentions"] = identity_mentions
        identity_mention_count += len(identity_mentions)
        unresolved_identity_mentions += sum(
            1
            for item in identity_mentions
            if isinstance(item, dict)
            and str(item.get("status") or "") == "unresolved"
        )

        # Labels, classifier hints, legacy owner labels and migration mappings
        # remain evidence, not a scoped subject authorization. A later explicit
        # reference-validation adapter may project only current confirmed IDs.
        proposed_project_matches = {
            raw: project_label_bindings.get(str(raw or "").strip().casefold())
            for raw in source_raw_mentions
            if project_label_bindings.get(str(raw or "").strip().casefold())
        }
        artifact["project_scoped_identity_binding"] = {
            "migration_plan_id": learning_thor_project_binding.get("plan_id"),
            "relation_id": learning_thor_project_binding.get("relation_id"),
            "matched_source_labels": {},
            "unverified_candidate_match_count": len(proposed_project_matches),
            "canonical_person_ids": [],
            "human_identity_aliases_created": False,
            "scope_validation_required": True,
        }
        canonical_person_ids = []
        canonical_primary_person_id = None
        artifact["canonical_person_ids"] = canonical_person_ids
        artifact["canonical_primary_person_id"] = canonical_primary_person_id

        # Master-owned evidence/projection state never depends on an external
        # adapter being configured.
        native_state = INGEST_PROJECTION_STORE.register_evidence(job, artifact)
        if not duplicate_zero_credit:
            INGEST_PROJECTION_STORE.register_context_projections(job, artifact)
        else:
            INGEST_PROJECTION_STORE.record_projection(
                artifact_id,
                "semantic_evidence_credit",
                "zero_incremental_duplicate",
                fingerprint=(
                    str(
                        (
                            native_state.get("evidence")
                            if isinstance(native_state, dict)
                            else {}
                        ).get("fingerprint")
                        or ""
                    )
                    or ("duplicate-zero-credit:" + artifact_id)
                ),
                detail={
                    "evidence_anchor_id": evidence_governor.get(
                        "evidence_anchor_id"
                    ),
                    "canonical_artifact_id": evidence_governor.get(
                        "canonical_artifact_id"
                    ),
                    "duplicate_of_artifact_id": evidence_governor.get(
                        "duplicate_of_artifact_id"
                    ),
                    "incremental_evidence_credit": 0.0,
                    "provenance_occurrence_preserved": True,
                    "semantic_projection_suppressed": True,
                },
            )
        evidence_row = (
            native_state.get("evidence")
            if isinstance(native_state, dict) and isinstance(native_state.get("evidence"), dict)
            else {}
        )
        projection_fingerprint = str(evidence_row.get("fingerprint") or "")
        matched_learning_thor_adapters = matching_artifact_adapters(
            job,
            artifact,
            content_analysis,
        )
        if duplicate_zero_credit:
            matched_learning_thor_adapters = [
                adapter_id
                for adapter_id in matched_learning_thor_adapters
                if adapter_id == "lt-project-artifact-index"
            ]
        for adapter_id in matched_learning_thor_adapters:
            learning_thor_adapter_matches[adapter_id] = (
                learning_thor_adapter_matches.get(adapter_id, 0) + 1
            )
            INGEST_PROJECTION_STORE.record_projection(
                artifact_id,
                "learning_thor_adapter:" + adapter_id,
                "matched",
                fingerprint=(
                    projection_fingerprint
                    or ("learning-thor-adapter:" + adapter_id + ":" + artifact_id)
                ),
                detail={
                    "adapter_id": adapter_id,
                    "source_project": "Learning Thor",
                    "native_adapter": True,
                    "external_http_adapter": False,
                },
            )
        if (
            learning_thor_project_id
            and "lt-project-artifact-index"
            in matched_learning_thor_adapters
        ):
            package_metadata = (
                metadata.get("package")
                if isinstance(metadata.get("package"), dict)
                else {}
            )
            ingest_status = str(
                artifact.get("status") or ""
            ).strip().upper()
            source_state = (
                "rejected"
                if ingest_status == "REJECTED"
                else "superseded"
                if ingest_status == "SUPERSEDED"
                else "active"
            )
            try:
                project_artifact = PROJECT_REGISTRY.link_artifact(
                    learning_thor_project_id,
                    artifact_id=artifact_id,
                    job_id=job_id or artifact.get("job_id"),
                    relative_path=str(
                        artifact.get("relative_path") or artifact_id
                    ),
                    artifact_sha256=str(artifact.get("sha256") or ""),
                    artifact_class=str(
                        package_metadata.get("artifact_class") or ""
                    )
                    or None,
                    era=str(package_metadata.get("era") or "") or None,
                    source_tier=(
                        str(
                            source_tier_assignment.get("normalized_tier")
                            or package_metadata.get("source_tier")
                            or ""
                        )
                        or None
                    ),
                    domain=str(artifact.get("domain") or "") or None,
                    artifact_type=str(
                        artifact.get("artifact_type") or ""
                    )
                    or None,
                    proposed_route=str(
                        artifact.get("proposed_route")
                        or artifact.get("effective_route")
                        or package_metadata.get("destination")
                        or ""
                    )
                    or None,
                    source_state=source_state,
                    metadata={
                        "trusted_package_manifest": bool(
                            package_metadata.get(
                                "trusted_package_manifest"
                            )
                        ),
                        "event_date_from_path": package_metadata.get(
                            "event_date_from_path"
                        ),
                        "ellie_side_evidence": bool(
                            package_metadata.get("ellie_side_evidence")
                        ),
                        "thor_growth_evidence": bool(
                            package_metadata.get("thor_growth_evidence")
                        ),
                        "raw_source": bool(
                            package_metadata.get("raw_source")
                        ),
                        "declared_source_tier": package_metadata.get(
                            "source_tier"
                        ),
                        "source_tier_assignment": source_tier_assignment,
                        "evidence_credit": package_metadata.get(
                            "evidence_credit"
                        ),
                        "canonical_reference_paths": (
                            package_metadata.get(
                                "canonical_reference_paths"
                            )
                            or []
                        ),
                        "related_person_refs": (
                            package_metadata.get(
                                "related_person_refs"
                            )
                            or []
                        ),
                        "raw_bytes_copied": False,
                        "evidence_anchor_id": evidence_governor.get(
                            "evidence_anchor_id"
                        ),
                        "evidence_credit_status": evidence_governor.get(
                            "credit_status"
                        ),
                        "incremental_evidence_credit": evidence_governor.get(
                            "incremental_evidence_credit"
                        ),
                        "duplicate_of_artifact_id": evidence_governor.get(
                            "duplicate_of_artifact_id"
                        ),
                    },
                    actor="ingest",
                )
                facet_specs = []
                if "lt-growth-telemetry" in matched_learning_thor_adapters:
                    facet_specs.append(
                        (
                            "growth_telemetry",
                            {
                                "thor_side_only": True,
                                "counterpart_state_mutation": False,
                                "observational_relational_evidence": False,
                            },
                        )
                    )
                if "lt-model-artifact" in matched_learning_thor_adapters:
                    facet_specs.append(
                        (
                            "non_observational_model",
                            {
                                "model_output_is_observation": False,
                                "live_forecast_created": False,
                                "simulation_moves_relational_state": False,
                            },
                        )
                    )
                if "lt-prediction-register" in matched_learning_thor_adapters:
                    facet_specs.append(
                        (
                            "preregistered_prediction_source",
                            {
                                "naturalistic_only": True,
                                "owner_review_required": True,
                                "prediction_output_moves_formal_state": False,
                            },
                        )
                    )
                if (
                    "lt-current-day-action-register"
                    in matched_learning_thor_adapters
                ):
                    facet_specs.append(
                        (
                            "current_day_action_register",
                            {
                                "auto_preserved_project_history": True,
                                "relational_promotion_requires_source_anchor": True,
                            },
                        )
                    )
                if "lt-system-definition" in matched_learning_thor_adapters:
                    facet_specs.append(
                        (
                            "system_definition_candidate",
                            {
                                "owner_confirmation_required": True,
                            },
                        )
                    )
                if "lt-project-state" in matched_learning_thor_adapters:
                    facet_specs.append(
                        (
                            "legacy_project_state",
                            {
                                "frozen_historical_reference_only": True,
                            },
                        )
                    )
                if any(
                    adapter_id in matched_learning_thor_adapters
                    for adapter_id in (
                        "lt-relational-replay",
                        "lt-timeline-historian",
                        "lt-interaction-action-sensor",
                    )
                ):
                    facet_specs.append(
                        (
                            "relational_replay_source",
                            {
                                "owner_review_required": True,
                                "live_state_auto_mutation": False,
                            },
                        )
                    )
                if (
                    "lt-raw-evidence-bridge"
                    in matched_learning_thor_adapters
                ):
                    facet_specs.append(
                        (
                            "raw_evidence_bridge_source",
                            {
                                "owner_review_required": True,
                                "raw_pixels_preserved_by_ingest": True,
                                "canonical_decode_available": bool(
                                    package.get(
                                        "canonical_interaction_decode_available"
                                    )
                                ),
                                "ocr_claimed": False,
                                "image_semantics_inferred": False,
                            },
                        )
                    )
                if (
                    "lt-wall-recalculation"
                    in matched_learning_thor_adapters
                ):
                    facet_specs.append(
                        (
                            "wall_recalculation_source",
                            {
                                "owner_review_required": True,
                                "exact_numeric_mapping_only": True,
                                "historical_snapshots_frozen": True,
                                "current_seed_requires_explicit_source_semantics": True,
                            },
                        )
                    )
                if (
                    "lt-interaction-action-sensor"
                    in matched_learning_thor_adapters
                ):
                    facet_specs.append(
                        (
                            "interaction_action_sensor_source",
                            {
                                "owner_review_required": True,
                                "decoder_required": True,
                                "derived_sources_non_live": True,
                            },
                        )
                    )
                for facet, facet_metadata in facet_specs:
                    PROJECT_REGISTRY.set_artifact_facet(
                        learning_thor_project_id,
                        artifact_id,
                        facet=facet,
                        status=source_state,
                        metadata={
                            "native_adapter_ids": (
                                matched_learning_thor_adapters
                            ),
                            **facet_metadata,
                        },
                        actor="ingest",
                    )
                INGEST_PROJECTION_STORE.record_projection(
                    artifact_id,
                    "learning_thor_project_artifact",
                    "linked",
                    fingerprint=(
                        projection_fingerprint
                        or ("learning-thor-project-artifact:" + artifact_id)
                    ),
                    detail={
                        "project_id": learning_thor_project_id,
                        "artifact_id": project_artifact.get(
                            "artifact_id"
                        ),
                        "artifact_class": project_artifact.get(
                            "artifact_class"
                        ),
                        "source_state": project_artifact.get(
                            "source_state"
                        ),
                        "raw_bytes_copied": False,
                    },
                )
            except Exception as exc:
                INGEST_PROJECTION_STORE.record_projection(
                    artifact_id,
                    "learning_thor_project_artifact",
                    "failed",
                    fingerprint=(
                        projection_fingerprint
                        or ("learning-thor-project-artifact:" + artifact_id)
                    ),
                    detail={
                        "project_id": learning_thor_project_id,
                        "error": str(exc),
                        "raw_bytes_copied": False,
                    },
                )
                print(
                    "[project-registry] Learning Thor artifact link "
                    f"failed artifact={artifact_id}: {exc}",
                    flush=True,
                )

        if (
            "lt-current-day-action-register"
            in matched_learning_thor_adapters
        ):
            register_candidate = (
                content_analysis.get(
                    "learning_thor_current_day_action_register_candidate"
                )
                if isinstance(
                    content_analysis.get(
                        "learning_thor_current_day_action_register_candidate"
                    ),
                    dict,
                )
                else None
            )
            if register_candidate:
                try:
                    register_materialization = (
                        materialize_trusted_current_day_action_register(
                            register=register_candidate,
                            artifact=artifact,
                            job=job,
                            project_registry=PROJECT_REGISTRY,
                            actor="ingest",
                        )
                    )
                    INGEST_PROJECTION_STORE.record_projection(
                        artifact_id,
                        "learning_thor_current_day_action_register",
                        str(
                            register_materialization.get("status")
                            or "failed"
                        ),
                        fingerprint=(
                            projection_fingerprint
                            or (
                                "learning-thor-action-register:"
                                + artifact_id
                            )
                        ),
                        detail={
                            "state_id": register_materialization.get(
                                "state_id"
                            ),
                            "packet_count": register_materialization.get(
                                "packet_count"
                            ),
                            "complete_packet_count": (
                                register_materialization.get(
                                    "complete_packet_count"
                                )
                            ),
                            "pending_packet_count": (
                                register_materialization.get(
                                    "pending_packet_count"
                                )
                            ),
                            "relational_event_written": False,
                            "action_observation_written": False,
                            "wall_state_mutated": False,
                        },
                    )
                except Exception as exc:
                    INGEST_PROJECTION_STORE.record_projection(
                        artifact_id,
                        "learning_thor_current_day_action_register",
                        "failed",
                        fingerprint=(
                            projection_fingerprint
                            or (
                                "learning-thor-action-register:"
                                + artifact_id
                            )
                        ),
                        detail={
                            "error": str(exc),
                            "relational_event_written": False,
                            "wall_state_mutated": False,
                        },
                    )
                    print(
                        "[project-registry] Learning Thor current-day "
                        f"register preservation failed artifact={artifact_id}: "
                        f"{exc}",
                        flush=True,
                    )

        domain_candidate = None
        try:
            domain_candidate = _project_native_domain_candidate(
                job,
                artifact,
                canonical_primary_person_id=canonical_primary_person_id,
                canonical_person_ids=canonical_person_ids,
                identity_mentions=identity_mentions,
                content_analysis=content_analysis,
                projection_fingerprint=projection_fingerprint,
            )
            if isinstance(domain_candidate, dict):
                native_domain_candidates_registered += 1
        except Exception as exc:
            domain = str(artifact.get("domain") or "").strip().lower()
            if domain in _NATIVE_DOMAIN_CANDIDATE_STORES:
                INGEST_PROJECTION_STORE.record_projection(
                    artifact_id,
                    domain + "_candidate",
                    "failed",
                    fingerprint=(
                        projection_fingerprint
                        or (domain + "_candidate:" + artifact_id)
                    ),
                    detail={
                        "error": str(exc),
                        "authoritative_domain_write_performed": False,
                    },
                )
                print(
                    f"[{domain}-node] ingest candidate projection failed "
                    f"artifact={artifact_id}: {exc}",
                    flush=True,
                )

        try:
            replay_candidate = None
            if any(
                adapter_id in matched_learning_thor_adapters
                for adapter_id in (
                    "lt-relational-replay",
                    "lt-timeline-historian",
                    "lt-interaction-action-sensor",
                    "lt-raw-evidence-bridge",
                    "lt-boundary-consent-authority",
                )
            ):
                replay_candidate = _project_learning_thor_relational_replay_candidate(
                    job,
                    artifact,
                    canonical_primary_person_id=canonical_primary_person_id,
                    canonical_person_ids=canonical_person_ids,
                    identity_mentions=identity_mentions,
                    content_analysis=content_analysis,
                    projection_fingerprint=projection_fingerprint,
                )
            if (
                isinstance(replay_candidate, dict)
                and not isinstance(domain_candidate, dict)
            ):
                native_domain_candidates_registered += 1
        except Exception as exc:
            package = (
                metadata.get("package")
                if isinstance(metadata.get("package"), dict)
                else {}
            )
            artifact_class = str(
                package.get("artifact_class") or ""
            ).strip().upper()
            if (
                str(job.get("source_project") or "").strip().lower()
                == "learning thor"
                and (
                    artifact_class in _LEARNING_THOR_RELATIONAL_REPLAY_ROLES
                    or "lt-timeline-historian"
                    in matched_learning_thor_adapters
                    or "lt-interaction-action-sensor"
                    in matched_learning_thor_adapters
                    or "lt-raw-evidence-bridge"
                    in matched_learning_thor_adapters
                    or "lt-boundary-consent-authority"
                    in matched_learning_thor_adapters
                )
            ):
                INGEST_PROJECTION_STORE.record_projection(
                    artifact_id,
                    "learning_thor_relational_replay",
                    "failed",
                    fingerprint=(
                        projection_fingerprint
                        or ("learning-thor-relational:" + artifact_id)
                    ),
                    detail={
                        "artifact_class": artifact_class,
                        "replay_role": (
                            _LEARNING_THOR_RELATIONAL_REPLAY_ROLES.get(
                                artifact_class
                            )
                        ),
                        "error": str(exc),
                        "authoritative_relational_write_performed": False,
                    },
                )
                print(
                    "[relational-node] Learning Thor replay candidate "
                    f"projection failed artifact={artifact_id}: {exc}",
                    flush=True,
                )

        try:
            prediction_candidate = None
            if "lt-prediction-register" in matched_learning_thor_adapters:
                prediction_candidate = (
                    _project_learning_thor_prediction_candidate(
                        job,
                        artifact,
                        canonical_primary_person_id=(
                            canonical_primary_person_id
                        ),
                        content_analysis=content_analysis,
                        projection_fingerprint=projection_fingerprint,
                    )
                )
            if isinstance(prediction_candidate, dict):
                prediction_candidates_registered += 1
        except Exception as exc:
            parsed_prediction = (
                content_analysis.get(
                    "learning_thor_prediction_register_candidate"
                )
                if isinstance(
                    content_analysis.get(
                        "learning_thor_prediction_register_candidate"
                    ),
                    dict,
                )
                else {}
            )
            if parsed_prediction:
                INGEST_PROJECTION_STORE.record_projection(
                    artifact_id,
                    "learning_thor_prediction_register",
                    "failed",
                    fingerprint=(
                        projection_fingerprint
                        or ("learning-thor-prediction:" + artifact_id)
                    ),
                    detail={
                        "error": str(exc),
                        "prediction_register_write_performed": False,
                    },
                )
                print(
                    "[relational-node] Learning Thor prediction candidate "
                    f"projection failed artifact={artifact_id}: {exc}",
                    flush=True,
                )

        try:
            project_state_candidate = None
            if "lt-project-state" in matched_learning_thor_adapters:
                project_state_candidate = (
                    _project_learning_thor_project_state_candidate(
                        job,
                        artifact,
                        canonical_primary_person_id=canonical_primary_person_id,
                        content_analysis=content_analysis,
                        projection_fingerprint=projection_fingerprint,
                    )
                )
            if isinstance(project_state_candidate, dict):
                project_state_candidates_registered += 1
        except Exception as exc:
            control = (
                content_analysis.get(
                    "learning_thor_control_state_candidate"
                )
                if isinstance(
                    content_analysis.get(
                        "learning_thor_control_state_candidate"
                    ),
                    dict,
                )
                else {}
            )
            if control:
                INGEST_PROJECTION_STORE.record_projection(
                    artifact_id,
                    "learning_thor_project_state",
                    "failed",
                    fingerprint=(
                        projection_fingerprint
                        or ("learning-thor-project-state:" + artifact_id)
                    ),
                    detail={
                        "source_schema": control.get("schema"),
                        "error": str(exc),
                        "authoritative_live_state_write_performed": False,
                    },
                )
                print(
                    "[project-registry] Learning Thor control-state candidate "
                    f"projection failed artifact={artifact_id}: {exc}",
                    flush=True,
                )

        try:
            provenance_content = json.dumps(
                {
                    "artifact_id": artifact_id,
                    "job_id": job_id or artifact.get("job_id"),
                    "source_project": job.get("source_project"),
                    "relative_path": artifact.get("relative_path"),
                    "sha256": artifact.get("sha256"),
                    "media_type": artifact.get("media_type"),
                    "domain": artifact.get("domain"),
                    "artifact_type": artifact.get("artifact_type"),
                    "people": people_links,
                    "related_person_refs": related_people_list,
                    "raw_person_mentions": source_raw_mentions,
                    "identity_mentions": identity_mentions,
                    "content_analysis": {
                        "status": content_analysis.get("status"),
                        "format": content_analysis.get("format"),
                        "parser": content_analysis.get("parser"),
                        "system_signals": content_analysis.get("system_signals") or [],
                        "system_definition_candidate": bool(
                            content_analysis.get("system_definition_candidate")
                        ),
                    },
                },
                sort_keys=True,
                default=str,
            )
            provenance = cognitive.integrated.MEMORY_STORE.upsert_provenance(
                source_ref=artifact_id,
                subject=f"Ingest evidence: {artifact.get('relative_path') or artifact_id}",
                content=provenance_content,
                tags=[
                    "ingest",
                    "evidence",
                    "provenance",
                    str(job.get("source_project") or ""),
                    str(artifact.get("domain") or ""),
                    str(artifact.get("artifact_type") or ""),
                    *(content_analysis.get("system_signals") or []),
                ],
                person_ref=canonical_primary_person_id,
                importance=0.78,
                confidence=1.0,
            )
            memory_provenance_stored += 1
            INGEST_PROJECTION_STORE.record_projection(
                artifact_id,
                "memory_provenance",
                "stored",
                fingerprint=projection_fingerprint or ("memory:" + artifact_id),
                detail={
                    "memory_id": (provenance.get("memory") or {}).get("memory_id"),
                    "semantic_claims_promoted": False,
                },
            )
        except Exception as exc:
            INGEST_PROJECTION_STORE.record_projection(
                artifact_id,
                "memory_provenance",
                "failed",
                fingerprint=projection_fingerprint or ("memory:" + artifact_id),
                detail={"error": str(exc), "semantic_claims_promoted": False},
            )
            print(
                f"[memory-fabric] ingest provenance projection failed artifact={artifact_id}: {exc}",
                flush=True,
            )

        ingest_status = str(artifact.get("status") or "").upper()
        source_status = (
            "superseded" if ingest_status == "SUPERSEDED"
            else "rejected" if ingest_status == "REJECTED"
            else "superseded" if duplicate_zero_credit
            else "registered"
        )

        document_candidate = (
            content_analysis.get("document_candidate")
            if isinstance(content_analysis.get("document_candidate"), dict)
            else {}
        )
        extracted_text = str(document_candidate.get("text") or "").strip()
        if source_status == "registered" and extracted_text:
            try:
                existing_content = cognitive.integrated.MEMORY_STORE.by_source_refs(
                    source_kind="ingest_artifact_content",
                    source_refs=[artifact_id],
                    include_archived=False,
                    limit=20,
                )
                exact = next(
                    (
                        row for row in existing_content
                        if str(row.get("content") or "") == extracted_text
                    ),
                    None,
                )
                if exact is None:
                    for row in existing_content:
                        memory_id = str(row.get("memory_id") or "").strip()
                        if memory_id:
                            cognitive.integrated.MEMORY_STORE.archive(memory_id)
                    encoded = cognitive.integrated.MEMORY_STORE.encode(
                        kind="semantic",
                        subject=(
                            "Extracted source: "
                            + str(artifact.get("relative_path") or artifact_id)
                        ),
                        content=extracted_text,
                        tags=[
                            "ingest",
                            "extracted",
                            "source-content",
                            "non-authoritative",
                            *(
                                ["conversation-derived-supplement"]
                                if conversation_derived_supplement
                                else []
                            ),
                            str(job.get("source_project") or ""),
                            str(artifact.get("domain") or ""),
                            str(artifact.get("artifact_type") or ""),
                        ],
                        importance=0.68,
                        confidence=0.99,
                        source_kind="ingest_artifact_content",
                        source_ref=artifact_id,
                        person_ref=canonical_primary_person_id,
                    )
                    exact = encoded.get("memory")
                if isinstance(exact, dict):
                    memory_extracted_content_stored += 1
                    INGEST_PROJECTION_STORE.record_projection(
                        artifact_id,
                        "memory_extracted_content",
                        "stored",
                        fingerprint=(
                            projection_fingerprint
                            or ("memory-content:" + artifact_id)
                        ),
                        detail={
                            "memory_id": exact.get("memory_id"),
                            "source_text_extracted": True,
                            "semantic_claims_promoted": False,
                            "owner_review_required_for_semantic_promotion": True,
                        },
                    )
            except Exception as exc:
                INGEST_PROJECTION_STORE.record_projection(
                    artifact_id,
                    "memory_extracted_content",
                    "failed",
                    fingerprint=(
                        projection_fingerprint
                        or ("memory-content:" + artifact_id)
                    ),
                    detail={
                        "error": str(exc),
                        "semantic_claims_promoted": False,
                    },
                )
                print(
                    f"[memory-fabric] extracted ingest content failed "
                    f"artifact={artifact_id}: {exc}",
                    flush=True,
                )

        try:
            world_state = {
                "artifact_id": artifact_id,
                "job_id": job_id or artifact.get("job_id"),
                "source_project": job.get("source_project"),
                "relative_path": artifact.get("relative_path"),
                "sha256": artifact.get("sha256"),
                "media_type": artifact.get("media_type"),
                "domain": artifact.get("domain"),
                "artifact_type": artifact.get("artifact_type"),
                "ingest_status": ingest_status or None,
                "disposition": artifact.get("disposition"),
                "evidence_anchor_id": evidence_governor.get(
                    "evidence_anchor_id"
                ),
                "evidence_credit_status": evidence_governor.get(
                    "credit_status"
                ),
                "incremental_evidence_credit": evidence_governor.get(
                    "incremental_evidence_credit"
                ),
                "duplicate_of_artifact_id": evidence_governor.get(
                    "duplicate_of_artifact_id"
                ),
                "conversation_recovery": (
                    conversation_recovery
                    if conversation_derived_supplement
                    else None
                ),
                "original_standalone_artifact_claimed": (
                    False if conversation_derived_supplement else None
                ),
                "canonical_person_ids": canonical_person_ids,
                "unresolved_person_mentions": [
                    str(item.get("raw_text") or "")
                    for item in identity_mentions
                    if isinstance(item, dict)
                    and str(item.get("status") or "") == "unresolved"
                    and str(item.get("raw_text") or "")
                ][:100],
                "extraction": {
                    "status": content_analysis.get("status"),
                    "format": content_analysis.get("format"),
                    "parser": content_analysis.get("parser"),
                    "text_available": bool(extracted_text),
                    "text_truncated": bool(document_candidate.get("truncated")),
                },
            }
            if extracted_text:
                world_state["extracted_text"] = extracted_text[:5000]
            world_name = str(
                artifact.get("relative_path") or artifact_id
            )
            world_result = cognitive.integrated.WORLD_STORE.observe(
                kind="source_artifact",
                name=world_name + " · " + artifact_id[:12],
                state=world_state,
                confidence=1.0,
                salience=0.62,
                source_kind="ingest_artifact",
                source_ref=artifact_id,
                entity_id="ingest-artifact:" + artifact_id,
            )
            world_entity = (
                world_result.get("entity")
                if isinstance(world_result, dict)
                and isinstance(world_result.get("entity"), dict)
                else {}
            )
            world_entity_id = str(world_entity.get("entity_id") or "")
            linked_people = 0
            if world_entity_id:
                for person_id in canonical_person_ids:
                    try:
                        person_detail = IDENTITY_STORE.get_person(person_id)
                        person_row = (
                            person_detail.get("person")
                            if isinstance(person_detail, dict)
                            and isinstance(person_detail.get("person"), dict)
                            else {}
                        )
                        display_name = str(
                            person_row.get("display_name") or person_id
                        )
                        person_world = cognitive.integrated.WORLD_STORE.observe(
                            kind="person",
                            name=display_name,
                            state={
                                "person_id": person_id,
                                "identity_status": person_row.get("status") or "active",
                            },
                            confidence=1.0,
                            salience=0.72,
                            source_kind="human_identity",
                            source_ref=person_id,
                            entity_id="identity-person:" + person_id,
                        )
                        person_entity = (
                            person_world.get("entity")
                            if isinstance(person_world, dict)
                            and isinstance(person_world.get("entity"), dict)
                            else {}
                        )
                        person_entity_id = str(person_entity.get("entity_id") or "")
                        if person_entity_id:
                            cognitive.integrated.WORLD_STORE.relate(
                                source_id=world_entity_id,
                                predicate="references_person",
                                target_id=person_entity_id,
                                confidence=1.0,
                                evidence=(
                                    "Resolved Human Identity reference from ingest artifact "
                                    + artifact_id
                                ),
                            )
                            linked_people += 1
                    except Exception as exc:
                        print(
                            f"[world-model] person link failed artifact={artifact_id} "
                            f"person={person_id}: {exc}",
                            flush=True,
                        )
            world_entities_stored += 1
            INGEST_PROJECTION_STORE.record_projection(
                artifact_id,
                "world_observation",
                "stored",
                fingerprint=projection_fingerprint or ("world:" + artifact_id),
                detail={
                    "entity_id": world_entity_id,
                    "kind": "source_artifact",
                    "resolved_people_linked": linked_people,
                    "source_text_embedded": bool(extracted_text),
                    "semantic_claims_promoted": False,
                },
            )
        except Exception as exc:
            INGEST_PROJECTION_STORE.record_projection(
                artifact_id,
                "world_observation",
                "failed",
                fingerprint=projection_fingerprint or ("world:" + artifact_id),
                detail={
                    "error": str(exc),
                    "semantic_claims_promoted": False,
                },
            )
            print(
                f"[world-model] ingest observation failed artifact={artifact_id}: {exc}",
                flush=True,
            )

        try:
            source = LEARNING_STORE.register_source(
                source_kind="ingest_artifact",
                source_ref=artifact_id,
                modality=modality,
                person_id=canonical_primary_person_id,
                related_person_ids=canonical_person_ids,
                content_sha256=artifact.get("sha256"),
                authorization_scope="owner",
                status=source_status,
                metadata={
                    "job_id": job_id or artifact.get("job_id"),
                    "ingest_status": ingest_status or None,
                    "relative_path": artifact.get("relative_path"),
                    "domain": artifact.get("domain"),
                    "artifact_type": artifact.get("artifact_type"),
                    "media_type": multimodal.get("media_type") or artifact.get("media_type"),
                    "classification_confidence": artifact.get("confidence"),
                    "disposition": artifact.get("disposition"),
                    "proposed_route": artifact.get("proposed_route"),
                    "effective_route": artifact.get("effective_route"),
                    "extraction_status": extraction.get("status"),
                    "model_required": extraction.get("model_required"),
                    "planned_features": extraction.get("planned_features") or [],
                    "layers": multimodal.get("layers") if isinstance(multimodal.get("layers"), dict) else {},
                    "identity_link_status": (
                        "resolved" if canonical_primary_person_id
                        else "multi_person_resolved" if canonical_person_ids
                        else "needs_identity_review" if identity_mentions
                        else "unassigned"
                    ),
                    "artifact_people": people_links,
                    "related_person_ids": canonical_person_ids,
                    "raw_related_person_refs": related_people_list,
                    "raw_person_mentions": source_raw_mentions,
                    "identity_mentions": identity_mentions,
                    "package": package,
                    "conversation_recovery": (
                        conversation_recovery
                        if conversation_derived_supplement
                        else None
                    ),
                    "original_standalone_artifact_claimed": (
                        False if conversation_derived_supplement else None
                    ),
                    "evidence_governor": evidence_governor,
                    "duplicate_zero_credit": duplicate_zero_credit,
                },
            )
            candidate_ids = []
            adapter_learning_specs = []
            if (
                "lt-current-day-action-register"
                in matched_learning_thor_adapters
            ):
                adapter_learning_specs.append(
                    (
                        "lt-current-day-action-register",
                        "learning_thor.current_day_action_register",
                        {
                            "growth_runtime_source": True,
                            "counterpart_relational_evidence": False,
                            "pending_or_unseen_becomes_evidence": False,
                            "automatic_relational_promotion": False,
                        },
                    )
                )
            elif "lt-growth-telemetry" in matched_learning_thor_adapters:
                adapter_learning_specs.append(
                    (
                        "lt-growth-telemetry",
                        "learning_thor.growth_telemetry_artifact",
                        {
                            "thor_side_only": True,
                            "counterpart_state_mutation": False,
                            "observational_relational_evidence": False,
                            "automatic_execution": False,
                        },
                    )
                )
            if (
                "lt-longitudinal-manual-report"
                in matched_learning_thor_adapters
            ):
                adapter_learning_specs.append(
                    (
                        "lt-longitudinal-manual-report",
                        "learning_thor.longitudinal_report_artifact",
                        {
                            "context_manual_only": True,
                            "report_source_tier": "tier2",
                            "direct_observation": False,
                            "hidden_state_truth": False,
                            "counterpart_state_mutation": False,
                            "stronger_claims_require_corroboration": True,
                        },
                    )
                )
            if (
                "lt-sirius-behavioral-envelope"
                in matched_learning_thor_adapters
            ):
                adapter_learning_specs.append(
                    (
                        "lt-sirius-behavioral-envelope",
                        "learning_thor.sirius_behavioral_envelope_artifact",
                        {
                            "historical_source_only": True,
                            "per_candidate_envelope_invention_allowed": False,
                            "automatic_live_promotion": False,
                            "counterpart_state_mutation": False,
                        },
                    )
                )
            if "lt-model-artifact" in matched_learning_thor_adapters:
                adapter_learning_specs.append(
                    (
                        "lt-model-artifact",
                        "learning_thor.non_observational_model_artifact",
                        {
                            "model_output_is_observation": False,
                            "prediction_registered_live": False,
                            "simulation_moves_relational_state": False,
                            "consent_or_gate_inference_allowed": False,
                        },
                    )
                )
            document_candidate = (
                content_analysis.get("document_candidate")
                if isinstance(
                    content_analysis.get("document_candidate"),
                    dict,
                )
                else {}
            )
            for adapter_id, feature_type, adapter_laws in adapter_learning_specs:
                adapter_candidate = LEARNING_STORE.register_candidate_observation(
                    candidate_key=(
                        f"{adapter_id}:{artifact_id}:"
                        f"{artifact.get('sha256') or ''}"
                    ),
                    source_id=source.get("source_id"),
                    feature_type=feature_type,
                    value={
                        "native_adapter_id": adapter_id,
                        "source_project": "Learning Thor",
                        "relative_path": artifact.get("relative_path"),
                        "artifact_class": package.get("artifact_class"),
                        "era": package.get("era"),
                        "event_date_from_path": package.get(
                            "event_date_from_path"
                        ),
                        "source_tier": package.get("source_tier"),
                        "source_tier_assignment": source_tier_assignment,
                        "thor_growth_evidence": bool(
                            package.get("thor_growth_evidence")
                        ),
                        "ellie_side_evidence": bool(
                            package.get("ellie_side_evidence")
                        ),
                        "format": content_analysis.get("format"),
                        "analysis_status": content_analysis.get("status"),
                        "structure": content_analysis.get("structure") or {},
                        "system_signals": (
                            content_analysis.get("system_signals") or []
                        ),
                        "document_text": (
                            str(document_candidate.get("text") or "")[:24000]
                            or None
                        ),
                        "document_text_truncated": bool(
                            document_candidate.get("truncated")
                        ),
                        "secret_like_lines_redacted": int(
                            document_candidate.get(
                                "secret_like_lines_redacted"
                            )
                            or 0
                        ),
                        "current_day_action_register": (
                            content_analysis.get(
                                "learning_thor_current_day_action_register_candidate"
                            )
                            if adapter_id
                            == "lt-current-day-action-register"
                            else None
                        ),
                        "growth_telemetry_candidate": (
                            content_analysis.get(
                                "learning_thor_growth_telemetry_candidate"
                            )
                            if adapter_id == "lt-growth-telemetry"
                            else None
                        ),
                        "longitudinal_report_candidate": (
                            content_analysis.get(
                                "learning_thor_longitudinal_report_candidate"
                            )
                            if adapter_id
                            == "lt-longitudinal-manual-report"
                            else None
                        ),
                        "sirius_behavioral_envelope_candidate": (
                            content_analysis.get(
                                "learning_thor_sirius_behavioral_envelope_candidate"
                            )
                            if adapter_id
                            == "lt-sirius-behavioral-envelope"
                            else None
                        ),
                        "owner_review_required": True,
                        "training_candidate_eligible": False,
                        "raw_source_embedded": False,
                        **adapter_laws,
                    },
                    confidence=0.99,
                    derivation_type="extracted",
                    extractor=adapter_id,
                )
                adapter_observation_id = adapter_candidate.get(
                    "observation_id"
                )
                if adapter_observation_id:
                    candidate_ids.append(adapter_observation_id)
                    INGEST_PROJECTION_STORE.record_projection(
                        artifact_id,
                        "learning_thor_adapter_observation:"
                        + adapter_id,
                        "candidate_ready_for_owner_review",
                        fingerprint=(
                            projection_fingerprint
                            or (
                                "learning-thor-adapter-observation:"
                                + adapter_id
                                + ":"
                                + artifact_id
                            )
                        ),
                        detail={
                            "observation_id": adapter_observation_id,
                            "feature_type": feature_type,
                            "training_candidate_created": False,
                            "authoritative_relational_write_performed": False,
                        },
                    )
            suppress_generic_learning = duplicate_zero_credit or bool({
                "lt-growth-telemetry",
                "lt-longitudinal-manual-report",
                "lt-model-artifact",
                "lt-current-day-action-register",
            } & set(matched_learning_thor_adapters))
            analysis_status = str(content_analysis.get("status") or "")
            if (
                source_status == "registered"
                and not suppress_generic_learning
                and analysis_status in {
                    "parsed", "parsed_sample", "structure_profiled",
                    "profiled", "parse_failed_profiled",
                }
            ):
                candidate = LEARNING_STORE.register_candidate_observation(
                    candidate_key=(
                        f"ingest-content:{artifact_id}:{artifact.get('sha256') or ''}:"
                        f"{content_analysis.get('schema') or 'v1'}"
                    ),
                    source_id=source.get("source_id"),
                    feature_type="artifact.content_structure",
                    value={
                        "relative_path": artifact.get("relative_path"),
                        "format": content_analysis.get("format"),
                        "parser": content_analysis.get("parser"),
                        "analysis_status": analysis_status,
                        "structure": content_analysis.get("structure") or {},
                        "symbols": content_analysis.get("symbols") or {},
                        "system_signals": content_analysis.get("system_signals") or [],
                        "system_definition_candidate": bool(
                            content_analysis.get("system_definition_candidate")
                        )
                        and not conversation_derived_supplement,
                        "system_definition_suppressed_by_recovery_provenance": (
                            conversation_derived_supplement
                            and bool(
                                content_analysis.get(
                                    "system_definition_candidate"
                                )
                            )
                        ),
                        "training_candidate_eligible": (
                            not conversation_derived_supplement
                        ),
                        "conversation_recovery": (
                            conversation_recovery
                            if conversation_derived_supplement
                            else None
                        ),
                        "original_standalone_artifact_claimed": (
                            False if conversation_derived_supplement else None
                        ),
                        "owner_review_required": True,
                    },
                    confidence=0.99 if analysis_status == "parsed" else 0.90,
                    derivation_type="extracted",
                    extractor="msc-ingest-content-analysis-v1",
                )
                candidate_id = candidate.get("observation_id")
                if candidate_id:
                    if not conversation_derived_supplement:
                        LEARNING_STORE.register_training_candidate(
                            candidate_id,
                            reason="ingest content structure candidate",
                            metadata={
                                "source": "msc-ingest-content-analysis-v1",
                                "artifact_id": artifact_id,
                                "training_execution_performed": False,
                            },
                        )
                    candidate_ids.append(candidate_id)
                document_candidate = (
                    content_analysis.get("document_candidate")
                    if isinstance(content_analysis.get("document_candidate"), dict)
                    else None
                )
                if document_candidate and str(document_candidate.get("text") or "").strip():
                    text_candidate = LEARNING_STORE.register_candidate_observation(
                        candidate_key=(
                            f"ingest-document:{artifact_id}:{artifact.get('sha256') or ''}:"
                            f"{content_analysis.get('schema') or 'v1'}"
                        ),
                        source_id=source.get("source_id"),
                        feature_type="artifact.document_text",
                        value={
                            "relative_path": artifact.get("relative_path"),
                            "format": content_analysis.get("format"),
                            "text": str(document_candidate.get("text") or "")[:24000],
                            "truncated": bool(document_candidate.get("truncated")),
                            "secret_like_lines_redacted": int(
                                document_candidate.get("secret_like_lines_redacted") or 0
                            ),
                            "conversation_recovery": (
                                conversation_recovery
                                if conversation_derived_supplement
                                else None
                            ),
                            "original_standalone_artifact_claimed": (
                                False
                                if conversation_derived_supplement
                                else None
                            ),
                            "owner_review_required": True,
                            "authoritative": False,
                        },
                        confidence=0.97,
                        derivation_type="extracted",
                        extractor="msc-ingest-content-analysis-v1",
                    )
                    if text_candidate.get("observation_id"):
                        candidate_ids.append(text_candidate["observation_id"])
                if (
                    not conversation_derived_supplement
                    and (
                        content_analysis.get("system_definition_candidate")
                        or "lt-system-definition"
                        in matched_learning_thor_adapters
                    )
                ):
                    adapter_system_signals = list(
                        content_analysis.get("system_signals") or []
                    )
                    system_profile = {}
                    if (
                        "lt-system-definition"
                        in matched_learning_thor_adapters
                    ):
                        artifact_class = str(
                            package.get("artifact_class") or ""
                        ).strip().upper()
                        system_profile = learning_thor_system_profile(
                            artifact_class
                        )
                        adapter_system_signals = sorted({
                            *adapter_system_signals,
                            "learning_thor",
                            "system_definition",
                            artifact_class.lower(),
                            *(system_profile.get("signals") or []),
                        })
                    system_candidate = LEARNING_STORE.register_candidate_observation(
                        candidate_key=(
                            f"ingest-system:{artifact_id}:{artifact.get('sha256') or ''}:"
                            f"{content_analysis.get('schema') or 'v1'}"
                        ),
                        source_id=source.get("source_id"),
                        feature_type="system.definition_candidate",
                        value={
                            "relative_path": artifact.get("relative_path"),
                            "source_project": job.get("source_project"),
                            "artifact_type": artifact.get("artifact_type"),
                            "domain": artifact.get("domain"),
                            "system_signals": adapter_system_signals,
                            "artifact_class": package.get("artifact_class"),
                            "native_adapter_id": (
                                "lt-system-definition"
                                if "lt-system-definition"
                                in matched_learning_thor_adapters
                                else None
                            ),
                            "suggested_activation_targets": (
                                system_profile.get(
                                    "suggested_activation_targets"
                                )
                                or []
                            ),
                            "activation_requires_owner_confirmation": True,
                            "structure": content_analysis.get("structure") or {},
                            "symbols": content_analysis.get("symbols") or {},
                            "owner_review_required": True,
                            "training_candidate_eligible": True,
                        },
                        confidence=0.95,
                        derivation_type="extracted",
                        extractor="msc-ingest-content-analysis-v1",
                    )
                    system_candidate_id = system_candidate.get("observation_id")
                    if system_candidate_id:
                        LEARNING_STORE.register_training_candidate(
                            system_candidate_id,
                            reason="ingest system definition candidate",
                            metadata={
                                "source": "msc-ingest-content-analysis-v1",
                                "artifact_id": artifact_id,
                                "training_execution_performed": False,
                            },
                        )
                        registry_candidate = SYSTEM_REGISTRY.register_candidate(
                            source_project=job.get("source_project"),
                            source_artifact_id=artifact_id,
                            source_sha256=str(artifact.get("sha256") or ""),
                            relative_path=str(artifact.get("relative_path") or ""),
                            learning_observation_id=system_candidate_id,
                            content_analysis={
                                **content_analysis,
                                "system_definition_candidate": True,
                                "system_signals": adapter_system_signals,
                                "learning_thor_artifact_class": (
                                    package.get("artifact_class")
                                ),
                                "native_adapter_id": (
                                    "lt-system-definition"
                                    if "lt-system-definition"
                                    in matched_learning_thor_adapters
                                    else None
                                ),
                                "suggested_activation_targets": (
                                    system_profile.get(
                                        "suggested_activation_targets"
                                    )
                                    or []
                                ),
                                "activation_requires_owner_confirmation": True,
                            },
                        )
                        system_candidates_registered += 1
                        INGEST_PROJECTION_STORE.record_projection(
                            artifact_id,
                            "system_registry",
                            "candidate_ready_for_owner_review",
                            fingerprint=projection_fingerprint or ("system:" + artifact_id),
                            detail={
                                "system_id": registry_candidate.get("system_id"),
                                "system_kind": registry_candidate.get("system_kind"),
                                "title": registry_candidate.get("title"),
                                "learning_observation_id": system_candidate_id,
                                "native_adapter_id": (
                                    "lt-system-definition"
                                    if "lt-system-definition"
                                    in matched_learning_thor_adapters
                                    else None
                                ),
                                "artifact_class": package.get("artifact_class"),
                                "suggested_activation_targets": (
                                    system_profile.get(
                                        "suggested_activation_targets"
                                    )
                                    or []
                                ),
                                "owner_review_required": True,
                                "raw_source_embedded": False,
                                "secret_values_embedded": False,
                            },
                        )
                        candidate_ids.append(system_candidate_id)
            INGEST_PROJECTION_STORE.mark_learning(
                job,
                artifact,
                status=(
                    "source_registered"
                    if source_status == "registered"
                    else source_status
                ),
                detail={
                    "source_id": source.get("source_id"),
                    "source_status": source_status,
                    "candidate_observations": "review_gated",
                    "candidate_observation_ids": [
                        value for value in candidate_ids if value
                    ],
                },
            )
            registered += 1
        except Exception as exc:
            INGEST_PROJECTION_STORE.mark_learning(
                job,
                artifact,
                status="failed",
                detail={"error": str(exc)},
            )
            print(
                f"[learning-fabric] artifact projection failed artifact={artifact_id}: {exc}",
                flush=True,
            )

        for superseded_id in metadata.get("superseded_prior_artifact_ids") or []:
            old_ref = str(superseded_id or "").strip()
            if not old_ref:
                continue
            superseded_source = LEARNING_STORE.set_source_status(
                "ingest_artifact",
                old_ref,
                "superseded",
                metadata_patch={
                    "ingest_status": "SUPERSEDED",
                    "ingest_disposition": "SUPERSEDED_BY_TRUSTED_PACKAGE",
                    "superseded_by_artifact_id": artifact_id,
                    "superseded_by_job_id": job_id or artifact.get("job_id"),
                },
            )
            if isinstance(superseded_source, dict):
                archive_materialized_learning_source(
                    superseded_source.get("source_id"),
                    reason="ingest_source_superseded",
                )
            prior_state = INGEST_PROJECTION_STORE.artifact_state(old_ref)
            prior_evidence = prior_state.get("evidence") if isinstance(prior_state, dict) else None
            INGEST_PROJECTION_STORE.record_projection(
                old_ref,
                "learning",
                "superseded",
                fingerprint=(
                    prior_evidence.get("fingerprint")
                    if isinstance(prior_evidence, dict) and prior_evidence.get("fingerprint")
                    else "superseded:" + artifact_id
                ),
                detail={
                    "superseded_by_artifact_id": artifact_id,
                    "superseded_by_job_id": job_id or artifact.get("job_id"),
                },
            )
    if artifact_count:
        payload = {
            "job_id": job_id,
            "source_name": job.get("source_name"),
            "source_project": job.get("source_project"),
            "artifact_count": artifact_count,
            "learning_registered": registered,
            "memory_provenance_stored": memory_provenance_stored,
            "memory_extracted_content_stored": memory_extracted_content_stored,
            "world_entities_stored": world_entities_stored,
            "identity_mentions": identity_mention_count,
            "unresolved_identity_mentions": unresolved_identity_mentions,
            "resolved_identity_people": len(resolved_identity_ids),
            "system_candidates": system_candidates_registered,
            "native_domain_candidates": native_domain_candidates_registered,
            "project_state_candidates": project_state_candidates_registered,
            "prediction_candidates": prediction_candidates_registered,
            "learning_thor_native_adapters": {
                "matched_by_adapter": dict(
                    sorted(learning_thor_adapter_matches.items())
                ),
                "project_level": learning_thor_project_level_adapters(),
            },
        }
        strength = min(1.0, 0.45 + min(artifact_count, 100) / 200.0)
        try:
            cognitive.integrated.FABRIC_STORE.pulse(
                "ingest",
                "provenance",
                strength=strength,
                kind="native-ingest-job",
                payload=payload,
            )
            if memory_provenance_stored:
                cognitive.integrated.FABRIC_STORE.pulse(
                    "provenance",
                    "retrieval",
                    strength=min(1.0, 0.5 + memory_provenance_stored / max(2.0, artifact_count * 2.0)),
                    kind="evidence-indexed",
                    payload=payload,
                )
            if identity_mention_count:
                cognitive.integrated.FABRIC_STORE.pulse(
                    "provenance",
                    "identity",
                    strength=min(1.0, 0.45 + identity_mention_count / max(2.0, artifact_count * 2.0)),
                    kind="identity-attribution",
                    payload=payload,
                )
            if registered:
                cognitive.integrated.FABRIC_STORE.pulse(
                    "provenance",
                    "learning",
                    strength=min(1.0, 0.5 + registered / max(2.0, artifact_count * 2.0)),
                    kind="learning-source-registration",
                    payload=payload,
                )
        except Exception as exc:
            print(
                f"[fabric] ingest lineage pulse failed job={job_id}: {exc}",
                flush=True,
            )
    return registered


def _sync_ingest_workflow_projection(
    artifact: dict,
    ledger: dict,
) -> dict:
    artifact_id = str(artifact.get("id") or "").strip()
    if not artifact_id:
        return {"ok": False, "error": "artifact_id_required"}

    ingest_status = str(artifact.get("status") or "").strip().upper()
    disposition = str(artifact.get("disposition") or "").strip().upper()
    if ingest_status == "STAGED" and disposition in {
        "REVIEW_REQUIRED",
        "QUARANTINE",
    }:
        stage = (
            "owner_review"
            if disposition == "REVIEW_REQUIRED"
            else "blocked"
        )
        work_state = (
            "review"
            if disposition == "REVIEW_REQUIRED"
            else "blocked"
        )
        reason = (
            "owner review is required before native projection"
            if disposition == "REVIEW_REQUIRED"
            else "artifact remains quarantined and requires owner action"
        )
        base = cognitive.integrated.INGEST_UPSTREAM.rstrip("/")
        status, payload = _json_post(
            base
            + "/api/ingest/artifacts/"
            + urllib.parse.quote(artifact_id, safe="")
            + "/workflow",
            {
                "stage": stage,
                "work_state": work_state,
                "reason": reason,
                "error": "",
                "delta_hash": None,
            },
            timeout=2.0,
        )
        return {
            "ok": status == 200 and bool(payload.get("ok")),
            "status": status,
            "stage": stage,
            "work_state": work_state,
            "response": payload,
        }

    evidence = (
        ledger.get("evidence")
        if isinstance(ledger.get("evidence"), dict)
        else {}
    )
    projection_fingerprint = str(evidence.get("fingerprint") or "").strip() or None
    if ingest_status in {"REJECTED", "SUPERSEDED"}:
        stage = "retired"
        work_state = "retired"
        reason = "source artifact is terminal in ingest"
        error = ""
    else:
        projectable_without_more_owner_input = (
            ingest_status == "APPROVED"
            or (
                ingest_status == "STAGED"
                and disposition == "AUTO_STAGE"
            )
        )
        if (
            projectable_without_more_owner_input
            and ledger.get("core_projection_complete")
        ):
            stage = "verified"
            work_state = "completed"
            reason = (
                "native Evidence, Learning, and provenance Memory projections "
                "verified"
            )
            error = ""
        elif projectable_without_more_owner_input:
            status = (
                ledger.get("core_projection_status")
                if isinstance(ledger.get("core_projection_status"), dict)
                else {}
            )
            failed = {
                destination: detail
                for destination, detail in status.items()
                if isinstance(detail, dict) and not detail.get("ok")
            }
            if failed:
                stage = "projection_blocked"
                work_state = "blocked"
                reason = "one or more native core projections are incomplete"
                error = json.dumps(
                    failed, sort_keys=True, default=str
                )[:4000]
            else:
                stage = "native_projection"
                work_state = "active"
                reason = "native projection is still in progress"
                error = ""
        else:
            stage = "native_projection"
            work_state = "active"
            reason = "native projection registered"
            error = ""

    base = cognitive.integrated.INGEST_UPSTREAM.rstrip("/")
    status, payload = _json_post(
        base
        + "/api/ingest/artifacts/"
        + urllib.parse.quote(artifact_id, safe="")
        + "/workflow",
        {
            "stage": stage,
            "work_state": work_state,
            "reason": reason,
            "error": error,
            # last_delta_hash belongs to the input that triggered a recycle
            # pass. Projection verification must not overwrite it.
            "delta_hash": None,
            "projection_fingerprint": projection_fingerprint,
        },
        timeout=2.0,
    )
    return {
        "ok": status == 200 and bool(payload.get("ok")),
        "status": status,
        "stage": stage,
        "work_state": work_state,
        "response": payload,
    }


def _learning_register_job_isolated(job: dict) -> dict:
    """Project every artifact independently so one bad row cannot truncate a job."""
    artifacts = [
        item for item in (job.get("artifacts") or [])
        if isinstance(item, dict)
    ]
    registered = 0
    errors = []
    workflow_sync_errors = []
    for artifact in artifacts:
        workflow = (
            artifact.get("workflow")
            if isinstance(artifact.get("workflow"), dict)
            else {}
        )
        if str(workflow.get("work_state") or "") == "dead_letter":
            continue
        artifact_id = str(artifact.get("id") or "").strip()
        single = dict(job)
        single["artifacts"] = [artifact]
        try:
            registered += _learning_register_job(single)
            if artifact_id:
                ledger = INGEST_PROJECTION_STORE.artifact_state(artifact_id)
                workflow_sync = _sync_ingest_workflow_projection(
                    artifact,
                    ledger,
                )
                if not workflow_sync.get("ok"):
                    workflow_sync_errors.append(
                        {
                            "artifact_id": artifact_id,
                            "relative_path": artifact.get("relative_path"),
                            "error": "ingest_workflow_sync_failed",
                            "detail": workflow_sync,
                        }
                    )
                artifact_status = str(
                    artifact.get("status") or ""
                ).strip().upper()
                projectable = (
                    not artifact_status
                    or artifact_status == "APPROVED"
                    or (
                        artifact_status == "STAGED"
                        and str(
                            artifact.get("disposition") or ""
                        ).strip().upper()
                        == "AUTO_STAGE"
                    )
                )
                if (
                    projectable
                    and not ledger.get("core_projection_complete")
                    and not ledger.get("retired")
                ):
                    status = ledger.get("core_projection_status") or {}
                    failed = {
                        destination: detail
                        for destination, detail in status.items()
                        if not detail.get("ok")
                    }
                    errors.append(
                        {
                            "artifact_id": artifact_id,
                            "relative_path": artifact.get("relative_path"),
                            "error": "native_core_projection_incomplete",
                            "destinations": failed,
                        }
                    )
        except Exception as exc:
            errors.append(
                {
                    "artifact_id": artifact_id or None,
                    "relative_path": artifact.get("relative_path"),
                    "error": str(exc),
                }
            )
            print(
                f"[learning-fabric] isolated ingest projection failed "
                f"artifact={artifact_id}: {exc}",
                flush=True,
            )
    return {
        "attempted": len(artifacts),
        "registered": registered,
        "errors": errors,
        "workflow_sync_errors": workflow_sync_errors,
    }


def _is_folder_batch_finalize_route(route: str) -> bool:
    parts = [part for part in str(route or "").strip("/").split("/") if part]
    return (
        len(parts) == 5
        and parts[:3] == ["api", "ingest", "folder-batches"]
        and parts[4] == "finalize"
    )


def _is_scan_task_route(route: str) -> bool:
    parts = [part for part in str(route or "").strip("/").split("/") if part]
    return (
        len(parts) == 4
        and parts[:3] == ["api", "ingest", "scan-tasks"]
        and bool(parts[3])
    )


def _is_ingest_artifact_mutation_route(route: str) -> bool:
    parts = [part for part in str(route or "").strip("/").split("/") if part]
    return (
        len(parts) == 5
        and parts[:3] == ["api", "ingest", "artifacts"]
        and parts[4] in {
            "people", "approve", "reroute", "reject", "decision",
            "reanalyze", "recycle", "review-update",
        }
    )


def _capture_ingest_artifact_mutation(payload: dict) -> int:
    if isinstance(payload, dict):
        workflow = payload.get("workflow")
        if isinstance(workflow, dict):
            if workflow.get("recycle_started") is False:
                return 0
            if str(workflow.get("work_state") or "") == "dead_letter":
                return 0
            if str(workflow.get("stage") or "") == "recycle_limit_reached":
                return 0
    artifact = payload.get("artifact") if isinstance(payload, dict) else None
    if not isinstance(artifact, dict):
        return 0
    if artifact.get("metadata_changed") is False:
        return 0
    job_id = str(artifact.get("job_id") or "").strip()
    if not job_id:
        return 0
    status, detail = _json_get(
        cognitive.integrated.INGEST_UPSTREAM
        + "/api/ingest/jobs/"
        + urllib.parse.quote(job_id, safe=""),
        timeout=6.0,
    )
    if status != 200 or not isinstance(detail.get("job"), dict):
        return 0
    job = dict(detail["job"])
    job["artifacts"] = [artifact]
    return _learning_register_job_isolated(job)["registered"]


def _capture_ingest_artifact_mutation_async(payload: dict) -> None:
    def worker() -> None:
        try:
            _capture_ingest_artifact_mutation(payload)
        except Exception as exc:
            print(f"[ingest-projection] artifact mutation capture failed: {exc}", flush=True)

    threading.Thread(
        target=worker,
        name="msc-ingest-artifact-projection",
        daemon=True,
    ).start()


def _reproject_ingest_artifact(artifact_id: str) -> int:
    artifact_id = str(artifact_id or "").strip()
    if not artifact_id:
        return 0
    base = cognitive.integrated.INGEST_UPSTREAM
    status, detail = _json_get(
        base + "/api/ingest/artifacts/" + urllib.parse.quote(artifact_id, safe=""),
        timeout=6.0,
    )
    artifact = detail.get("artifact") if isinstance(detail, dict) else None
    if status != 200 or not isinstance(artifact, dict):
        return 0
    job_id = str(artifact.get("job_id") or "").strip()
    if not job_id:
        return 0
    job_status, job_detail = _json_get(
        base + "/api/ingest/jobs/" + urllib.parse.quote(job_id, safe=""),
        timeout=6.0,
    )
    job = job_detail.get("job") if isinstance(job_detail, dict) else None
    if job_status != 200 or not isinstance(job, dict):
        return 0
    projected = dict(job)
    projected["artifacts"] = [artifact]
    return _learning_register_job_isolated(projected)["registered"]


def _reproject_ingest_updates(updated: list[dict]) -> dict:
    """Reproject batch reanalysis results while fetching each source job once."""
    grouped: dict[str, set[str]] = {}
    fallback: set[str] = set()
    refs: set[str] = set()
    for item in updated:
        if not isinstance(item, dict):
            continue
        artifact_id = str(item.get("artifact_id") or "").strip()
        if not artifact_id:
            continue
        refs.add(artifact_id)
        job_id = str(item.get("job_id") or "").strip()
        if job_id:
            grouped.setdefault(job_id, set()).add(artifact_id)
        else:
            fallback.add(artifact_id)

    projected = 0
    errors: list[dict] = []
    base = cognitive.integrated.INGEST_UPSTREAM
    for job_id, artifact_ids in grouped.items():
        status, detail = _json_get(
            base + "/api/ingest/jobs/" + urllib.parse.quote(job_id, safe=""),
            timeout=8.0,
        )
        job = detail.get("job") if isinstance(detail, dict) else None
        if status != 200 or not isinstance(job, dict):
            errors.append({
                "job_id": job_id,
                "artifact_ids": sorted(artifact_ids),
                "error": "ingest_job_unavailable_for_reprojection",
                "status": status,
            })
            continue
        selected = [
            artifact
            for artifact in (job.get("artifacts") or [])
            if isinstance(artifact, dict)
            and str(artifact.get("id") or "").strip() in artifact_ids
        ]
        selected_ids = {
            str(artifact.get("id") or "").strip()
            for artifact in selected
        }
        missing = sorted(artifact_ids - selected_ids)
        if missing:
            errors.append({
                "job_id": job_id,
                "artifact_ids": missing,
                "error": "reanalyzed_artifacts_missing_from_job",
            })
        if selected:
            projected_job = dict(job)
            projected_job["artifacts"] = selected
            outcome = _learning_register_job_isolated(projected_job)
            projected += int(outcome.get("registered") or 0)
            for error in outcome.get("errors") or []:
                errors.append({"job_id": job_id, **error})

    for artifact_id in sorted(fallback):
        try:
            count = _reproject_ingest_artifact(artifact_id)
            projected += int(count or 0)
            if not count:
                errors.append({
                    "artifact_id": artifact_id,
                    "error": "artifact_reprojection_unavailable",
                })
        except Exception as exc:
            errors.append({
                "artifact_id": artifact_id,
                "error": str(exc),
            })

    return {
        "ok": not bool(errors),
        "attempted": len(refs),
        "projected": projected,
        "jobs_fetched": len(grouped),
        "fallback_artifacts": len(fallback),
        "errors": errors,
    }


def _reproject_ingest_updates_async(updated: list[dict]) -> None:
    rows = [dict(item) for item in updated if isinstance(item, dict)]
    if not rows:
        return

    def worker() -> None:
        result = _reproject_ingest_updates(rows)
        if result.get("errors"):
            print(
                "[learning-fabric] batch reanalysis reprojection completed "
                f"with {len(result['errors'])} error(s)",
                flush=True,
            )

    threading.Thread(
        target=worker,
        name="msc-ingest-batch-reprojection",
        daemon=True,
    ).start()


def _reproject_ingest_artifacts_async(artifact_ids: list[str]) -> None:
    refs = sorted({
        str(value or "").strip()
        for value in artifact_ids
        if str(value or "").strip()
    })
    if not refs:
        return

    def worker() -> None:
        for artifact_id in refs:
            try:
                _reproject_ingest_artifact(artifact_id)
            except Exception as exc:
                print(
                    f"[identity-fabric] ingest re-projection failed artifact={artifact_id}: {exc}",
                    flush=True,
                )

    threading.Thread(
        target=worker,
        name="msc-identity-ingest-reprojection",
        daemon=True,
    ).start()


def _reproject_identity_reference_async(reference: str) -> None:
    # A new display name or alias is not authorization to reattribute old
    # records. Scoped reference validation is a separate explicit operation.
    return None


def capture_ingest_jobs(job_ids: list[str]) -> dict:
    refs = []
    seen = set()
    for raw in job_ids or []:
        job_id = str(raw or "").strip()
        if not job_id or job_id in seen:
            continue
        seen.add(job_id)
        refs.append(job_id)
        if len(refs) > 100:
            raise ValueError("at most 100 ingest jobs may be captured per request")

    projected = 0
    errors: list[dict] = []
    base = cognitive.integrated.INGEST_UPSTREAM.rstrip("/")
    for job_id in refs:
        status, detail = _json_get(
            base
            + "/api/ingest/jobs/"
            + urllib.parse.quote(job_id, safe=""),
            timeout=8.0,
        )
        job = detail.get("job") if isinstance(detail, dict) else None
        if status != 200 or not isinstance(job, dict):
            errors.append(
                {
                    "job_id": job_id,
                    "error": "ingest_job_unavailable_for_capture",
                    "status": status,
                }
            )
            continue
        outcome = _learning_register_job_isolated(job)
        projected += int(outcome.get("registered") or 0)
        for error in outcome.get("errors") or []:
            errors.append({"job_id": job_id, **error})
        for error in outcome.get("workflow_sync_errors") or []:
            errors.append({"job_id": job_id, **error})
        try:
            _notify_ingest_job(job)
        except Exception:
            pass

    return {
        "ok": not bool(errors),
        "schema": "MSC-INGEST-MASTER-CAPTURE-1.0",
        "jobs_requested": len(refs),
        "jobs_captured": len(refs) - len({
            str(item.get("job_id") or "")
            for item in errors
            if item.get("job_id")
        }),
        "artifact_projection_successes": projected,
        "errors": errors,
    }


def _capture_ingest_sources(route: str, payload: dict) -> int:
    """Project completed ingest jobs into Learning Fabric provenance."""
    registered = 0
    if route == "/api/ingest/upload" or _is_folder_batch_finalize_route(route):
        job = payload.get("job")
        if isinstance(job, dict):
            registered += _learning_register_job_isolated(job)["registered"]
        return registered
    if route == "/api/ingest/scan":
        for item in payload.get("processed") or []:
            if not isinstance(item, dict):
                continue
            job_id = str(item.get("job_id") or "")
            if not job_id:
                continue
            status, detail = _json_get(
                cognitive.integrated.INGEST_UPSTREAM + "/api/ingest/jobs/" + urllib.parse.quote(job_id, safe=""),
                timeout=6.0,
            )
            if status == 200 and isinstance(detail.get("job"), dict):
                registered += _learning_register_job_isolated(
                    detail["job"]
                )["registered"]
    return registered


def _capture_ingest_sources_async(route: str, payload: dict) -> None:
    def worker() -> None:
        try:
            _capture_ingest_sources(route, payload)
        except Exception as exc:
            print(f"[learning-fabric] ingest source capture failed: {exc}", flush=True)

    threading.Thread(target=worker, name="msc-learning-ingest-capture", daemon=True).start()


def _capture_completed_scan_task(payload: dict) -> int:
    task = payload.get("task") if isinstance(payload, dict) else None
    if not isinstance(task, dict) or str(task.get("status") or "").lower() != "completed":
        return 0
    result = task.get("result")
    if not isinstance(result, dict):
        return 0
    return _capture_ingest_sources("/api/ingest/scan", result)


def _capture_completed_scan_task_async(payload: dict) -> None:
    def worker() -> None:
        try:
            _capture_completed_scan_task(payload)
        except Exception as exc:
            print(f"[learning-fabric] completed scan capture failed: {exc}", flush=True)

    threading.Thread(target=worker, name="msc-learning-scan-task-capture", daemon=True).start()


def _learning_memory_kind(feature_type: str) -> str:
    value = str(feature_type or "").strip().lower()
    if any(token in value for token in ("procedure", "skill", "workflow")):
        return "procedural"
    if any(token in value for token in ("timeline", "temporal", "date", "sequence")):
        return "temporal"
    if any(token in value for token in ("relationship", "relational", "social")):
        return "relational"
    if any(token in value for token in ("episode", "outcome", "experience", "event")):
        return "episodic"
    return "semantic"


def archive_materialized_learning_observation(
    observation_id: str,
    *,
    reason: str,
) -> dict:
    observation_id = str(observation_id or "").strip()
    if not observation_id:
        return {"ok": True, "archived": 0}
    memories = cognitive.integrated.MEMORY_STORE.by_source_refs(
        source_kind="learning_observation",
        source_refs=[observation_id],
        include_archived=False,
        limit=100,
    )
    archived = 0
    for memory in memories:
        memory_id = str(memory.get("memory_id") or "").strip()
        if not memory_id:
            continue
        cognitive.integrated.MEMORY_STORE.archive(memory_id)
        archived += 1
    return {
        "ok": True,
        "observation_id": observation_id,
        "archived": archived,
        "reason": str(reason or "")[:300],
    }


def archive_materialized_learning_source(
    source_id: str,
    *,
    reason: str,
) -> dict:
    source_id = str(source_id or "").strip()
    if not source_id:
        return {"ok": True, "observations_seen": 0, "archived": 0}
    offset = 0
    page_size = 1000
    archived = 0
    while True:
        rows = LEARNING_STORE.list_observations(
            source_id=source_id,
            limit=page_size,
            offset=offset,
        )
        if not rows:
            break
        for observation in rows:
            result = archive_materialized_learning_observation(
                observation.get("observation_id"),
                reason=reason,
            )
            archived += int(result.get("archived") or 0)
        offset += len(rows)
        if len(rows) < page_size:
            break
    return {
        "ok": True,
        "source_id": source_id,
        "observations_seen": offset,
        "archived": archived,
        "reason": str(reason or "")[:300],
    }


NON_MEMORY_LEARNING_FEATURES = {
    "artifact.content_structure",
    "system.definition_candidate",
}



def _system_adapter_id(system_id: str) -> str:
    base = re.sub(
        r"[^a-z0-9]+",
        "-",
        str(system_id or "").strip().lower(),
    ).strip("-")
    return ("system-" + base)[:64].rstrip("-")


def _system_runtime_item(
    item: dict,
    *,
    adapter_status: dict[str, dict] | None = None,
    adapter_inventory_available: bool = False,
) -> dict:
    result = dict(item or {})
    active = str(result.get("activation_status") or "") == "active"
    targets = {
        str(value or "").strip().lower()
        for value in (result.get("activation_targets") or [])
        if str(value or "").strip()
    }
    endpoint = str(result.get("executable_endpoint") or "").strip()
    adapter_id = _system_adapter_id(str(result.get("system_id") or ""))
    adapter = (adapter_status or {}).get(adapter_id)
    result["ingest_adapter_id"] = adapter_id
    result["ingest_adapter"] = adapter
    if not active:
        result["runtime_status"] = "inactive"
    elif "ingest" not in targets:
        result["runtime_status"] = "active_definition"
    elif not endpoint:
        result["runtime_status"] = "active_definition_no_endpoint"
    elif not adapter_inventory_available:
        result["runtime_status"] = "runtime_verification_unavailable"
    elif (
        isinstance(adapter, dict)
        and adapter.get("enabled") is True
        and adapter.get("configured") is True
    ):
        # Configured/enabled is not proof that the reviewed target is the
        # same as the peer's current route. Report mismatch as failed
        # registration rather than claim the intended integration is running.
        result["runtime_status"] = (
            "running" if adapter.get("endpoint") == endpoint else "ingest_registration_failed"
        )
    elif isinstance(adapter, dict):
        result["runtime_status"] = "ingest_adapter_unconfigured"
    else:
        result["runtime_status"] = "ingest_registration_failed"
    return result


def _system_requires_ingest_inventory(item: dict) -> bool:
    """Only an active executable Ingest integration needs peer inventory."""
    return (
        str(item.get("activation_status") or "") == "active"
        and "ingest" in {
            str(value or "").strip().lower()
            for value in (item.get("activation_targets") or [])
        }
        and bool(str(item.get("executable_endpoint") or "").strip())
    )


def _verified_ingest_adapter_inventory(status: int, payload: dict) -> tuple[bool, dict]:
    """Do not turn an incomplete or ambiguous peer reply into running evidence."""
    if status != 200 or not isinstance(payload, dict) or payload.get("ok") is not True:
        return False, {}
    adapters = payload.get("adapters")
    if not isinstance(adapters, list):
        return False, {}
    adapter_map = {}
    for item in adapters:
        if not isinstance(item, dict):
            return False, {}
        adapter_id = item.get("adapter_id")
        if not isinstance(adapter_id, str) or not adapter_id.strip() or adapter_id in adapter_map:
            return False, {}
        adapter_map[adapter_id] = item
    return True, adapter_map


def _system_registry_runtime_state(limit: int = 200) -> dict:
    state = SYSTEM_REGISTRY.state(limit=limit)
    items = [item for item in (state.get("systems") or []) if isinstance(item, dict)]
    # Local/inactive definitions are observable without waiting on an unrelated
    # unavailable peer. The peer read is a bounded enrichment, not authorization.
    checked = any(_system_requires_ingest_inventory(item) for item in items)
    status, payload = (0, {})
    if checked:
        status, payload = _json_get(
            cognitive.integrated.INGEST_UPSTREAM.rstrip("/") + "/api/ingest/adapters",
            timeout=2.0,
        )
    verified, adapter_map = _verified_ingest_adapter_inventory(status, payload)
    systems = [
        _system_runtime_item(
            item,
            adapter_status=adapter_map,
            adapter_inventory_available=verified,
        )
        for item in items
    ]
    summary = dict(state.get("summary") or {})
    summary["running"] = sum(
        1 for item in systems if item.get("runtime_status") == "running"
    )
    summary["activation_errors"] = sum(
        1
        for item in systems
        if item.get("runtime_status")
        in {"ingest_registration_failed", "ingest_adapter_unconfigured"}
    )
    summary["active_definitions"] = sum(
        1
        for item in systems
        if str(item.get("runtime_status") or "").startswith("active_definition")
    )
    return {
        **state,
        "systems": systems,
        "summary": summary,
        "ingest_adapter_inventory_checked": checked,
        "ingest_adapter_inventory_available": verified,
    }


def _system_registry_review(
    system_id: str,
    action: str,
    *,
    actor: str,
    note: str = "",
) -> dict:
    item = SYSTEM_REGISTRY.get(system_id)
    observation_id = str(item.get("learning_observation_id") or "").strip()
    if not observation_id:
        raise ValueError("system candidate is missing its Learning observation")
    normalized = str(action or "").strip().lower()
    mapping = {
        "approve": "approved",
        "approved": "approved",
        "confirm": "approved",
        "reject": "rejected",
        "rejected": "rejected",
        "outdated": "outdated",
    }
    review_state = mapping.get(normalized)
    if review_state is None:
        raise ValueError("action must be approve, reject, or outdated")
    observation = LEARNING_STORE.review_observation(
        observation_id,
        review_state,
        actor,
        note=note,
    )
    materialization = None
    if review_state == "approved":
        materialization = materialize_approved_learning_observation(observation)
    registry_item = SYSTEM_REGISTRY.apply_learning_review(
        observation_id,
        review_state,
        actor=actor,
        note=note,
    )
    artifact_id = str((registry_item or item).get("source_artifact_id") or "")
    if artifact_id:
        ledger = INGEST_PROJECTION_STORE.artifact_state(artifact_id)
        evidence = ledger.get("evidence") if isinstance(ledger, dict) else None
        fingerprint = (
            evidence.get("fingerprint")
            if isinstance(evidence, dict) and evidence.get("fingerprint")
            else "system:" + artifact_id
        )
        status = {
            "confirmed": "confirmed",
            "rejected": "rejected",
            "outdated": "outdated",
        }.get(str((registry_item or {}).get("status") or ""), "pending_owner_review")
        INGEST_PROJECTION_STORE.record_projection(
            artifact_id,
            "system_registry",
            status,
            fingerprint=fingerprint,
            detail={
                "system_id": (registry_item or item).get("system_id"),
                "system_kind": (registry_item or item).get("system_kind"),
                "title": (registry_item or item).get("title"),
                "learning_observation_id": observation_id,
                "owner_review_required": status == "pending_owner_review",
                "raw_source_embedded": False,
                "secret_values_embedded": False,
            },
        )
    return {
        "ok": True,
        "system": registry_item or SYSTEM_REGISTRY.get(system_id),
        "observation": observation,
        "materialization": materialization,
    }


def _system_registry_activation(
    system_id: str,
    *,
    active: bool,
    targets: list[str],
    actor: str,
    note: str = "",
) -> dict:
    item = SYSTEM_REGISTRY.set_activation(
        system_id,
        active=active,
        targets=targets,
        actor=actor,
        note=note,
    )
    integrations: list[dict] = []
    adapter_id = _system_adapter_id(str(item.get("system_id") or ""))
    if not active:
        status, payload = _json_delete(
            cognitive.integrated.INGEST_UPSTREAM.rstrip("/")
            + "/api/ingest/adapters/"
            + urllib.parse.quote(adapter_id, safe=""),
            timeout=8.0,
        )
        integrations.append(
            {
                "target": "ingest",
                "status": (
                    "disabled"
                    if status == 200 and isinstance(payload, dict)
                    and payload.get("ok")
                    else "not_registered"
                    if status == 404
                    else "disable_failed"
                ),
                "http_status": status,
                "error": None
                if status in {200, 404}
                else payload,
            }
        )
        world = cognitive.integrated.WORLD_STORE.observe(
            kind="system",
            name=str(item.get("title") or item.get("system_id")),
            state={
                "system_id": item.get("system_id"),
                "system_kind": item.get("system_kind"),
                "activation_status": "inactive",
                "activation_targets": [],
                "source_project": item.get("source_project"),
                "relative_path": item.get("relative_path"),
                "runtime_status": "inactive",
            },
            confidence=1.0,
            salience=0.72,
            source_kind="system_registry",
            source_ref=str(item.get("system_id") or ""),
            entity_id="system-registry:" + str(item.get("system_id") or ""),
        )
        integrations.append({
            "target": "cognitive_fabrics",
            "status": "deactivated",
            "entity_id": (world.get("entity") or {}).get("entity_id")
            if isinstance(world, dict) else None,
        })
    if active and "cognitive_fabrics" in item.get("activation_targets", []):
        cognitive.integrated.FABRIC_STORE.pulse(
            "system-registry",
            "cognitive",
            strength=0.75,
            kind="owner-activated-system",
            payload={
                "system_id": item.get("system_id"),
                "system_kind": item.get("system_kind"),
                "title": item.get("title"),
            },
        )
        world = cognitive.integrated.WORLD_STORE.observe(
            kind="system",
            name=str(item.get("title") or item.get("system_id")),
            state={
                "system_id": item.get("system_id"),
                "system_kind": item.get("system_kind"),
                "activation_status": item.get("activation_status"),
                "activation_targets": item.get("activation_targets"),
                "source_project": item.get("source_project"),
                "relative_path": item.get("relative_path"),
                "runtime_status": item.get("runtime_status"),
            },
            confidence=1.0,
            salience=0.78,
            source_kind="system_registry",
            source_ref=str(item.get("system_id") or ""),
            entity_id="system-registry:" + str(item.get("system_id") or ""),
        )
        integrations.append({
            "target": "cognitive_fabrics",
            "status": "registered",
            "entity_id": (world.get("entity") or {}).get("entity_id")
            if isinstance(world, dict) else None,
        })
    if active and "ingest" in item.get("activation_targets", []):
        endpoint = str(item.get("executable_endpoint") or "").strip()
        if endpoint:
            system_route = "system/" + adapter_id
            status, payload = _json_post(
                cognitive.integrated.INGEST_UPSTREAM.rstrip("/") + "/api/ingest/adapters",
                {
                    "adapter_id": adapter_id,
                    "title": str(item.get("title") or item.get("system_id")),
                    "endpoint": endpoint,
                    "domains": [],
                    "route_prefixes": [system_route],
                    "description": (
                        "Owner-activated System Registry endpoint for "
                        + str(item.get("system_kind") or "system")
                        + ". Artifacts must be explicitly routed to "
                        + system_route
                        + "; this adapter never hijacks a built-in domain."
                    ),
                    "enabled": True,
                },
                timeout=8.0,
            )
            integrations.append({
                "target": "ingest",
                "status": "running" if status in {200, 201} and payload.get("ok") else "registration_failed",
                "http_status": status,
                "adapter": payload.get("adapter") if isinstance(payload, dict) else None,
                "route_prefix": system_route,
                "error": None if status in {200, 201} else payload,
            })
        else:
            integrations.append({
                "target": "ingest",
                "status": "registered_no_executable_endpoint",
                "detail": (
                    "Definition is activated and visible to MSC, but no HTTP endpoint "
                    "was discovered. Historical source code is not auto-executed."
                ),
            })
    return {"ok": True, "system": SYSTEM_REGISTRY.get(system_id), "integrations": integrations}


def materialize_approved_learning_observation(
    observation: dict,
) -> dict:
    """Project an owner-approved Learning observation into native cognition."""
    if str(observation.get("review_state") or "") != "approved":
        return {"ok": True, "materialized": False, "reason": "not_approved"}

    observation_id = str(observation.get("observation_id") or "").strip()
    source_id = str(observation.get("source_id") or "").strip()
    if not observation_id or not source_id:
        raise ValueError("approved observation is missing provenance identity")
    source = LEARNING_STORE.get_source(source_id)
    feature_type = str(observation.get("feature_type") or "learning.observation")
    growth_migration = None
    context_migration = None
    sirius_migration = None
    if feature_type == "learning_thor.growth_telemetry_artifact":
        growth_migration = materialize_learning_thor_growth_observation(
            observation,
            source=source,
            migration_store=MIGRATION_STORE,
            growth_engine=RELATIONAL_GROWTH,
            actor="owner-admin",
        )
    if feature_type == "learning_thor.longitudinal_report_artifact":
        context_migration = materialize_learning_thor_longitudinal_report(
            observation,
            source=source,
            migration_store=MIGRATION_STORE,
            relational_store=RELATIONAL_STORE,
            actor="owner-admin",
        )
        return {
            "ok": bool(context_migration.get("ok", True)),
            "materialized": bool(context_migration.get("materialized")),
            "deduplicated": bool(context_migration.get("deduplicated")),
            "observation_id": observation_id,
            "memory": None,
            "world": None,
            "growth_migration": None,
            "context_migration": context_migration,
            "sirius_migration": None,
        }
    if feature_type == "learning_thor.sirius_behavioral_envelope_artifact":
        sirius_migration = materialize_learning_thor_sirius_observation(
            observation,
            source=source,
            migration_store=MIGRATION_STORE,
            growth_engine=RELATIONAL_GROWTH,
            actor="owner-admin",
        )
    if feature_type in NON_MEMORY_LEARNING_FEATURES:
        return {
            "ok": True,
            "materialized": False,
            "reason": "reviewed_structural_candidate_not_memory",
            "observation_id": observation_id,
            "feature_type": feature_type,
        }
    kind = _learning_memory_kind(feature_type)

    existing = cognitive.integrated.MEMORY_STORE.by_source_refs(
        source_kind="learning_observation",
        source_refs=[observation_id],
        kind=kind,
        limit=5,
    )
    memory = existing[0] if existing else None
    if memory is None:
        value = observation.get("value")
        content = json.dumps(
            {
                "feature_type": feature_type,
                "value": value,
                "learning_source_id": source_id,
                "learning_source_kind": source.get("source_kind"),
                "learning_source_ref": source.get("source_ref"),
                "review_state": "approved",
            },
            ensure_ascii=False,
            sort_keys=True,
            default=str,
        )
        if len(content) > 30000:
            content = content[:29900] + "…"
        subject_value = (
            value.get("relative_path")
            if isinstance(value, dict) and value.get("relative_path")
            else feature_type
        )
        encoded = cognitive.integrated.MEMORY_STORE.encode(
            kind=kind,
            subject=f"Approved learning: {subject_value}",
            content=content,
            tags=[
                "learning",
                "approved",
                feature_type,
                str(source.get("source_kind") or ""),
                str((source.get("metadata") or {}).get("domain") or ""),
            ],
            importance=0.72,
            confidence=float(observation.get("confidence") or 0.7),
            source_kind="learning_observation",
            source_ref=observation_id,
            person_ref=source.get("person_id"),
        )
        memory = encoded.get("memory")

    # World projection remains review-visible but is not auto-materialized here.
    # WorldModelStore currently has no retraction lifecycle, so creating an
    # entity here would make later rejected/outdated Learning irreversible.
    world = None

    artifact_id = (
        str(source.get("source_ref") or "").strip()
        if source.get("source_kind") == "ingest_artifact"
        else ""
    )
    if artifact_id and memory:
        ledger = INGEST_PROJECTION_STORE.artifact_state(artifact_id)
        evidence = ledger.get("evidence") if isinstance(ledger, dict) else None
        fingerprint = (
            evidence.get("fingerprint")
            if isinstance(evidence, dict) and evidence.get("fingerprint")
            else "learning:" + observation_id
        )
        INGEST_PROJECTION_STORE.record_projection(
            artifact_id,
            "approved_learning_memory",
            "stored",
            fingerprint=fingerprint,
            detail={
                "observation_id": observation_id,
                "memory_id": memory.get("memory_id"),
                "memory_kind": kind,
                "world_entity_id": None,
                "owner_reviewed": True,
                "reversible": True,
            },
        )

    return {
        "ok": True,
        "materialized": True,
        "deduplicated": bool(existing),
        "observation_id": observation_id,
        "memory": memory,
        "world": world,
        "growth_migration": growth_migration,
        "context_migration": context_migration,
        "sirius_migration": sirius_migration,
    }


def materialize_approved_learning(limit: int = 0) -> dict:
    requested_limit = int(limit)
    if requested_limit < 0:
        raise ValueError("limit must be zero or greater")
    remaining = requested_limit if requested_limit > 0 else None
    page_size = 1000
    offset = 0
    materialized = 0
    deduplicated = 0
    errors = []
    inventory_complete = False

    while remaining is None or remaining > 0:
        request_limit = (
            page_size
            if remaining is None
            else min(page_size, remaining)
        )
        rows = LEARNING_STORE.list_observations(
            review_state="approved",
            source_kind="ingest_artifact",
            limit=request_limit,
            offset=offset,
        )
        if not rows:
            inventory_complete = True
            break
        for observation in rows:
            try:
                result = materialize_approved_learning_observation(observation)
                if result.get("materialized"):
                    materialized += 1
                if result.get("deduplicated"):
                    deduplicated += 1
            except Exception as exc:
                errors.append(
                    {
                        "observation_id": observation.get("observation_id"),
                        "error": str(exc),
                    }
                )
        offset += len(rows)
        if remaining is not None:
            remaining -= len(rows)
        if len(rows) < request_limit:
            inventory_complete = True
            break

    return {
        "ok": not bool(errors),
        "requested_limit": requested_limit,
        "unbounded": requested_limit == 0,
        "inventory_complete": inventory_complete,
        "observations_seen": offset,
        "materialized": materialized,
        "deduplicated": deduplicated,
        "errors": errors,
    }


def learning_sync_ingest(
    limit: int = 0,
    *,
    refresh_analysis: bool = False,
) -> dict:
    """Backfill native ingest projections, optionally refreshing extraction first."""
    requested_limit = int(limit)
    max_jobs = None if requested_limit <= 0 else max(1, min(requested_limit, 100000))
    base = cognitive.integrated.INGEST_UPSTREAM.rstrip("/")
    reanalysis = None
    if refresh_analysis:
        reanalyze_limit = requested_limit if requested_limit > 0 else 0
        reanalyze_status, reanalysis = _json_post(
            base + "/api/ingest/reanalyze",
            {"limit": reanalyze_limit},
            timeout=900.0,
        )
        if reanalyze_status != 200 or not isinstance(reanalysis, dict):
            return {
                "ok": False,
                "schema": "MSC-LEARNING-INGEST-SYNC-1.1",
                "error": "ingest_reanalysis_failed",
                "status": reanalyze_status,
                "detail": reanalysis,
                "refresh_analysis_requested": True,
                "jobs_seen": 0,
                "jobs_inspected": 0,
                "artifact_projection_attempts": 0,
                "artifact_projection_successes": 0,
                "artifact_projection_failures": 1,
                "sources_registered": 0,
                "errors": [{"error": "ingest_reanalysis_failed"}],
                "inventory_complete": False,
                "authoritative_writes_performed": False,
            }
    page_size = min(500, max_jobs or 500)
    offset = 0
    expected_total: int | None = None
    seen_job_ids: set[str] = set()
    attempted = 0
    registered = 0
    inspected = 0
    errors = [
        {"stage": "reanalyze", **item}
        for item in (
            reanalysis.get("errors") or []
            if isinstance(reanalysis, dict)
            else []
        )
        if isinstance(item, dict)
    ]
    pagination_complete = False

    for _page in range(1000):
        remaining = (
            max_jobs - len(seen_job_ids)
            if max_jobs is not None
            else page_size
        )
        if max_jobs is not None and remaining <= 0:
            break
        request_limit = min(page_size, remaining) if max_jobs is not None else page_size
        status, payload = _json_get(
            base
            + "/api/ingest/jobs?limit="
            + str(request_limit)
            + "&offset="
            + str(offset),
            timeout=8.0,
        )
        if status != 200 or not isinstance(payload, dict):
            return {
                "ok": False,
                "schema": "MSC-LEARNING-INGEST-SYNC-1.1",
                "error": "ingest_inventory_unavailable",
                "status": status,
                "detail": payload,
                "jobs_seen": len(seen_job_ids),
                "jobs_inspected": inspected,
                "artifact_projection_attempts": attempted,
                "artifact_projection_successes": registered,
                "artifact_projection_failures": len(errors),
                "sources_registered": registered,
                "errors": errors,
                "inventory_complete": False,
                "authoritative_writes_performed": False,
            }

        jobs = payload.get("jobs") if isinstance(payload.get("jobs"), list) else []
        try:
            reported_total = int(payload.get("total"))
        except (TypeError, ValueError):
            reported_total = None
        if reported_total is not None:
            expected_total = (
                max(0, reported_total)
                if expected_total is None
                else max(expected_total, max(0, reported_total))
            )

        for item in jobs:
            if not isinstance(item, dict):
                continue
            job_id = str(item.get("id") or "").strip()
            if not job_id or job_id in seen_job_ids:
                continue
            seen_job_ids.add(job_id)
            detail_status, detail = _json_get(
                base
                + "/api/ingest/jobs/"
                + urllib.parse.quote(job_id, safe=""),
                timeout=8.0,
            )
            if detail_status != 200 or not isinstance(detail.get("job"), dict):
                errors.append({"job_id": job_id, "status": detail_status})
                continue
            inspected += 1
            outcome = _learning_register_job_isolated(detail["job"])
            attempted += int(outcome.get("attempted") or 0)
            registered += int(outcome.get("registered") or 0)
            for error in outcome.get("errors") or []:
                errors.append({"job_id": job_id, **error})

        next_offset = payload.get("next_offset")
        if next_offset is None:
            if expected_total is None:
                # Compatibility with older ingest nodes: one unpaged response
                # is complete only when it returned fewer than the requested
                # page size.
                pagination_complete = len(jobs) < request_limit
            else:
                pagination_complete = len(seen_job_ids) == expected_total
            break
        try:
            next_value = int(next_offset)
        except (TypeError, ValueError):
            next_value = -1
        if next_value <= offset:
            errors.append({
                "error": "ingest_job_pagination_stalled",
                "offset": offset,
                "next_offset": next_offset,
            })
            break
        offset = next_value
    else:
        errors.append({"error": "ingest_job_page_limit_exceeded"})

    if max_jobs is not None and len(seen_job_ids) >= max_jobs:
        pagination_complete = (
            expected_total is not None
            and len(seen_job_ids) >= expected_total
        )

    if max_jobs is None and expected_total is not None and not pagination_complete:
        errors.append({
            "error": "ingest_job_inventory_incomplete",
            "jobs_seen": len(seen_job_ids),
            "jobs_expected": expected_total,
        })

    return {
        "ok": not bool(errors),
        "schema": "MSC-LEARNING-INGEST-SYNC-1.1",
        "refresh_analysis_requested": bool(refresh_analysis),
        "reanalysis": reanalysis,
        "jobs_seen": len(seen_job_ids),
        "jobs_available": expected_total,
        "jobs_inspected": inspected,
        "inventory_complete": pagination_complete,
        "artifact_projection_attempts": attempted,
        "artifact_projection_successes": registered,
        "artifact_projection_failures": len(errors),
        "sources_registered": registered,
        "errors": errors,
        "authoritative_writes_performed": False,
    }

def native_ingest_reconcile(limit: int = 0) -> dict:
    """Idempotently repair native ingest projections and report residual gaps."""
    before = INGEST_PROJECTION_STORE.state(limit=1)
    result = learning_sync_ingest(limit)
    approved_materialization = materialize_approved_learning(limit=0)
    after = INGEST_PROJECTION_STORE.state(limit=1)
    before_summary = (
        before.get("summary") if isinstance(before.get("summary"), dict) else {}
    )
    after_summary = (
        after.get("summary") if isinstance(after.get("summary"), dict) else {}
    )
    return {
        "ok": bool(result.get("ok")) and bool(approved_materialization.get("ok")),
        "schema": "MSC-NATIVE-INGEST-RECONCILE-1.0",
        "jobs_seen": result.get("jobs_seen", 0),
        "jobs_inspected": result.get("jobs_inspected", 0),
        "jobs_available": result.get("jobs_available"),
        "inventory_complete": result.get("inventory_complete", False),
        "artifact_projection_attempts": result.get(
            "artifact_projection_attempts",
            result.get("sources_registered", 0),
        ),
        "artifact_projection_successes": result.get(
            "artifact_projection_successes",
            result.get("sources_registered", 0),
        ),
        "artifact_projection_failures": result.get(
            "artifact_projection_failures",
            len(result.get("errors") or []),
        ),
        "errors": (result.get("errors") or []) + (
            approved_materialization.get("errors") or []
        ),
        "approved_learning_materialization": approved_materialization,
        "before": before_summary,
        "after": after_summary,
        "repaired_core_complete": max(
            0,
            int(after_summary.get("core_complete") or 0)
            - int(before_summary.get("core_complete") or 0),
        ),
        "remaining_core_incomplete": int(
            after_summary.get("core_incomplete") or 0
        ),
        "authoritative_semantic_promotion_performed": False,
    }


def notification_router() -> NotificationRouter:
    global _NOTIFICATION_ROUTER
    if _NOTIFICATION_ROUTER is None:
        state_path = cognitive.integrated.master.STATE_DIR / "notification-fabric.json"
        _NOTIFICATION_ROUTER = NotificationRouter(
            state_path,
            lambda payload: connector_admin_request("POST", "/internal/notifications", payload),
        )
    return _NOTIFICATION_ROUTER


def _emit_async(**kwargs) -> None:
    def worker() -> None:
        try:
            notification_router().emit(**kwargs)
        except Exception as exc:
            print(f"[notification-fabric] emit failed: {exc}", flush=True)
    threading.Thread(target=worker, name="msc-notification-emit", daemon=True).start()


def _ingest_job_notification(job: dict, *, fallback_name: str = "Ingest item") -> dict | None:
    if not isinstance(job, dict):
        return None
    job_id = str(job.get("id") or "")
    if not job_id:
        return None
    disposition = str(job.get("disposition") or "").upper()
    summary = job.get("summary") if isinstance(job.get("summary"), dict) else {}
    if not summary and isinstance(job.get("summary_json"), dict):
        summary = job.get("summary_json")
    source_name = str(job.get("source_name") or fallback_name)

    if disposition == "REVIEW_REQUIRED":
        count = summary.get("review_required_count")
        body = f"{source_name} requires owner review" + (
            f" for {count} artifact(s)." if count is not None else "."
        )
        return {
            "event_type": "ingest.review_required",
            "severity": "attention",
            "title": "Ingest review required",
            "body": body,
            "entity_ref": f"job:{job_id}",
            "payload": {
                "job_id": job_id,
                "source_name": source_name,
                "disposition": disposition,
            },
            "dedupe_key": f"ingest.job.{job_id}",
            "dedupe_value": disposition,
        }
    if disposition == "QUARANTINE":
        count = summary.get("quarantine_count")
        body = f"{source_name} was quarantined" + (
            f" with {count} artifact(s)." if count is not None else "."
        )
        return {
            "event_type": "ingest.quarantined",
            "severity": "warning",
            "title": "Ingest item quarantined",
            "body": body,
            "entity_ref": f"job:{job_id}",
            "payload": {
                "job_id": job_id,
                "source_name": source_name,
                "disposition": disposition,
            },
            "dedupe_key": f"ingest.job.{job_id}",
            "dedupe_value": disposition,
        }
    return None


def _notify_ingest_job(job: dict, *, fallback_name: str = "Ingest item") -> bool:
    notice = _ingest_job_notification(job, fallback_name=fallback_name)
    if not notice:
        return False
    _emit_async(**notice)
    return True


def _notify_completed_scan_task(payload: dict) -> int:
    task = payload.get("task") if isinstance(payload, dict) else None
    if not isinstance(task, dict) or str(task.get("status") or "").lower() != "completed":
        return 0
    result = task.get("result")
    if not isinstance(result, dict):
        return 0

    notified = 0
    for item in result.get("processed") or []:
        if not isinstance(item, dict):
            continue
        job_id = str(item.get("job_id") or "")
        if not job_id:
            continue
        status, detail = _json_get(
            cognitive.integrated.INGEST_UPSTREAM
            + "/api/ingest/jobs/"
            + urllib.parse.quote(job_id, safe=""),
            timeout=6.0,
        )
        if status == 200 and isinstance(detail.get("job"), dict):
            if _notify_ingest_job(
                detail["job"],
                fallback_name=str(item.get("source") or "Ingest scan"),
            ):
                notified += 1
    return notified


def _notify_completed_scan_task_async(payload: dict) -> None:
    def worker() -> None:
        try:
            _notify_completed_scan_task(payload)
        except Exception as exc:
            print(f"[notification-fabric] completed scan notification failed: {exc}", flush=True)

    threading.Thread(
        target=worker,
        name="msc-notification-ingest-scan-task",
        daemon=True,
    ).start()


def _host_notification_monitor(stop: threading.Event) -> None:
    """Translate durable updater/deployer fault state into deduplicated alerts."""
    router = notification_router()
    update_root = cognitive.integrated.UPDATE_STATE_DIR
    while not stop.is_set():
        try:
            checker = cognitive.integrated._read_json(update_root / "update-status.json") or {}
            deploy = cognitive.integrated._read_json(update_root / "deploy-state.json") or {}

            checker_status = str(checker.get("status") or "").upper()
            checker_value = ":".join([
                checker_status,
                str(checker.get("local_sha") or ""),
                str(checker.get("approved_sha") or ""),
                str(checker.get("detail") or ""),
            ])
            if checker_status in {"ERROR", "DIVERGED", "BLOCKED_DIRTY"}:
                severity = "critical" if checker_status == "ERROR" else "warning"
                title = {
                    "ERROR": "MSC update failed",
                    "DIVERGED": "MSC update channel diverged",
                    "BLOCKED_DIRTY": "MSC automatic update blocked",
                }[checker_status]
                router.emit(
                    event_type=f"update.{checker_status.lower()}",
                    severity=severity,
                    title=title,
                    body=str(checker.get("detail") or checker_status),
                    entity_ref="runtime:update",
                    payload={"status": checker_status, "local_sha": checker.get("local_sha"), "approved_sha": checker.get("approved_sha")},
                    dedupe_key="runtime.update.problem",
                    dedupe_value=checker_value,
                )
            elif checker_status:
                router.remember("runtime.update.problem", checker_value)

            deploy_status = str(deploy.get("status") or "").upper()
            deploy_value = ":".join([
                deploy_status,
                str(deploy.get("deployed_sha") or ""),
                str(deploy.get("deployed_at_utc") or ""),
            ])
            if deploy_status in {"ROLLED_BACK", "ROLLBACK_UNHEALTHY"}:
                router.emit(
                    event_type="deployment.rollback_unhealthy" if deploy_status == "ROLLBACK_UNHEALTHY" else "deployment.rolled_back",
                    severity="critical" if deploy_status == "ROLLBACK_UNHEALTHY" else "warning",
                    title="MSC rollback unhealthy" if deploy_status == "ROLLBACK_UNHEALTHY" else "MSC deployment rolled back",
                    body=("Deployment failed and rollback did not restore Master health." if deploy_status == "ROLLBACK_UNHEALTHY"
                          else "A deployment failed; MSC restored the previous tested runtime."),
                    entity_ref="runtime:deployment",
                    payload={"status": deploy_status, "deployed_sha": deploy.get("deployed_sha")},
                    dedupe_key="runtime.deployment.problem",
                    dedupe_value=deploy_value,
                )
            elif deploy_status:
                router.remember("runtime.deployment.problem", deploy_value)
        except Exception as exc:
            print(f"[notification-fabric] host monitor error: {exc}", flush=True)
        stop.wait(30)


class H(cognitive.H):
    runtime_entrypoint = "server_runtime"
    server_version = "MasterSystem/portable-runtime"

    def _send_augmented_page(self, path, scripts: list[str]) -> None:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            self.send_error(404)
            return

        # Route HTML files preserve historical markup for repository context, but
        # the runtime never serves those stale flattened nav links. The current
        # navigation script owns the live menu.
        fallback_nav = (
            '<nav class="mainnav" aria-label="Primary navigation">'
            '<a href="/master/dashboard">Dashboard</a>'
            '<span class="micro">Loading current navigation…</span>'
            '</nav>'
        )
        text = re.sub(
            r'<nav class="mainnav">.*?</nav>',
            fallback_nav,
            text,
            count=1,
            flags=re.IGNORECASE | re.DOTALL,
        )
        tags = "\n".join(f'<script src="{src}"></script>' for src in scripts)
        text = text.replace("</body>", tags + "\n</body>", 1) if "</body>" in text else text + tags
        raw = text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)

    def _redirect(self, location: str, status: int = 302) -> None:
        self.send_response(status)
        self.send_header("Location", location)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _master_route_not_available(self, route: str) -> None:
        payload = {
            "ok": False,
            "error": "msc_route_not_available",
            "route": route,
            "dashboard": "/master/dashboard",
        }
        accept = self.headers.get("Accept", "").lower()
        if "text/html" not in accept:
            return self.json(404, payload)

        safe_route = html.escape(route, quote=True)
        raw = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MSC route unavailable</title>
<link rel="stylesheet" href="/assets/master.css">
</head>
<body data-route="{safe_route}">
<main class="shell">
  <section class="hero">
    <div class="eyebrow">MSC navigation recovery</div>
    <h1>That route is no longer available.</h1>
    <p><code>{safe_route}</code> is not part of the current owner-facing route set. You can return to the previous MSC page or go straight to the dashboard.</p>
    <div class="actions">
      <button class="btn" id="msc-recovery-back" type="button">← Back</button>
      <a class="btn" href="/master/dashboard">Dashboard</a>
    </div>
  </section>
</main>
<script>
(() => {{
  const key='msc-safe-nav-history-v1';
  const back=document.getElementById('msc-recovery-back');
  if(!back)return;
  back.addEventListener('click',()=>{{
    let items=[];
    try{{const parsed=JSON.parse(sessionStorage.getItem(key)||'[]');if(Array.isArray(parsed))items=parsed;}}catch(_err){{}}
    const current=location.pathname+location.search;
    while(items.length && items[items.length-1]===current)items.pop();
    const target=items.pop()||'/master/dashboard';
    sessionStorage.setItem(key,JSON.stringify(items));
    location.assign(target);
  }});
}})();
</script>
</body>
</html>""".encode("utf-8")
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)

    def _serve_canonical_page(self, route: str) -> bool:
        entry = CANONICAL_PAGES.get(route)
        if not entry:
            return False
        page, scripts = entry
        self._send_augmented_page(page, GLOBAL_PAGE_SCRIPTS + list(scripts))
        return True

    def _person_auth_required(self) -> bool:
        return _bool_env("MSC_REQUIRE_PERSON_AUTH", False)

    def _device_role(self) -> str:
        return self.headers.get("X-MSC-Device-Role", "").strip()

    def _device_id(self) -> str:
        return self.headers.get("X-MSC-Device-ID", "").strip()

    def _actor_person_id(self) -> str:
        return self.headers.get("X-MSC-Person-ID", "").strip()

    def _ingest_callback_allowed(self) -> bool:
        expected = (
            startup_value("MSC_INGEST_MASTER_CALLBACK_TOKEN", lambda: os.environ.get("MSC_INGEST_MASTER_CALLBACK_TOKEN", "")).strip()
            or startup_value("MSC_CONNECTOR_INTERNAL_TOKEN", lambda: os.environ.get("MSC_CONNECTOR_INTERNAL_TOKEN", "")).strip()
        )
        supplied = self.headers.get("X-MSC-Internal-Token", "")
        return bool(expected) and bool(supplied) and hmac.compare_digest(
            expected,
            supplied,
        )

    def _identity_mutation_allowed(self) -> bool:
        if not self._person_auth_required():
            return True
        return bool(self._device_id()) and self._device_role() in {"owner_admin", "owner_mobile"}

    def _identity_denied(self, error: str = "person_authorization_required", **detail) -> None:
        payload = {"ok": False, "error": error}
        payload.update(detail)
        self.json(403, payload)

    def _profile_access(self, target_person_id: str, permission: str) -> dict:
        actor = self._actor_person_id()
        if not self._person_auth_required():
            return {
                "ok": True,
                "actor_person_id": actor or "local-dev",
                "target_person_id": target_person_id,
                "permissions": sorted(IDENTITY_STORE.state().get("permissions") or []),
                "self_access": bool(actor and actor == target_person_id),
                "local_dev_bypass": True,
            }
        if not actor:
            raise PermissionError("authenticated device is not bound to a Human Identity person")
        access = IDENTITY_STORE.access_for(actor, target_person_id)
        if permission not in set(access.get("permissions") or []):
            raise PermissionError(f"profile permission required: {permission}")
        return access

    def _identity_post(self, route: str) -> None:
        if route.startswith("/api/identity/enrollment/"):
            from services.identity.msc_identity_enrollment_api import post
            return post(self, IDENTITY_STORE, route)
        if not self._identity_mutation_allowed():
            return self._identity_denied("trusted_person_device_required")
        try:
            body = self._body_json()
            actor = self._actor_person_id()
            device_role = self._device_role()
            if route == "/api/identity/people":
                if self._person_auth_required() and device_role != "owner_admin":
                    return self._identity_denied("owner_admin_device_required_for_person_creation")
                display_name = body.get("display_name")
                requested_person_id = body.get("person_id")
                person = IDENTITY_STORE.create_person(
                    display_name,
                    body.get("relationship_role") or "household_member",
                    person_id=requested_person_id,
                    authority_mode=body.get("authority_mode") or "self_controlled",
                )
                _reproject_identity_reference_async(str(display_name or ""))
                created_id = str((person.get("person") or {}).get("person_id") or requested_person_id or "")
                if created_id:
                    _reproject_identity_reference_async(created_id)
                return self.json(201, {"ok": True, **person, "ingest_reprojection_scheduled": True})
            people_prefix = "/api/identity/people/"
            if route.startswith(people_prefix) and route.endswith("/aliases"):
                person_id = route[len(people_prefix):-len("/aliases")].strip("/")
                if not person_id:
                    return self.json(404, {"ok": False, "error": "identity_route_not_found"})
                if self._person_auth_required() and device_role != "owner_admin":
                    return self._identity_denied("owner_admin_device_required_for_alias_management")
                alias_text = body.get("alias")
                alias = IDENTITY_STORE.add_alias(
                    person_id,
                    alias_text,
                    source=body.get("source") or "owner_declared",
                )
                _reproject_identity_reference_async(str(alias_text or ""))
                return self.json(
                    201,
                    {
                        "ok": True,
                        "alias": alias,
                        "ingest_reprojection_scheduled": True,
                    },
                )

            mention_prefix = "/api/identity/mentions/"
            if route.startswith(mention_prefix):
                tail = route[len(mention_prefix):]
                mention_id, sep, action = tail.partition("/")
                if (
                    not sep
                    or not mention_id
                    or action not in {"resolve", "resolve-exact", "reject", "create"}
                ):
                    return self.json(404, {"ok": False, "error": "identity_route_not_found"})
                if self._person_auth_required() and device_role != "owner_admin":
                    return self._identity_denied("owner_admin_device_required_for_mention_resolution")
                if action in {"resolve", "resolve-exact", "create"}:
                    return self.json(409, {"ok": False, "error": "scoped_enrollment_and_consent_required"})
                created_person = None
                exact_group = None
                if action == "resolve":
                    mention = IDENTITY_STORE.resolve_mention(
                        mention_id,
                        body.get("person_id"),
                        actor=actor or body.get("actor") or "owner-admin",
                        note=body.get("note") or "",
                    )
                elif action == "resolve-exact":
                    exact_group = IDENTITY_STORE.resolve_exact_mention_group(
                        mention_id,
                        body.get("person_id"),
                        actor=actor or body.get("actor") or "owner-admin",
                        note=body.get("note") or "",
                    )
                    mention = exact_group.get("mention") or {}
                elif action == "create":
                    created = IDENTITY_STORE.create_person_from_mention(
                        mention_id,
                        actor=actor or body.get("actor") or "owner-admin",
                        display_name=body.get("display_name"),
                        relationship_role=body.get("relationship_role") or "household_member",
                        authority_mode=body.get("authority_mode") or "self_controlled",
                        person_id=body.get("person_id"),
                        note=body.get("note") or "",
                    )
                    mention = created.get("mention") or {}
                    created_person = created.get("person")
                    created_id = str(
                        ((created_person or {}).get("person") or {}).get("person_id") or ""
                    )
                    created_name = str(
                        ((created_person or {}).get("person") or {}).get("display_name") or ""
                    )
                    if created_name:
                        _reproject_identity_reference_async(created_name)
                    if created_id:
                        _reproject_identity_reference_async(created_id)
                else:
                    mention = IDENTITY_STORE.reject_mention(
                        mention_id,
                        actor=actor or body.get("actor") or "owner-admin",
                        note=body.get("note") or "",
                    )
                affected_mentions = (
                    exact_group.get("mentions") or []
                    if isinstance(exact_group, dict)
                    else [mention] if isinstance(mention, dict) else []
                )
                source_refs = sorted({
                    str(item.get("source_ref") or "").strip()
                    for item in affected_mentions
                    if isinstance(item, dict)
                    and str(item.get("source_kind") or "") == "ingest_artifact"
                    and str(item.get("source_ref") or "").strip()
                })
                if source_refs:
                    _reproject_ingest_artifacts_async(source_refs)
                return self.json(
                    200,
                    {
                        "ok": True,
                        "mention": mention,
                        "mentions": (
                            exact_group.get("mentions") or []
                            if isinstance(exact_group, dict)
                            else None
                        ),
                        "resolved_count": (
                            int(exact_group.get("resolved_count") or 0)
                            if isinstance(exact_group, dict)
                            else 1 if action == "resolve" else None
                        ),
                        "exact_match_only": bool(
                            isinstance(exact_group, dict)
                            and exact_group.get("exact_match_only")
                        ),
                        "person": created_person,
                        "ingest_reprojection_scheduled": bool(source_refs),
                        "ingest_reprojection_artifact_count": len(source_refs),
                    },
                )

            if route == "/api/identity/relationships":
                source_person_id = str(body.get("source_person_id") or "").strip()
                target_person_id = str(body.get("target_person_id") or "").strip()
                role = str(body.get("role") or "").strip().lower()
                if self._person_auth_required():
                    if not actor:
                        raise PermissionError("device must be bound to a person before relationship grants")
                    target = IDENTITY_STORE.get_person(target_person_id)["person"]
                    self_grant_by_subject = actor == target_person_id
                    guardian_bootstrap = (
                        target.get("authority_mode") == "guardian_managed"
                        and actor == source_person_id
                        and role in {"parent", "guardian", "caregiver"}
                        and device_role == "owner_admin"
                    )
                    existing_admin = IDENTITY_STORE.can(actor, target_person_id, "administer")
                    if not (self_grant_by_subject or guardian_bootstrap or existing_admin):
                        raise PermissionError("only the profile subject or an authorized guardian/admin may grant profile access")
                relationship = IDENTITY_STORE.link_people(
                    source_person_id,
                    target_person_id,
                    role,
                    permissions=body.get("permissions") or ["view"],
                    provenance=body.get("provenance") or (
                        "subject_declared" if actor == target_person_id else "guardian_declared"
                    ),
                )
                return self.json(201, {"ok": True, "relationship": relationship})
            if route == "/api/identity/assertions":
                person_id = str(body.get("person_id") or "").strip()
                evidence_class = str(body.get("evidence_class") or "").strip().lower()
                review_state = body.get("review_state")
                source_actor = body.get("source_actor")
                if self._person_auth_required():
                    if not actor:
                        raise PermissionError("authenticated device is not bound to a Human Identity person")
                    try:
                        access = IDENTITY_STORE.access_for(actor, person_id)
                    except KeyError:
                        raise
                    is_self = bool(access.get("self_access"))
                    source_actor = actor
                    if not is_self and evidence_class in {
                        "self_confirmed", "self_corrected", "first_person_self_attested"
                    }:
                        raise PermissionError("cross-person assertions cannot claim first-person evidence")
                    permissions = set(access.get("permissions") or [])
                    explicit_add = "add" in permissions or "administer" in permissions
                    owner_observation = (
                        device_role == "owner_admin"
                        and evidence_class in {
                            "observed", "inferred", "third_party_reported",
                            "documented_sourced", "historical", "conflicting_unresolved"
                        }
                    )
                    if not is_self and not explicit_add and not owner_observation:
                        raise PermissionError("profile add permission required for this cross-person assertion")
                    if not is_self and owner_observation and not explicit_add:
                        # Owner observations/inferences may be contributed to a
                        # self-controlled profile, but never arrive pre-validated.
                        review_state = "pending"
                    elif not is_self and review_state not in {None, "", "pending"}:
                        if not ("validate" in permissions or "administer" in permissions):
                            raise PermissionError("cross-person assertions require validate permission before non-pending review state")
                        review_state = str(review_state).lower()
                assertion = IDENTITY_STORE.add_assertion(
                    person_id,
                    body.get("subject_key"),
                    body.get("value"),
                    evidence_class,
                    source_actor,
                    source_ref=body.get("source_ref"),
                    confidence=float(body.get("confidence", 0.7)),
                    review_state=review_state,
                    supersedes_id=body.get("supersedes_id"),
                )
                return self.json(201, {"ok": True, "assertion": assertion})
            prefix = "/api/identity/assertions/"
            if route.startswith(prefix) and route.endswith("/review"):
                assertion_id = route[len(prefix):-len("/review")].strip("/")
                if not assertion_id:
                    return self.json(404, {"ok": False, "error": "identity_route_not_found"})
                reviewer = body.get("reviewer")
                correction_evidence_class = "self_corrected"
                if self._person_auth_required():
                    assertion = IDENTITY_STORE.get_assertion(assertion_id)
                    target_person_id = assertion["person_id"]
                    action = str(body.get("action") or "").strip().lower()
                    permission = "correct" if action == "corrected" else "validate"
                    self._profile_access(target_person_id, permission)
                    reviewer = actor
                    if actor != target_person_id:
                        correction_evidence_class = "third_party_reported"
                result = IDENTITY_STORE.review_assertion(
                    assertion_id,
                    body.get("action"),
                    reviewer,
                    note=body.get("note") or "",
                    corrected_value=body.get("corrected_value"),
                    correction_evidence_class=correction_evidence_class,
                )
                return self.json(200, {"ok": True, **result})
            return self.json(404, {"ok": False, "error": "identity_route_not_found"})
        except PermissionError as exc:
            return self.json(403, {"ok": False, "error": "identity_permission_denied", "detail": str(exc),
                                   "actor_person_id": self._actor_person_id() or None})
        except KeyError as exc:
            return self.json(404, {"ok": False, "error": "identity_item_not_found", "detail": str(exc)})
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_identity_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "identity_runtime_error", "detail": str(exc)})

    def _learning_mutation_allowed(self) -> bool:
        if not _bool_env("MSC_REQUIRE_CONNECTOR_ADMIN_ROLE", False):
            return True
        return self.headers.get("X-MSC-Device-Role", "").strip() == "owner_admin"

    def _learning_denied(self) -> None:
        self.json(403, {"ok": False, "error": "owner_admin_device_required_for_learning_mutation"})

    def _learning_post(self, route: str) -> None:
        if not self._learning_mutation_allowed():
            return self._learning_denied()
        try:
            body = self._body_json()
            if route == "/api/learning/sync-ingest":
                return self.json(
                    200,
                    learning_sync_ingest(
                        int(body.get("limit", 200)),
                        refresh_analysis=bool(body.get("refresh_analysis", False)),
                    ),
                )
            if route == "/api/learning/sources":
                source = LEARNING_STORE.register_source(
                    source_kind=body.get("source_kind"),
                    source_ref=body.get("source_ref"),
                    modality=body.get("modality"),
                    person_id=body.get("person_id"),
                    content_sha256=body.get("content_sha256"),
                    authorization_scope=body.get("authorization_scope") or "owner",
                    metadata=body.get("metadata") if isinstance(body.get("metadata"), dict) else {},
                    related_person_ids=body.get("related_person_ids") if isinstance(body.get("related_person_ids"), list) else [],
                )
                return self.json(201, {"ok": True, "source": source})
            if route == "/api/learning/observations":
                observation = LEARNING_STORE.add_observation(
                    source_id=body.get("source_id"),
                    feature_type=body.get("feature_type"),
                    value=body.get("value"),
                    confidence=float(body.get("confidence", 0.5)),
                    derivation_type=body.get("derivation_type"),
                    extractor=body.get("extractor"),
                    review_state=body.get("review_state") or "pending",
                )
                return self.json(201, {"ok": True, "observation": observation})
            prefix = "/api/learning/observations/"
            if route.startswith(prefix) and route.endswith("/training-review"):
                observation_id = route[len(prefix):-len("/training-review")].strip("/")
                if not observation_id:
                    return self.json(404, {"ok": False, "error": "learning_route_not_found"})
                training = LEARNING_STORE.review_training_candidate(
                    observation_id,
                    body.get("action"),
                    body.get("reviewer"),
                    note=body.get("note") or "",
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "training_candidate": training,
                        "training_execution_performed": False,
                    },
                )
            if route.startswith(prefix) and route.endswith("/review"):
                observation_id = route[len(prefix):-len("/review")].strip("/")
                if not observation_id:
                    return self.json(404, {"ok": False, "error": "learning_route_not_found"})
                observation = LEARNING_STORE.review_observation(
                    observation_id,
                    body.get("action"),
                    body.get("reviewer"),
                    note=body.get("note") or "",
                )
                learning_materialization = None
                if observation.get("review_state") == "approved":
                    learning_materialization = materialize_approved_learning_observation(
                        observation
                    )
                elif observation.get("review_state") in {"rejected", "outdated"}:
                    learning_materialization = archive_materialized_learning_observation(
                        observation_id,
                        reason="learning_" + str(observation.get("review_state")),
                    )
                registry_item = None
                if observation.get("feature_type") == "system.definition_candidate":
                    registry_item = SYSTEM_REGISTRY.apply_learning_review(
                        observation_id,
                        observation.get("review_state"),
                        actor=body.get("reviewer") or "owner-admin",
                        note=body.get("note") or "",
                    )
                    if registry_item:
                        artifact_id = str(registry_item.get("source_artifact_id") or "")
                        ledger = INGEST_PROJECTION_STORE.artifact_state(artifact_id)
                        evidence = ledger.get("evidence") if isinstance(ledger, dict) else None
                        fingerprint = (
                            evidence.get("fingerprint")
                            if isinstance(evidence, dict) and evidence.get("fingerprint")
                            else "system:" + artifact_id
                        )
                        projection_status = {
                            "confirmed": "confirmed",
                            "rejected": "rejected",
                            "outdated": "outdated",
                        }.get(str(registry_item.get("status") or ""), "pending_owner_review")
                        INGEST_PROJECTION_STORE.record_projection(
                            artifact_id,
                            "system_registry",
                            projection_status,
                            fingerprint=fingerprint,
                            detail={
                                "system_id": registry_item.get("system_id"),
                                "system_kind": registry_item.get("system_kind"),
                                "title": registry_item.get("title"),
                                "learning_observation_id": observation_id,
                                "owner_review_required": (
                                    projection_status == "pending_owner_review"
                                ),
                                "raw_source_embedded": False,
                                "secret_values_embedded": False,
                            },
                        )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "observation": observation,
                        "system_registry": registry_item,
                        "materialization": learning_materialization,
                    },
                )
            return self.json(404, {"ok": False, "error": "learning_route_not_found"})
        except KeyError as exc:
            return self.json(404, {"ok": False, "error": "learning_item_not_found", "detail": str(exc)})
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_learning_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "learning_runtime_error", "detail": str(exc)})

    def _medical_mutation_allowed(self) -> bool:
        if not _bool_env("MSC_REQUIRE_CONNECTOR_ADMIN_ROLE", False):
            return True
        return self.headers.get("X-MSC-Device-Role", "").strip() == "owner_admin"

    def _medical_denied(self) -> None:
        self.json(403, {"ok": False, "error": "owner_admin_device_required_for_medical_mutation"})

    @staticmethod
    def _require_identity_person(person_id: str) -> None:
        IDENTITY_STORE.get_person(str(person_id or "").strip())

    def _medical_post(self, route: str) -> None:
        if not self._medical_mutation_allowed():
            return self._medical_denied()
        try:
            body = self._body_json()
            actor = self._actor_person_id() or body.get("actor") or "owner-admin"
            ingest_prefix = "/api/medical/ingest-candidates/"
            if route.startswith(ingest_prefix) and route.endswith("/review"):
                candidate_id = route[len(ingest_prefix):-len("/review")].strip("/")
                if not candidate_id:
                    return self.json(404, {"ok": False, "error": "medical_route_not_found"})
                item = _review_native_domain_ingest_candidate(
                    "medical",
                    candidate_id,
                    body.get("action"),
                    reviewer=actor,
                    note=body.get("note") or "",
                )
                return self.json(200, {"ok": True, "candidate": item})
            if route == "/api/medical/events":
                self._require_identity_person(body.get("person_id"))
                event = MEDICAL_STORE.add_event(
                    person_id=body.get("person_id"),
                    event_type=body.get("event_type"),
                    title=body.get("title"),
                    data=body.get("data") if isinstance(body.get("data"), dict) else {},
                    event_at=body.get("event_at"),
                    source_kind=body.get("source_kind") or "manual",
                    source_ref=body.get("source_ref"),
                    provider=body.get("provider"),
                    confidence=float(body.get("confidence", 1.0)),
                    status=body.get("status") or "active",
                    supersedes_id=body.get("supersedes_id"),
                    created_by=body.get("created_by") or "owner-admin",
                )
                return self.json(201, {"ok": True, "event": event})
            if route == "/api/medical/access-grants":
                self._require_identity_person(body.get("subject_person_id"))
                self._require_identity_person(body.get("grantee_person_id"))
                grant = MEDICAL_STORE.grant_access(
                    subject_person_id=body.get("subject_person_id"),
                    grantee_person_id=body.get("grantee_person_id"),
                    scope=body.get("scope") or "medical",
                    permissions=body.get("permissions") or ["view"],
                    provenance=body.get("provenance") or "owner_declared",
                    actor=body.get("actor") or "owner-admin",
                )
                return self.json(201, {"ok": True, "grant": grant})
            prefix = "/api/medical/events/"
            if route.startswith(prefix) and route.endswith("/correct"):
                event_id = route[len(prefix):-len("/correct")].strip("/")
                if not event_id:
                    return self.json(404, {"ok": False, "error": "medical_route_not_found"})
                result = MEDICAL_STORE.correct_event(
                    event_id,
                    corrected_title=body.get("title") or "",
                    corrected_data=body.get("data") if isinstance(body.get("data"), dict) else None,
                    actor=body.get("actor") or "owner-admin",
                    note=body.get("note") or "",
                )
                return self.json(200, {"ok": True, **result})
            if route.startswith(prefix) and route.endswith("/attachments"):
                event_id = route[len(prefix):-len("/attachments")].strip("/")
                if not event_id:
                    return self.json(404, {"ok": False, "error": "medical_route_not_found"})
                attachment = MEDICAL_STORE.add_attachment(
                    event_id,
                    artifact_ref=body.get("artifact_ref"),
                    media_type=body.get("media_type"),
                    content_sha256=body.get("content_sha256"),
                    source_ref=body.get("source_ref"),
                    actor=body.get("actor") or "owner-admin",
                )
                return self.json(201, {"ok": True, "attachment": attachment})
            return self.json(404, {"ok": False, "error": "medical_route_not_found"})
        except KeyError as exc:
            return self.json(404, {"ok": False, "error": "medical_identity_or_event_not_found", "detail": str(exc)})
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_medical_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "medical_runtime_error", "detail": str(exc)})

    def _generation_mutation_allowed(self) -> bool:
        if not _bool_env("MSC_REQUIRE_CONNECTOR_ADMIN_ROLE", False):
            return True
        return self.headers.get("X-MSC-Device-Role", "").strip() == "owner_admin"

    def _relational_mutation_allowed(self) -> bool:
        if not _bool_env("MSC_REQUIRE_CONNECTOR_ADMIN_ROLE", False):
            return True
        return self.headers.get("X-MSC-Device-Role", "").strip() == "owner_admin"

    def _relational_denied(self) -> None:
        self.json(403, {"ok": False, "error": "owner_admin_device_required_for_relational_mutation"})

    def _relational_post(self, route: str) -> None:
        if not self._relational_mutation_allowed():
            return self._relational_denied()
        try:
            body = self._body_json()
            actor = self._actor_person_id() or body.get("actor") or "owner-admin"

            ingest_prefix = "/api/relational/ingest-candidates/"
            if route.startswith(ingest_prefix) and route.endswith("/review"):
                candidate_id = route[len(ingest_prefix):-len("/review")].strip("/")
                if not candidate_id:
                    return self.json(404, {"ok": False, "error": "relational_route_not_found"})
                item = _review_native_domain_ingest_candidate(
                    "relational",
                    candidate_id,
                    body.get("action"),
                    reviewer=actor,
                    note=body.get("note") or "",
                )
                return self.json(200, {"ok": True, "candidate": item})

            if route == "/api/relational/runtime/growth-engine-v2/execute":
                # CAP-001 exact command; existing relational mutation role guard.
                if set(body) != {"command", "relation_id", "confirm_execute"}:
                    raise ValueError("command, relation_id and confirm_execute required; no overrides")
                try:
                    item = execute_growth_engine_v2_command(
                        command=body["command"],
                        relation_id=body["relation_id"],
                        operator_acknowledged=body["confirm_execute"],
                        runtime=RELATIONAL_RUNTIME,
                    )
                except PermissionError:
                    return self.json(403, {"ok": False, "error": "growth_engine_v2_confirmation_required"})
                return self.json(201 if item["ok"] else 409, item)

            if route == "/api/relational/runtime/morning-start/execute":
                # CAP-002 only: full-run phrases are intentionally distinct
                # from CMD-003 greetings / day-window-only requests.
                if set(body) != {"command", "relation_id", "confirm_execute"}:
                    raise ValueError("morning start requires exactly command, relation_id, confirm_execute")
                try:
                    item = execute_morning_start_alias(
                        command=body["command"],
                        relation_id=body["relation_id"],
                        operator_acknowledged=body["confirm_execute"],
                        runtime=RELATIONAL_RUNTIME,
                    )
                except MorningStartNeedsContext:
                    return self.json(409, {
                        "ok": False,
                        "error": "morning_intent_requires_context",
                        "full_engine_run_executed": False,
                        "daily_window_opened": False,
                    })
                except PermissionError:
                    return self.json(403, {"ok": False, "error": "morning_start_confirmation_required"})
                return self.json(201 if item["ok"] else 409, item)

            if route == "/api/relational/runtime/run":
                item = RELATIONAL_RUNTIME.cold_start(
                    body.get("relation_id"),
                    local_date=body.get("local_date"),
                    mode=body.get("mode") or "cold_start",
                    metadata=body.get("metadata") if isinstance(body.get("metadata"), dict) else {},
                )
                return self.json(201, item)

            if route == "/api/relational/temporal/branch-resolutions":
                item = RELATIONAL_RUNTIME.resolve_pending_branch(
                    relation_id=body.get("relation_id"),
                    branch_id=body.get("branch_id"),
                    resolution_event_id=body.get("resolution_event_id"),
                    resolution_kind=body.get("resolution_kind"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                status_code = (
                    201
                    if item.get("final_status") == "RESOLVED"
                    else 200
                )
                return self.json(
                    status_code,
                    {"ok": True, "resolution": item},
                )

            if route == "/api/relational/temporal/pending-branches":
                resolution_condition = body.get("resolution_condition")
                if not isinstance(resolution_condition, dict):
                    resolution_condition = {}
                item = RELATIONAL_RUNTIME.register_pending_branch(
                    relation_id=body.get("relation_id"),
                    source_event_id=body.get("source_event_id"),
                    branch_kind=body.get("branch_kind"),
                    pending_basis=body.get("pending_basis"),
                    resolution_condition=resolution_condition,
                    awaiting_person_id=body.get("awaiting_person_id"),
                    channel=body.get("channel"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "pending_branch": item},
                )

            if route == "/api/relational/temporal/travel-regimes":
                item = RELATIONAL_RUNTIME.record_travel_regime(
                    relation_id=body.get("relation_id"),
                    start_event_id=body.get("start_event_id"),
                    travel_kind=body.get("travel_kind"),
                    start_kind=body.get("start_kind"),
                    subject_person_id=body.get("subject_person_id"),
                    end_event_id=body.get("end_event_id"),
                    end_kind=body.get("end_kind"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "regime": item},
                )

            if route == "/api/relational/temporal/travel-regime-assessments":
                item = RELATIONAL_RUNTIME.assess_travel_regime(
                    relation_id=body.get("relation_id"),
                    subject_person_id=body.get("subject_person_id"),
                    interval_start=body.get("interval_start"),
                    interval_end=body.get("interval_end"),
                    knowledge_cutoff=body.get("knowledge_cutoff"),
                    channel=body.get("channel"),
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "assessment": item},
                )

            if route == "/api/relational/temporal/work-training-regimes":
                item = RELATIONAL_RUNTIME.record_work_training_regime(
                    relation_id=body.get("relation_id"),
                    start_event_id=body.get("start_event_id"),
                    regime_kind=body.get("regime_kind"),
                    start_kind=body.get("start_kind"),
                    subject_person_id=body.get("subject_person_id"),
                    end_event_id=body.get("end_event_id"),
                    end_kind=body.get("end_kind"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "regime": item},
                )

            if route == "/api/relational/temporal/work-training-regime-assessments":
                item = RELATIONAL_RUNTIME.assess_work_training_regime(
                    relation_id=body.get("relation_id"),
                    subject_person_id=body.get("subject_person_id"),
                    interval_start=body.get("interval_start"),
                    interval_end=body.get("interval_end"),
                    knowledge_cutoff=body.get("knowledge_cutoff"),
                    channel=body.get("channel"),
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "assessment": item},
                )

            if route == "/api/relational/temporal/sleep-windows":
                item = RELATIONAL_RUNTIME.record_sleep_window(
                    relation_id=body.get("relation_id"),
                    start_boundary_id=body.get("start_boundary_id"),
                    subject_person_id=body.get("subject_person_id"),
                    end_event_id=body.get("end_event_id"),
                    sleep_end_kind=body.get("sleep_end_kind"),
                    channel=body.get("channel"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "sleep_window": item},
                )

            if route == "/api/relational/temporal/sleep-window-assessments":
                item = (
                    RELATIONAL_RUNTIME.assess_sleep_window_for_pending_branch(
                        relation_id=body.get("relation_id"),
                        subject_person_id=body.get("subject_person_id"),
                        pending_event_id=body.get("pending_event_id"),
                        observation_end=body.get("observation_end"),
                        knowledge_cutoff=body.get("knowledge_cutoff"),
                        channel=body.get("channel"),
                        actor=actor,
                    )
                )
                return self.json(
                    201,
                    {"ok": True, "assessment": item},
                )

            if route == "/api/relational/temporal/availability-boundaries":
                item = RELATIONAL_RUNTIME.record_availability_boundary(
                    relation_id=body.get("relation_id"),
                    evidence_event_id=body.get("evidence_event_id"),
                    availability_state=body.get("availability_state"),
                    subject_person_id=body.get("subject_person_id"),
                    channel=body.get("channel"),
                    boundary_kind=body.get("boundary_kind")
                    or "EXPLICIT_AVAILABILITY_BOUNDARY",
                    source_use=body.get("source_use"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "boundary": item},
                )

            if route == "/api/relational/temporal/availability-censoring":
                item = RELATIONAL_RUNTIME.assess_availability_censoring(
                    relation_id=body.get("relation_id"),
                    subject_person_id=body.get("subject_person_id"),
                    interval_start=body.get("interval_start"),
                    interval_end=body.get("interval_end"),
                    knowledge_cutoff=body.get("knowledge_cutoff"),
                    channel=body.get("channel"),
                    context_regime=body.get("context_regime") or "unknown",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "assessment": item},
                )

            if route == "/api/relational/temporal/seen-reply":
                item = RELATIONAL_RUNTIME.record_seen_reply_latency(
                    relation_id=body.get("relation_id"),
                    sent_event_id=body.get("sent_event_id"),
                    reply_event_id=body.get("reply_event_id"),
                    channel=body.get("channel"),
                    context_regime=body.get("context_regime") or "unknown",
                    source_use=body.get("source_use"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "sample": item},
                )

            if route == "/api/relational/temporal/sent-reply":
                item = RELATIONAL_RUNTIME.record_sent_reply_latency(
                    relation_id=body.get("relation_id"),
                    sent_event_id=body.get("sent_event_id"),
                    reply_event_id=body.get("reply_event_id"),
                    channel=body.get("channel"),
                    context_regime=body.get("context_regime") or "unknown",
                    pairing_status=body.get("pairing_status")
                    or "OBSERVED_REPLY_PAIR",
                    pairing_basis=body.get("pairing_basis")
                    or "explicit_sent_reply_pair",
                    eligible=bool(body.get("eligible", True)),
                    exclusion_reason=body.get("exclusion_reason") or "",
                    source_use=body.get("source_use"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "sample": item},
                )

            if route == "/api/relational/temporal-samples":
                item = RELATIONAL_RUNTIME.record_temporal_sample(
                    relation_id=body.get("relation_id"),
                    event_id=body.get("event_id"),
                    channel=body.get("channel"),
                    context_regime=body.get("context_regime") or "unknown",
                    sample_kind=body.get("sample_kind") or "post_view_latency",
                    sample_seconds=body.get("sample_seconds"),
                    eligible=bool(body.get("eligible", True)),
                    exclusion_reason=body.get("exclusion_reason") or "",
                    observed_at=body.get("observed_at"),
                )
                return self.json(201, {"ok": True, "sample": item})

            if route == "/api/relational/calibration/rs-threshold-evaluations":
                anchors = (
                    body.get("anchor_history")
                    if isinstance(body.get("anchor_history"), list)
                    else body.get("anchor_history")
                )
                item = RELATIONAL_RS_THRESHOLD_CALIBRATION.evaluate(
                    relation_id=body.get("relation_id"),
                    source_lineage_id=body.get("source_lineage_id"),
                    anchor_history=anchors,
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "rs_threshold_calibration_evaluation": item,
                    },
                )

            if route == "/api/relational/calibration/freeze-policy-evaluations":
                item = RELATIONAL_CALIBRATION_FREEZE_POLICY.evaluate(
                    relation_id=body.get("relation_id"),
                    source_lineage_id=body.get("source_lineage_id"),
                    candidate_residual=body.get("candidate_residual"),
                    new_source=body.get("new_source"),
                    model_bug=body.get("model_bug"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "calibration_freeze_policy_evaluation": item,
                    },
                )

            if route == "/api/relational/calibration/center-hold-evaluations":
                item = RELATIONAL_AUTOMATIC_CENTER_HOLD.evaluate(
                    relation_id=body.get("relation_id"),
                    lane_key=body.get("lane_key"),
                    current_state=body.get("current_state"),
                    packet=body.get("packet"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "automatic_center_hold_evaluation": item,
                    },
                )

            if route == "/api/relational/calibration/confidence-strengthening-evaluations":
                item = RELATIONAL_CONFIDENCE_STRENGTHENING_HOLD.evaluate(
                    relation_id=body.get("relation_id"),
                    lane_key=body.get("lane_key"),
                    current_state=body.get("current_state"),
                    episode_history=body.get("episode_history"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "confidence_strengthening_evaluation": item,
                    },
                )

            if route == "/api/relational/calibration/residual-evaluations":
                item = RELATIONAL_CALIBRATION_RESIDUAL_TRACKING.evaluate(
                    relation_id=body.get("relation_id"),
                    source_lineage_id=body.get("source_lineage_id"),
                    sample_history=body.get("sample_history"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "calibration_residual_evaluation": item,
                    },
                )

            if route == "/api/relational/calibration/candidate-staging-evaluations":
                item = RELATIONAL_CALIBRATION_CANDIDATE_STAGING.evaluate(
                    relation_id=body.get("relation_id"),
                    source_lineage_id=body.get("source_lineage_id"),
                    candidate_key=body.get("candidate_key"),
                    trigger=body.get("trigger"),
                    proposal=body.get("proposal"),
                    anchor_history=body.get("anchor_history"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "calibration_candidate_staging_evaluation": item,
                    },
                )

            if route == "/api/relational/calibration/historical-replay-validations":
                item = RELATIONAL_CALIBRATION_HISTORICAL_REPLAY.evaluate(
                    relation_id=body.get("relation_id"),
                    candidate_evaluation_id=body.get("candidate_evaluation_id"),
                    replay_horizon=body.get("replay_horizon"),
                    replay_fixtures=body.get("replay_fixtures"),
                    promotion_checks=body.get("promotion_checks"),
                    backcheck=body.get("backcheck"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "calibration_historical_replay_validation": item,
                    },
                )

            if route == "/api/relational/calibration/append-only-promotions":
                item = RELATIONAL_CALIBRATION_APPEND_ONLY_PROMOTION.promote(
                    relation_id=body.get("relation_id"),
                    validation_id=body.get("validation_id"),
                    expected_current_head_version=body.get(
                        "expected_current_head_version"
                    ),
                    new_version=body.get("new_version"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "calibration_append_only_promotion": item,
                    },
                )

            if route == "/api/relational/thor/activation-alarm-evaluations":
                item = RELATIONAL_THOR_ACTIVATION_ALARM.evaluate(
                    relation_id=body.get("relation_id"),
                    state_horizon=body.get("state_horizon"),
                    signals=body.get("signals"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "thor_activation_alarm_evaluation": item,
                    },
                )

            if route == "/api/relational/thor/regulation-evaluations":
                item = RELATIONAL_THOR_REGULATION.evaluate(
                    relation_id=body.get("relation_id"),
                    state_horizon=body.get("state_horizon"),
                    signals=body.get("signals"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "thor_regulation_evaluation": item,
                    },
                )

            if route == "/api/relational/thor/suppression-regulation-evaluations":
                item = RELATIONAL_SUPPRESSION_REGULATION.evaluate(
                    relation_id=body.get("relation_id"),
                    state_horizon=body.get("state_horizon"),
                    signals=body.get("signals"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "suppression_regulation_evaluation": item,
                    },
                )

            if route == "/api/relational/thor/recovery-evaluations":
                item = RELATIONAL_THOR_RECOVERY.evaluate(
                    relation_id=body.get("relation_id"),
                    state_horizon=body.get("state_horizon"),
                    signals=body.get("signals"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "thor_recovery_evaluation": item,
                    },
                )

            if route == "/api/relational/thor/ordinary-life-evaluations":
                item = RELATIONAL_THOR_ORDINARY_LIFE.evaluate(
                    relation_id=body.get("relation_id"),
                    state_horizon=body.get("state_horizon"),
                    signals=body.get("signals"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "thor_ordinary_life_evaluation": item,
                    },
                )

            if route == "/api/relational/thor/growth-skill-evaluations":
                item = RELATIONAL_THOR_GROWTH_SKILL.evaluate(
                    relation_id=body.get("relation_id"),
                    skill_id=body.get("skill_id"),
                    skill_name=body.get("skill_name"),
                    state_horizon=body.get("state_horizon"),
                    signals=body.get("signals"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "thor_growth_skill_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/skill-automaticity-evaluations":
                item = RELATIONAL_SKILL_AUTOMATICITY.evaluate(
                    relation_id=body.get("relation_id"),
                    skill_id=body.get("skill_id"),
                    skill_name=body.get("skill_name"),
                    prior_skill_state=body.get("prior_skill_state"),
                    state_horizon=body.get("state_horizon"),
                    episodes=body.get("episodes"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "skill_automaticity_evaluation": item,
                    },
                )

            if route == "/api/relational/thor/readiness-competency-evaluations":
                item = RELATIONAL_READINESS_COMPETENCY.evaluate(
                    relation_id=body.get("relation_id"),
                    readiness_id=body.get("readiness_id"),
                    readiness_name=body.get("readiness_name"),
                    state_horizon=body.get("state_horizon"),
                    checks=body.get("checks"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "readiness_competency_evaluation": item,
                    },
                )

            if route == "/api/relational/thor/growth-process-evaluations":
                item = RELATIONAL_THOR_GROWTH_PROCESS.evaluate(
                    relation_id=body.get("relation_id"),
                    process_id=body.get("process_id"),
                    process_name=body.get("process_name"),
                    state_horizon=body.get("state_horizon"),
                    stressor=body.get("stressor"),
                    stage_records=body.get("stage_records"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "thor_growth_process_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/candidate-evaluations":
                item = RELATIONAL_GROWTH_CANDIDATES.evaluate(
                    relation_id=body.get("relation_id"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    contexts=body.get("contexts"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "growth_candidate_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/candidate-competition-evaluations":
                item = RELATIONAL_CANDIDATE_COMPETITION.evaluate(
                    relation_id=body.get("relation_id"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    candidates=body.get("candidates"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "candidate_competition_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/sirius-independent-benefit-evaluations":
                item = RELATIONAL_SIRIUS_INDEPENDENT_BENEFIT.evaluate(
                    relation_id=body.get("relation_id"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    candidate=body.get("candidate"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "sirius_independent_benefit_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/sirius-relationship-enabling-evaluations":
                item = RELATIONAL_SIRIUS_RELATIONSHIP_ENABLING.evaluate(
                    relation_id=body.get("relation_id"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    candidate=body.get("candidate"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "sirius_relationship_enabling_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/sirius-compatibility-evaluations":
                item = RELATIONAL_SIRIUS_COMPATIBILITY.evaluate(
                    relation_id=body.get("relation_id"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    candidate=body.get("candidate"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "sirius_compatibility_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/sirius-self-erasure-evaluations":
                item = RELATIONAL_SIRIUS_SELF_ERASURE.evaluate(
                    relation_id=body.get("relation_id"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    candidate=body.get("candidate"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "sirius_self_erasure_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/weekly-objective-evaluations":
                item = RELATIONAL_WEEKLY_GROWTH_OBJECTIVE.evaluate(
                    relation_id=body.get("relation_id"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    weekly_plan=body.get("weekly_plan"),
                    growth_state=body.get("growth_state"),
                    prior_weekly_result=body.get("prior_weekly_result"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "weekly_growth_objective_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/weekly-band-consolidation-evaluations":
                item = RELATIONAL_WEEKLY_BAND_CONSOLIDATION.evaluate(
                    relation_id=body.get("relation_id"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    weekly_objective=body.get("weekly_objective"),
                    wall_state=body.get("wall_state"),
                    thor_state=body.get("thor_state"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "weekly_band_consolidation_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/eta-r-given-aff-evaluations":
                item = RELATIONAL_ETA_R_GIVEN_AFF.evaluate(
                    relation_id=body.get("relation_id"),
                    week_key=body.get("week_key"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    sample=body.get("sample"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "eta_r_given_aff_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/conversation-meter-evaluations":
                item = RELATIONAL_CONVERSATION_METER.evaluate_current_day(
                    relation_id=body.get("relation_id"),
                    local_date=body.get("local_date"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "conversation_meter_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/target-language-word-of-day-evaluations":
                item = RELATIONAL_TARGET_LANGUAGE_WORD_OF_DAY.evaluate(
                    relation_id=body.get("relation_id"),
                    local_date=body.get("local_date"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    language_plan=body.get("language_plan"),
                    prior_review_state=body.get("prior_review_state"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "target_language_word_of_day_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/language-retention-credit-evaluations":
                item = RELATIONAL_LANGUAGE_RETENTION_CREDIT.evaluate(
                    relation_id=body.get("relation_id"),
                    local_date=body.get("local_date"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    prior_words=body.get("prior_words"),
                    demonstrated_performance=body.get(
                        "demonstrated_performance"
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "language_retention_credit_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/vocabulary-weekly-state-evaluations":
                item = RELATIONAL_VOCABULARY_WEEKLY_STATE.evaluate(
                    relation_id=body.get("relation_id"),
                    local_date=body.get("local_date"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    word_assignment=body.get("word_assignment"),
                    retention_updates=body.get("retention_updates"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "vocabulary_weekly_state_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/acceptance-feedback-evaluations":
                item = RELATIONAL_GROWTH_ACCEPTANCE_FEEDBACK.evaluate(
                    relation_id=body.get("relation_id"),
                    local_date=body.get("local_date"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    subject_key=body.get("subject_key"),
                    subject_version=body.get("subject_version"),
                    rating=body.get("rating"),
                    concrete_defects=body.get("concrete_defects"),
                    source_ref=body.get("source_ref"),
                    source_tier=body.get("source_tier"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "growth_acceptance_feedback_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/accepted-system-freeze-evaluations":
                item = RELATIONAL_ACCEPTED_SYSTEM_FREEZE.evaluate(
                    relation_id=body.get("relation_id"),
                    local_date=body.get("local_date"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    subject_key=body.get("subject_key"),
                    defect_register=body.get("defect_register"),
                    evolution_request=body.get("evolution_request"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "accepted_system_freeze_evaluation": item,
                    },
                )

            if route == "/api/relational/thor/friends-not-telemetry-evaluations":
                item = RELATIONAL_FRIENDS_NOT_TELEMETRY.evaluate(
                    relation_id=body.get("relation_id"),
                    local_date=body.get("local_date"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    social_context=body.get("social_context"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "friends_not_telemetry_evaluation": item,
                    },
                )

            if route == "/api/relational/thor/care-control-evaluations":
                item = RELATIONAL_CARE_CONTROL_DISTINCTION.evaluate(
                    relation_id=body.get("relation_id"),
                    state_horizon=body.get("state_horizon"),
                    signals=body.get("signals") or [],
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "care_control_evaluation": item,
                    },
                )

            if route == "/api/relational/growth/do-not-chase-evaluations":
                item = RELATIONAL_DO_NOT_CHASE_GUARDRAIL.evaluate(
                    relation_id=body.get("relation_id"),
                    run_context=body.get("run_context"),
                    state_horizon=body.get("state_horizon"),
                    weekly_objective=body.get("weekly_objective"),
                    frontier_context=body.get("frontier_context"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "do_not_chase_evaluation": item,
                    },
                )

            if route == "/api/relational/calibration-profiles":
                item = RELATIONAL_CALIBRATION.create_profile(
                    relation_id=body.get("relation_id"),
                    version=body.get("version"),
                    semantic_schema=body.get("semantic_schema"),
                    payload=body.get("payload") if isinstance(body.get("payload"), dict) else {},
                    source_kind=body.get("source_kind") or "manual",
                    source_ref=body.get("source_ref") or ("manual:" + __import__("uuid").uuid4().hex),
                    source_tier=body.get("source_tier") or "tier2",
                    evidence_horizon_sequence=int(body.get("evidence_horizon_sequence", 0)),
                    actor=actor,
                )
                return self.json(201, {"ok": True, "profile": item})

            calibration_prefix = "/api/relational/calibration-profiles/"
            if route.startswith(calibration_prefix) and route.endswith("/promote"):
                profile_id = route[len(calibration_prefix):-len("/promote")].strip("/")
                item = RELATIONAL_CALIBRATION.promote_profile(
                    profile_id,
                    actor=actor,
                )
                return self.json(200, {"ok": True, "profile": item})

            if route == "/api/relational/simulator/naughty-test/command":
                # CAP-004: strict command; only native CAP-200 -> CAP-202 ->
                # CAP-208 simulator receipts, never EOD/evidence authority.
                if set(body) != {"command", "relation_id", "request_id", "confirm_execute"}:
                    raise ValueError("Naughty Test command requires exact bounded invocation fields")
                try:
                    item = execute_naughty_test_command(
                        command=body["command"],
                        relation_id=body["relation_id"],
                        request_id=body["request_id"],
                        confirmed=body["confirm_execute"],
                        dependency_resolver=RELATIONAL_CAP200_NT_DEPENDENCIES,
                        million_runner=RELATIONAL_CAP202_NT_MILLION_RUN,
                        zero_mutation_engine=RELATIONAL_CAP208_NT_ZERO_MUTATION_RECEIPT,
                        actor=self._actor_person_id() or "operator-unverified",
                    )
                except PermissionError:
                    return self.json(403, {"ok": False, "error": "naughty_test_explicit_confirmation_required"})
                return self.json(201 if item["ok"] else 409, item)

            if route == "/api/relational/simulator/naughty-test/rerun":
                # CAP-005: native prior receipt pin and fresh current-head run.
                if set(body) != {"command", "relation_id", "request_id", "confirm_execute"}:
                    raise ValueError("CAP-005 contextual rerun requires exact invocation fields")
                try:
                    item = execute_contextual_rerun(
                        command=body["command"],
                        relation_id=body["relation_id"],
                        request_id=body["request_id"],
                        confirmed=body["confirm_execute"],
                        binding_store=RELATIONAL_CAP005_RERUN_CONTEXT,
                        dependency_resolver=RELATIONAL_CAP200_NT_DEPENDENCIES,
                        million_runner=RELATIONAL_CAP202_NT_MILLION_RUN,
                        zero_mutation_engine=RELATIONAL_CAP208_NT_ZERO_MUTATION_RECEIPT,
                        actor=self._actor_person_id() or "operator-unverified",
                    )
                except PermissionError:
                    return self.json(403, {"ok": False, "error": "contextual_rerun_confirmation_required"})
                return self.json(201 if item["ok"] else 409, item)

            if route == "/api/relational/simulator/naughty-test/dependencies":
                item = RELATIONAL_CAP200_NT_DEPENDENCIES.resolve(
                    relation_id=body.get("relation_id"),
                    request_id=body.get("request_id"),
                    profile_id=body.get("profile_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "naughty_test_dependency_resolution": item,
                    },
                )

            if route == "/api/relational/simulator/hydraulic/uncertainty-envelope":
                item = RELATIONAL_CAP213_HYDRAULIC_UNCERTAINTY_ENVELOPE.run(
                    relation_id=body.get("relation_id"),
                    request_id=body.get("request_id"),
                    source_ref=body.get("source_ref")
                    or "Hydraulic 1000 Sandbox Replay 2026-09-20",
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "hydraulic_uncertainty_envelope": item,
                    },
                )

            if route == "/api/relational/simulator/hydraulic/qualified-flow":
                item = RELATIONAL_CAP212_HYDRAULIC_QUALIFIED_FLOW.run(
                    relation_id=body.get("relation_id"),
                    request_id=body.get("request_id"),
                    source_ref=body.get("source_ref")
                    or "Hydraulic 1000 Sandbox Replay 2026-09-20",
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "hydraulic_qualified_flow": item,
                    },
                )

            if route == "/api/relational/simulator/hydraulic/strength":
                item = RELATIONAL_CAP211_HYDRAULIC_STRENGTH.run(
                    relation_id=body.get("relation_id"),
                    request_id=body.get("request_id"),
                    source_ref=body.get("source_ref")
                    or "Hydraulic 1000 Sandbox Replay 2026-09-20",
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "hydraulic_strength": item,
                    },
                )

            if route == "/api/relational/simulator/hydraulic/diameter":
                item = RELATIONAL_CAP210_HYDRAULIC_DIAMETER.run(
                    relation_id=body.get("relation_id"),
                    request_id=body.get("request_id"),
                    source_ref=body.get("source_ref")
                    or "Hydraulic 1000 Sandbox Replay 2026-09-20",
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "hydraulic_diameter": item,
                    },
                )

            if route == "/api/relational/simulator/hydraulic/pressure":
                item = RELATIONAL_CAP209_HYDRAULIC_PRESSURE.run(
                    relation_id=body.get("relation_id"),
                    request_id=body.get("request_id"),
                    source_ref=body.get("source_ref")
                    or "Hydraulic 1000 Sandbox Replay 2026-09-20",
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "hydraulic_pressure": item,
                    },
                )

            if route == "/api/relational/simulator/naughty-test/zero-mutation":
                item = RELATIONAL_CAP208_NT_ZERO_MUTATION_RECEIPT.run(
                    relation_id=body.get("relation_id"),
                    request_id=body.get("request_id"),
                    cap201_run_id=body.get("cap201_run_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "naughty_test_zero_mutation_receipt": item,
                    },
                )

            if route == "/api/relational/simulator/naughty-test/convergence":
                item = RELATIONAL_CAP207_NT_CONVERGENCE_CHECK.run(
                    relation_id=body.get("relation_id"),
                    request_id=body.get("request_id"),
                    cap201_run_id=body.get("cap201_run_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "naughty_test_convergence_check": item,
                    },
                )

            if route == "/api/relational/simulator/naughty-test/controller-initiator-metrics":
                item = RELATIONAL_CAP206_NT_CONTROLLER_INITIATOR_METRICS.run(
                    relation_id=body.get("relation_id"),
                    request_id=body.get("request_id"),
                    cap201_run_id=body.get("cap201_run_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "naughty_test_controller_initiator_metrics": item,
                    },
                )

            if route == "/api/relational/simulator/naughty-test/s-rung-distribution":
                item = RELATIONAL_CAP205_NT_S_RUNG_DISTRIBUTION.run(
                    relation_id=body.get("relation_id"),
                    request_id=body.get("request_id"),
                    cap201_run_id=body.get("cap201_run_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "naughty_test_s_rung_distribution": item,
                    },
                )

            if route == "/api/relational/simulator/naughty-test/r-rung-distribution":
                item = RELATIONAL_CAP204_NT_R_RUNG_DISTRIBUTION.run(
                    relation_id=body.get("relation_id"),
                    request_id=body.get("request_id"),
                    cap201_run_id=body.get("cap201_run_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "naughty_test_r_rung_distribution": item,
                    },
                )

            if route == "/api/relational/simulator/naughty-test/s-lattice":
                item = RELATIONAL_CAP203_NT_S_LATTICE.run(
                    relation_id=body.get("relation_id"),
                    request_id=body.get("request_id"),
                    cap201_run_id=body.get("cap201_run_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "naughty_test_s_lattice": item,
                    },
                )

            if route == "/api/relational/simulator/naughty-test/million-run":
                item = RELATIONAL_CAP202_NT_MILLION_RUN.run(
                    relation_id=body.get("relation_id"),
                    request_id=body.get("request_id"),
                    dependency_receipt_id=body.get(
                        "dependency_receipt_id"
                    ),
                    cap201_request_id=body.get("cap201_request_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "naughty_test_million_run": item,
                    },
                )

            if route == "/api/relational/simulator/naughty-test/monte-carlo":
                test_mode = bool(body.get("test_mode", False))
                if test_mode and not _bool_env(
                    "MSC_RELATIONAL_ALLOW_TEST_SIMULATION",
                    False,
                ):
                    return self.json(
                        403,
                        {
                            "ok": False,
                            "error": "relational_test_simulation_disabled",
                            "detail": (
                                "Reduced-count simulator runs are disabled "
                                "outside explicit test environments."
                            ),
                        },
                    )
                item = RELATIONAL_CAP201_NT_MONTE_CARLO.run(
                    relation_id=body.get("relation_id"),
                    request_id=body.get("request_id"),
                    dependency_receipt_id=body.get(
                        "dependency_receipt_id"
                    ),
                    simulation_count=int(
                        body.get("simulation_count", 1000000)
                    ),
                    test_mode=test_mode,
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "naughty_test_seeded_monte_carlo": item,
                    },
                )

            if route == "/api/relational/simulations":
                test_mode = bool(body.get("test_mode", False))
                if test_mode and not _bool_env("MSC_RELATIONAL_ALLOW_TEST_SIMULATION", False):
                    return self.json(
                        403,
                        {
                            "ok": False,
                            "error": "relational_test_simulation_disabled",
                            "detail": "Reduced-count simulator runs are disabled outside explicit test environments.",
                        },
                    )
                item = RELATIONAL_CALIBRATION.run_simulation(
                    body.get("relation_id"),
                    profile_id=body.get("profile_id"),
                    simulation_count=int(body.get("simulation_count", 1000000)),
                    test_mode=test_mode,
                    dependency_request_id=body.get(
                        "dependency_request_id"
                    ),
                    monte_carlo_request_id=body.get(
                        "monte_carlo_request_id"
                    ),
                    million_run_request_id=body.get(
                        "million_run_request_id"
                    ),
                    s_lattice_request_id=body.get(
                        "s_lattice_request_id"
                    ),
                    r_rung_distribution_request_id=body.get(
                        "r_rung_distribution_request_id"
                    ),
                    s_rung_distribution_request_id=body.get(
                        "s_rung_distribution_request_id"
                    ),
                    controller_initiator_metrics_request_id=body.get(
                        "controller_initiator_metrics_request_id"
                    ),
                    convergence_check_request_id=body.get(
                        "convergence_check_request_id"
                    ),
                    zero_mutation_request_id=body.get(
                        "zero_mutation_request_id"
                    ),
                )
                return self.json(201, item)

            if route == "/api/relational/historian/addenda":
                item = RELATIONAL_HISTORIAN.record_late_evidence_addendum(
                    relation_id=body.get("relation_id"),
                    close_date=body.get("close_date"),
                    evidence_event_id=body.get("evidence_event_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "addendum": item},
                )

            if route == "/api/relational/historian/calendar-alignments":
                item = RELATIONAL_HISTORIAN.align_calendar_locked_states(
                    relation_id=body.get("relation_id"),
                    historical_snapshot_id=body.get(
                        "historical_snapshot_id"
                    ),
                    current_snapshot_id=body.get(
                        "current_snapshot_id"
                    ),
                    historical_calendar_date=body.get(
                        "historical_calendar_date"
                    ),
                    current_calendar_date=body.get(
                        "current_calendar_date"
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "alignment": item},
                )

            if route == "/api/relational/historian/gaps":
                item = RELATIONAL_HISTORIAN.calculate_calendar_gap(
                    relation_id=body.get("relation_id"),
                    alignment_id=body.get("alignment_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "gap": item},
                )

            if route == "/api/relational/historian/gap-velocities":
                item = RELATIONAL_HISTORIAN.calculate_gap_velocity(
                    relation_id=body.get("relation_id"),
                    prior_gap_id=body.get("prior_gap_id"),
                    later_gap_id=body.get("later_gap_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "gap_velocity": item},
                )

            if route == "/api/relational/historian/morphology-comparisons":
                item = RELATIONAL_HISTORIAN.compare_calendar_morphology(
                    relation_id=body.get("relation_id"),
                    alignment_id=body.get("alignment_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "morphology_comparison": item},
                )

            if route == "/api/relational/historian/negative-controls":
                item = RELATIONAL_HISTORIAN.search_negative_controls(
                    relation_id=body.get("relation_id"),
                    candidate_key=body.get("candidate_key"),
                    context_regime=body.get("context_regime"),
                    domain=body.get("domain"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "negative_control_search": item},
                )

            if route == "/api/relational/historian/contradictory-examples":
                item = (
                    RELATIONAL_HISTORIAN.search_contradictory_examples(
                        relation_id=body.get("relation_id"),
                        claim_key=body.get("claim_key"),
                        context_regime=body.get("context_regime"),
                        domain=body.get("domain"),
                        note=body.get("note") or "",
                        actor=actor,
                    )
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "contradictory_example_search": item,
                    },
                )

            if route == "/api/relational/historian/regime-analogues":
                item = RELATIONAL_HISTORIAN.retrieve_regime_analogues(
                    relation_id=body.get("relation_id"),
                    current_episode_id=body.get("current_episode_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "regime_analogue_search": item},
                )

            if route == "/api/relational/historian/outcome-blind-reconstructions":
                item = (
                    RELATIONAL_HISTORIAN.reconstruct_outcome_blind_history(
                        relation_id=body.get("relation_id"),
                        historical_cutoff=body.get("historical_cutoff"),
                        note=body.get("note") or "",
                        actor=actor,
                    )
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "outcome_blind_reconstruction": item,
                    },
                )

            if route == "/api/relational/historian/source-bounded-histories":
                item = (
                    RELATIONAL_HISTORIAN.assess_source_bounded_history(
                        relation_id=body.get("relation_id"),
                        reconstruction_id=body.get(
                            "reconstruction_id"
                        ),
                        note=body.get("note") or "",
                        actor=actor,
                    )
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "source_bounded_history": item,
                    },
                )

            if route == "/api/relational/historian/lane-isolation-receipts":
                item = (
                    RELATIONAL_HISTORIAN
                    .assess_historical_live_lane_isolation(
                        relation_id=body.get("relation_id"),
                        note=body.get("note") or "",
                        actor=actor,
                    )
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "lane_isolation_receipt": item,
                    },
                )

            if route == "/api/relational/historian/late-history-reconstructions":
                item = (
                    RELATIONAL_HISTORIAN
                    .reconstruct_late_historical_addendum(
                        relation_id=body.get("relation_id"),
                        addendum_id=body.get("addendum_id"),
                        note=body.get("note") or "",
                        actor=actor,
                    )
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "late_history_reconstruction": item,
                    },
                )

            if route == "/api/relational/historian/sampling-bias-assessments":
                episode_ids = body.get("episode_ids")
                item = (
                    RELATIONAL_HISTORIAN.assess_sampling_bias(
                        relation_id=body.get("relation_id"),
                        episode_ids=(
                            episode_ids
                            if isinstance(episode_ids, list)
                            else None
                        ),
                        context_regime=body.get("context_regime"),
                        domain=body.get("domain"),
                        runtime_eligible_only=bool(
                            body.get("runtime_eligible_only", False)
                        ),
                        note=body.get("note") or "",
                        actor=actor,
                    )
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "sampling_bias_assessment": item,
                    },
                )

            if route == "/api/relational/historian/mode-boundaries":
                item = RELATIONAL_HISTORIAN.assess_mode_boundary(
                    relation_id=body.get("relation_id"),
                    requested_mode=body.get("requested_mode"),
                    through_sequence=body.get("through_sequence"),
                    knowledge_cutoff=body.get("knowledge_cutoff"),
                    prior_decision_id=body.get("prior_decision_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "mode_boundary": item},
                )

            if route == "/api/relational/wall/live/recalculate":
                # CAP-007: only explicitly authorized direct current-day packet;
                # native full runtime, never report-derived fabricated wall.
                if set(body) != {"command", "relation_id", "event_id", "request_id", "confirm_execute"}:
                    raise ValueError("CAP-007 requires exact packet, scope and confirmation fields")
                try:
                    item = RELATIONAL_CAP007_LIVE_WALL_COMMAND.execute(
                        command=body["command"],
                        relation_id=body["relation_id"],
                        event_id=body["event_id"],
                        request_id=body["request_id"],
                        confirmed=body["confirm_execute"],
                    )
                except PermissionError:
                    return self.json(403, {"ok": False, "error": "live_wall_recalculation_confirmation_required"})
                return self.json(200 if item["status"] == "NATIVE_RUNTIME_PASS_WALL_UNVERIFIED" else 409, item)

            if route == "/api/relational/analysis/data-center-metaphor":
                fields = {"relation_id", "request_id", "run_id", "confirm_record"}
                if set(body) != fields:
                    raise ValueError("CAP-246 exact data-center metaphor envelope required")
                try:
                    item = record_data_center_metaphor(**body, store=RELATIONAL_STORE)
                except PermissionError:
                    return self.json(403, {"ok": False, "error": "CAP-246 confirmation required"})
                return self.json(200 if item["deduplicated"] else 201, item)

            if route == "/api/relational/analysis/fuel-tank-metaphor":
                fields = {"relation_id", "request_id", "node_key", "coordinate_key",
                          "snapshot_id", "vapor_evaluation_id", "confirm_record"}
                if set(body) != fields:
                    raise ValueError("CAP-245 exact tank metaphor envelope required")
                try:
                    item = record_fuel_tank_metaphor(
                        **body, store=RELATIONAL_STORE, vapor=RELATIONAL_VAPOR_FIELD,
                    )
                except PermissionError:
                    return self.json(403, {"ok": False, "error": "CAP-245 confirmation required"})
                return self.json(200 if item["deduplicated"] else 201, item)

            if route == "/api/relational/analysis/house-diagnostic":
                # CAP-244: confirmed derived diagnostic receipt only.
                if set(body) != {"relation_id","request_id",
                                 "reliability_evaluation_id","confirm_record"}:
                    raise ValueError("CAP-244 exact house diagnostic envelope required")
                try:
                    item = record_house_diagnostic(
                        relation_id=body["relation_id"],request_id=body["request_id"],
                        reliability_evaluation_id=body["reliability_evaluation_id"],
                        confirm_record=body["confirm_record"],store=RELATIONAL_STORE,
                        reliability=RELATIONAL_IMPLEMENTATION_RELIABILITY,
                    )
                except PermissionError:
                    return self.json(403,{"ok":False,"error":"CAP-244 confirmation required"})
                return self.json(200 if item["deduplicated"] else 201,item)

            if route == "/api/relational/contextual-continuation":
                # CAP-018 scoped, owner-declared checkpoint only; never
                # infer an authenticated chat ID or execute an implicit task.
                pin_fields = {"command","mode","relation_id","scope_id",
                              "scope_role","request_id","source_event_id",
                              "prior_task","next_step","confirm_pin"}
                resolve_fields = {"command","mode","relation_id","scope_id",
                                  "scope_role","context_id"}
                if set(body) not in (pin_fields,resolve_fields):
                    raise ValueError("CAP-018 exact pin/resolve envelope required")
                if (set(body) == pin_fields and body["mode"] != "pin") or (
                    set(body) == resolve_fields and body["mode"] != "resolve"
                ):
                    raise ValueError("CAP-018 mode/envelope mismatch")
                try:
                    item = execute_contextual_continuation_command(
                        command=body["command"],mode=body["mode"],
                        relation_id=body["relation_id"],
                        scope_id=body["scope_id"],
                        scope_role=body["scope_role"],
                        store=RELATIONAL_STORE,
                        request_id=body.get("request_id"),
                        source_event_id=body.get("source_event_id"),
                        prior_task=body.get("prior_task"),
                        next_step=body.get("next_step"),
                        confirm_pin=body.get("confirm_pin"),
                        context_id=body.get("context_id"),
                    )
                except PermissionError:
                    return self.json(403,{"ok":False,"error":"CAP-018 pin confirmation required"})
                return self.json(201 if item["mode"] == "pin" else 200,item)

            if route == "/api/relational/evidence/source-trace":
                # CAP-017: exact source or decision reference, existing native
                # correction lineage; no automatic correction or source write.
                if set(body) != {"command","relation_id","claim",
                                 "target_kind","target_id","knowledge_cutoff"}:
                    raise ValueError("CAP-017 requires exact source trace envelope")
                item = execute_source_trace_command(
                    command=body["command"],relation_id=body["relation_id"],
                    claim=body["claim"],target_kind=body["target_kind"],
                    target_id=body["target_id"],
                    knowledge_cutoff=body["knowledge_cutoff"],
                    store=RELATIONAL_STORE,
                )
                return self.json(200,item)

            if route == "/api/relational/analysis/bias-challenge":
                # CAP-016: no automatic semantic belief, rebuttal, decision,
                # Historian search or wall/evidence/consent mutation.
                if set(body) != {"command","relation_id","claim",
                                 "support_event_ids","challenge_event_ids",
                                 "knowledge_cutoff"}:
                    raise ValueError("CAP-016 requires exact bounded evidence review fields")
                item = execute_bias_challenge_command(
                    command=body["command"],relation_id=body["relation_id"],
                    claim=body["claim"],support_event_ids=body["support_event_ids"],
                    challenge_event_ids=body["challenge_event_ids"],
                    knowledge_cutoff=body["knowledge_cutoff"],
                    store=RELATIONAL_STORE,
                )
                return self.json(200,item)

            if route == "/api/relational/wall/mode":
                # CAP-015 only: explicit current/formal/historical wall source
                # references; no numeric synthesis, runtime or replay writes.
                if set(body) != {"command","relation_id","lane"}:
                    raise ValueError("CAP-015 requires exact wall/explicit lane request")
                item = execute_wall_mode_command(
                    command=body["command"],
                    relation_id=body["relation_id"],
                    lane=body["lane"],
                    relational_store=RELATIONAL_STORE,
                    runtime=RELATIONAL_RUNTIME,
                    meter=RELATIONAL_CONVERSATION_METER,
                )
                return self.json(200,item)

            if route == "/api/relational/timeline/only":
                # CAP-014: bounded event chronology or append-only annotation,
                # never source/evidence edits, runtime replay or wall mutation.
                inspect_fields = {"command","relation_id","mode","limit","knowledge_cutoff"}
                annotation_fields = {"command","relation_id","mode","request_id",
                                     "event_id","annotation","confirm_annotation"}
                if set(body) not in (inspect_fields,annotation_fields):
                    raise ValueError("CAP-014 requires exact inspect or annotate envelope")
                if (set(body) == inspect_fields and body["mode"] != "inspect") or (
                    set(body) == annotation_fields and body["mode"] != "annotate"
                ):
                    raise ValueError("CAP-014 mode/envelope mismatch")
                try:
                    item = execute_timeline_only_command(
                        command=body["command"],relation_id=body["relation_id"],
                        mode=body["mode"],store=RELATIONAL_STORE,
                        limit=body.get("limit"),
                        knowledge_cutoff=body.get("knowledge_cutoff"),
                        event_id=body.get("event_id"),request_id=body.get("request_id"),
                        annotation=body.get("annotation"),
                        confirm_annotation=body.get("confirm_annotation"),
                    )
                except PermissionError:
                    return self.json(403,{"ok":False,"error":"CAP-014 annotation confirmation required"})
                return self.json(201 if item["mode"] == "annotate" else 200,item)

            if route == "/api/relational/runtime/recalibrate-command":
                # CAP-013: source archaeology + bounded owner-review request;
                # no candidate stage, historical replay, or calibration promotion.
                if set(body) != {"command","relation_id","request_id","source_lineage_id",
                                 "candidate_evaluation_id","validation_id","confirm_review"}:
                    raise ValueError("CAP-013 exact recalibration review fields required")
                try:
                    item = execute_recalibrate_command(
                        command=body["command"],
                        relation_id=body["relation_id"],
                        request_id=body["request_id"],
                        source_lineage_id=body["source_lineage_id"],
                        candidate_evaluation_id=body["candidate_evaluation_id"],
                        validation_id=body["validation_id"],
                        confirm_review=body["confirm_review"],
                        store=RELATIONAL_STORE,
                        candidate_staging=RELATIONAL_CALIBRATION_CANDIDATE_STAGING,
                        replay_validation=RELATIONAL_CALIBRATION_HISTORICAL_REPLAY,
                        append_only_promotion=RELATIONAL_CALIBRATION_APPEND_ONLY_PROMOTION,
                    )
                except PermissionError:
                    return self.json(403,{"ok":False,"error":"CAP-013 explicit review confirmation required"})
                return self.json(201,item)

            if route == "/api/relational/runtime/repair-command":
                # CAP-012: immutable repair case and pre-execution planning only.
                # CAP-240/241 test execution remains CLI-only and operator-gated.
                if set(body) != {"command","relation_id","request_id","subsystem","fault_kind","reproduction","defect_description","source_ref","confirm_log"}:
                    raise ValueError("CAP-012 requires exact repair log and source-claim fields")
                try:
                    item = execute_repair_command(
                        command=body["command"],
                        relation_id=body["relation_id"],
                        request_id=body["request_id"],
                        subsystem=body["subsystem"],
                        fault_kind=body["fault_kind"],
                        reproduction=body["reproduction"],
                        defect_description=body["defect_description"],
                        source_ref=body["source_ref"],
                        confirm_log=body["confirm_log"],
                        store=RELATIONAL_STORE,
                    )
                except PermissionError:
                    return self.json(403,{"ok":False,"error":"CAP-012 repair log confirmation required"})
                return self.json(201,item)

            if route == "/api/relational/runtime/save-update-integrate":
                if set(body) != {"command","relation_id","request_id","change_area","proposed_change","confirm_stage"}:
                    raise ValueError("CAP-011 exact staging fields required")
                try:
                    item = execute_save_update_integrate(
                        command=body["command"],relation_id=body["relation_id"],
                        request_id=body["request_id"],change_area=body["change_area"],
                        proposed_change=body["proposed_change"],
                        confirm_stage=body["confirm_stage"],store=RELATIONAL_STORE,
                    )
                except PermissionError:
                    return self.json(403,{"ok":False,"error":"CAP-011 confirmation required"})
                return self.json(201,item)

            if route == "/api/relational/ingest/packet/shorthand":
                # CAP-010: native exact-source intake only. Existing owner
                # role gate applies; no silent decoder or wall execution.
                text_fields = {"command", "relation_id", "request_id", "source_kind", "raw_text", "confirm_capture"}
                artifact_fields = {"command", "relation_id", "request_id", "source_kind", "artifact_id", "job_id", "confirm_capture"}
                if set(body) not in (text_fields, artifact_fields):
                    raise ValueError("CAP-010 packet intake requires exact text or artifact envelope")
                try:
                    item = RELATIONAL_CAP010_PACKET_INTAKE.execute(
                        command=body["command"],
                        relation_id=body["relation_id"],
                        request_id=body["request_id"],
                        source_kind=body["source_kind"],
                        confirmed=body["confirm_capture"],
                        raw_text=body.get("raw_text"),
                        artifact_id=body.get("artifact_id"),
                        job_id=body.get("job_id"),
                    )
                except PermissionError:
                    return self.json(403, {"ok": False, "error": "packet_capture_confirmation_required"})
                return self.json(200 if item["deduplicated"] else 201, item)

            if route == "/api/relational/status/shorthand":
                # CAP-009 read-only status across native heads, formal freeze,
                # today meter and bounded branch registry; no engine execution.
                if set(body) != {"command", "relation_id"}:
                    raise ValueError("CAP-009 status requires exactly command and relation_id")
                item = execute_current_status_shorthand(
                    command=body["command"],
                    relation_id=body["relation_id"],
                    relational_store=RELATIONAL_STORE,
                    runtime=RELATIONAL_RUNTIME,
                    meter=RELATIONAL_CONVERSATION_METER,
                )
                return self.json(200, item)

            if route == "/api/relational/historian/historical-live/compare":
                # CAP-008: only prior independently verified native Historian
                # receipts, never new align/gap/replay/calibration writes.
                if set(body) not in (
                    {"command", "relation_id"},
                    {"command", "relation_id", "historical_date", "live_date"},
                ):
                    raise ValueError("CAP-008 requires strict relation and optional matched calendar dates")
                item = execute_historical_live_comparison_command(
                    command=body["command"],
                    relation_id=body["relation_id"],
                    historical_date=body.get("historical_date"),
                    live_date=body.get("live_date"),
                    relational_store=RELATIONAL_STORE,
                    historian=RELATIONAL_HISTORIAN,
                )
                return self.json(200, item)

            if route == "/api/relational/historian/available-wall/command":
                # CAP-006: existing relational device role guard; source-only
                # read with no historian replay, mutation or live-wall promotion.
                if set(body) != {"command", "relation_id"}:
                    raise ValueError("CAP-006 historical wall command accepts only command and relation_id")
                item = execute_available_historical_wall_command(
                    command=body["command"],
                    relation_id=body["relation_id"],
                    relational_store=RELATIONAL_STORE,
                )
                return self.json(200, item)

            if route == "/api/relational/historian/reconstruction-cursors":
                item = (
                    RELATIONAL_HISTORIAN.resolve_historical_reconstruction_cursor(
                        relation_id=body.get("relation_id"),
                        note=body.get("note") or "",
                        actor=actor,
                    )
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "historical_reconstruction_cursor": item,
                    },
                )

            if route == "/api/relational/historian/growth-tracker-source-guards":
                item = (
                    RELATIONAL_HISTORIAN.assess_growth_tracker_source_guard(
                        relation_id=body.get("relation_id"),
                        local_date=body.get("local_date"),
                        through_sequence=body.get("through_sequence"),
                        note=body.get("note") or "",
                        actor=actor,
                    )
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "growth_tracker_source_guard": item,
                    },
                )

            if route == "/api/relational/historian/annotations":
                item = RELATIONAL_HISTORIAN.annotate_episode(
                    relation_id=body.get("relation_id"),
                    episode_id=body.get("episode_id"),
                    context_regime=body.get("context_regime") or "unknown",
                    domains=body.get("domains") if isinstance(body.get("domains"), list) else [],
                    control_role=body.get("control_role") or "unknown",
                    independence_key=body.get("independence_key"),
                    sampling_frame=body.get("sampling_frame"),
                    source_decision_id=body.get("source_decision_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(201, {"ok": True, "annotation": item})

            if route == "/api/relational/growth/opportunities":
                person_id = str(body.get("person_id") or "").strip()
                self._require_identity_person(person_id)
                item = RELATIONAL_GROWTH.upsert_opportunity(
                    relation_id=body.get("relation_id"),
                    person_id=person_id,
                    code=body.get("code"),
                    title=body.get("title"),
                    description=body.get("description") or "",
                    status=body.get("status") or "WATCH",
                    current_telemetry_observed=bool(body.get("current_telemetry_observed", False)),
                    telemetry_refs=body.get("telemetry_refs") if isinstance(body.get("telemetry_refs"), list) else [],
                    evidence=body.get("evidence") if isinstance(body.get("evidence"), dict) else {},
                    actor=actor,
                )
                return self.json(201, {"ok": True, "opportunity": item})

            if route == "/api/relational/growth/candidates":
                item = RELATIONAL_GROWTH.create_candidate(
                    relation_id=body.get("relation_id"),
                    opportunity_id=body.get("opportunity_id"),
                    title=body.get("title"),
                    description=body.get("description") or "",
                    current_relevance=float(body.get("current_relevance", 0)),
                    independent_actor_value=float(body.get("independent_actor_value", 0)),
                    evidence_strength=float(body.get("evidence_strength", 0)),
                    actionability=float(body.get("actionability", 0)),
                    relationship_probing_risk=float(body.get("relationship_probing_risk", 0)),
                    safety=body.get("safety") if isinstance(body.get("safety"), dict) else {},
                    facts=body.get("facts") if isinstance(body.get("facts"), dict) else {},
                    expected_outcome=body.get("expected_outcome") if isinstance(body.get("expected_outcome"), dict) else {},
                    actor=actor,
                )
                return self.json(201, {"ok": True, "candidate": item})

            if route == "/api/relational/growth/generate":
                item = RELATIONAL_GROWTH.generate_from_opportunities(
                    body.get("relation_id"),
                    actor=actor,
                )
                return self.json(200, item)

            if route == "/api/relational/growth/compete":
                item = RELATIONAL_GROWTH.compete(
                    body.get("relation_id"),
                    candidate_ids=body.get("candidate_ids") if isinstance(body.get("candidate_ids"), list) else None,
                    actor=actor,
                )
                return self.json(200, item)

            if route == "/api/relational/growth/feedback":
                person_id = str(body.get("actor_person_id") or "").strip() or None
                if person_id:
                    self._require_identity_person(person_id)
                item = RELATIONAL_GROWTH.record_feedback(
                    relation_id=body.get("relation_id"),
                    candidate_id=body.get("candidate_id"),
                    outcome_score=float(body.get("outcome_score", 0)),
                    expected_score=(
                        None if body.get("expected_score") is None
                        else float(body.get("expected_score"))
                    ),
                    notes=body.get("notes") or "",
                    actor_person_id=person_id,
                    actor=actor,
                )
                return self.json(201, item)

            if route == "/api/relational/measurement-cutovers":
                item = RELATIONAL_STORE.register_measurement_cutover(
                    relation_id=body.get("relation_id"),
                    from_architecture=body.get("from_architecture"),
                    to_architecture=body.get("to_architecture"),
                    effective_at=body.get("effective_at"),
                    source_horizon=body.get("source_horizon") or body.get("effective_at"),
                    reason=body.get("reason") or "",
                    source_kind=body.get("source_kind") or "manual",
                    source_ref=body.get("source_ref") or ("manual:" + __import__("uuid").uuid4().hex),
                    actor=actor,
                )
                return self.json(201, {"ok": True, "cutover": item})

            if route == "/api/relational/formal-states":
                item = RELATIONAL_STORE.set_formal_state(
                    relation_id=body.get("relation_id"),
                    domain=body.get("domain"),
                    state_kind=body.get("state_kind"),
                    subject_scope=body.get("subject_scope") or "mutual",
                    state_value=body.get("state_value"),
                    evidence_status=body.get("evidence_status") or "UNKNOWN",
                    confidence=float(body.get("confidence", 1.0)),
                    source_event_id=body.get("source_event_id"),
                    source_decision_id=body.get("source_decision_id"),
                    actor=actor,
                )
                return self.json(201, {"ok": True, "formal_state": item})

            if route == "/api/relational/process-states":
                item = RELATIONAL_STORE.set_process_state(
                    relation_id=body.get("relation_id"),
                    state_key=body.get("state_key"),
                    state_value=body.get("state_value"),
                    observability=body.get("observability") or "observed",
                    confidence=float(body.get("confidence", 0.5)),
                    source_event_id=body.get("source_event_id"),
                    source_decision_id=body.get("source_decision_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(201, {"ok": True, "process_state": item})

            if route == "/api/relational/calibration-overlay":
                item = RELATIONAL_OVERLAY.set_overlay(
                    relation_id=body.get("relation_id"),
                    node_key=body.get("node_key"),
                    coordinate_key=body.get("coordinate_key"),
                    operational_center=body.get("operational_center"),
                    calibration_center=body.get("calibration_center"),
                    calibration_tolerance=float(body.get("calibration_tolerance", 0)),
                    sensor_status=body.get("sensor_status") or "TAPED",
                    measurement_architecture=body.get("measurement_architecture") or "MSC-MUAC-0.3_R6",
                    source_kind=body.get("source_kind") or "manual",
                    source_ref=body.get("source_ref") or ("manual:" + __import__("uuid").uuid4().hex),
                    operational_snapshot_id=body.get("operational_snapshot_id"),
                    scale_min=body.get("scale_min"),
                    scale_max=body.get("scale_max"),
                    actor=actor,
                )
                return self.json(201, {"ok": True, "overlay": item})

            if route == "/api/relational/calibration-residuals":
                item = RELATIONAL_OVERLAY.record_residual(
                    relation_id=body.get("relation_id"),
                    overlay_id=body.get("overlay_id"),
                    independence_key=body.get("independence_key"),
                    anchor_type=body.get("anchor_type"),
                    informative_anchor=bool(body.get("informative_anchor", False)),
                    observed_event_class=body.get("observed_event_class") or "",
                    event_implied_direction=body.get("event_implied_direction") or "",
                    operational_wall_delta=body.get("operational_wall_delta"),
                    residual=body.get("residual"),
                    reason=body.get("reason") or "",
                    source_event_id=body.get("source_event_id"),
                    proposed_center=body.get("proposed_center"),
                    proposed_tolerance=body.get("proposed_tolerance"),
                    apply_update=bool(body.get("apply_update", False)),
                    sensor_status=body.get("sensor_status"),
                    actor=actor,
                )
                return self.json(201, item)

            if route == "/api/relational/floor-candidates":
                item = RELATIONAL_OVERLAY.create_floor_candidate(
                    relation_id=body.get("relation_id"),
                    node_key=body.get("node_key"),
                    coordinate_key=body.get("coordinate_key"),
                    current_floor=body.get("current_floor"),
                    proposed_floor=body.get("proposed_floor"),
                    independence_keys=body.get("independence_keys") if isinstance(body.get("independence_keys"), list) else [],
                    support_evaluation=body.get("support_evaluation") if isinstance(body.get("support_evaluation"), dict) else {},
                    source_ref=body.get("source_ref") or ("manual:" + __import__("uuid").uuid4().hex),
                    actor=actor,
                )
                return self.json(201, {"ok": True, "floor_candidate": item})

            floor_prefix = "/api/relational/floor-candidates/"
            if route.startswith(floor_prefix) and route.endswith("/promote"):
                floor_candidate_id = route[len(floor_prefix):-len("/promote")].strip("/")
                item = RELATIONAL_OVERLAY.promote_floor(
                    floor_candidate_id,
                    owner_confirmed=bool(body.get("owner_confirmed", False)),
                    actor=actor,
                )
                return self.json(200, {"ok": True, "floor_candidate": item})

            if route == "/api/relational/relations":
                person_a = str(body.get("person_a_id") or "").strip()
                person_b = str(body.get("person_b_id") or "").strip()
                self._require_identity_person(person_a)
                self._require_identity_person(person_b)
                item = RELATIONAL_STORE.create_relation(
                    person_a_id=person_a,
                    person_b_id=person_b,
                    label=body.get("label") or "",
                    architecture_version=body.get("architecture_version") or "MSC-RC7-GENERIC-1.0",
                    model_epoch=body.get("model_epoch") or "epoch-1",
                    metadata=body.get("metadata") if isinstance(body.get("metadata"), dict) else {},
                    actor=actor,
                )
                return self.json(201, {"ok": True, "relation": item})

            if route == "/api/relational/events":
                item = RELATIONAL_STORE.record_event(
                    relation_id=body.get("relation_id"),
                    source_kind=body.get("source_kind") or "manual",
                    source_ref=body.get("source_ref") or ("manual:" + __import__("uuid").uuid4().hex),
                    source_revision_id=body.get("source_revision_id") or "manual-v1",
                    evidence_unit_id=body.get("evidence_unit_id") or ("evidence:" + __import__("uuid").uuid4().hex),
                    event_time=body.get("event_time"),
                    available_to_engine_at=body.get("available_to_engine_at") or body.get("event_time"),
                    event_timezone=(
                        body.get("event_timezone")
                        or (
                            body.get("metadata", {}).get("source_timezone")
                            if isinstance(body.get("metadata"), dict)
                            else None
                        )
                    ),
                    source_tier=body.get("source_tier") or "tier1",
                    modality=body.get("modality") or "manual",
                    summary=body.get("summary") or "",
                    event_origin=body.get("event_origin") or "native",
                    episode_id=body.get("episode_id"),
                    channel=body.get("channel"),
                    actor_person_id=body.get("actor_person_id"),
                    target_person_id=body.get("target_person_id"),
                    concurrent_group=body.get("concurrent_group"),
                    causal_parent_ids=body.get("causal_parent_ids") if isinstance(body.get("causal_parent_ids"), list) else [],
                    coverage=body.get("coverage") if isinstance(body.get("coverage"), dict) else {},
                    source_cursor=body.get("source_cursor") if isinstance(body.get("source_cursor"), dict) else {},
                    metadata=body.get("metadata") if isinstance(body.get("metadata"), dict) else {},
                    supersedes_event_id=body.get("supersedes_event_id"),
                    actor=actor,
                )
                return self.json(201, {"ok": True, "event": item})

            if route == "/api/relational/transactions":
                item = RELATIONAL_STORE.start_transaction(
                    relation_id=body.get("relation_id"),
                    event_id=body.get("event_id"),
                    runtime_snapshot_id=body.get("runtime_snapshot_id") or ("runtime:" + __import__("uuid").uuid4().hex),
                    idempotency_key=body.get("idempotency_key"),
                    mode=body.get("mode") or "live",
                    model_epoch=body.get("model_epoch") or "epoch-1",
                    architecture_version=body.get("architecture_version") or "MSC-RC7-GENERIC-1.0",
                    pre_snapshot_id=body.get("pre_snapshot_id"),
                    actor=actor,
                )
                return self.json(201, {"ok": True, "transaction": item})

            tx_prefix = "/api/relational/transactions/"
            if route.startswith(tx_prefix):
                tail = route[len(tx_prefix):]
                tx_id, sep, action = tail.partition("/")
                state_map = {"validate": "validated", "commit": "committed", "abort": "aborted"}
                if not sep or not tx_id or action not in state_map:
                    return self.json(404, {"ok": False, "error": "relational_route_not_found"})
                item = RELATIONAL_STORE.set_transaction_state(
                    tx_id,
                    state_map[action],
                    post_snapshot_id=body.get("post_snapshot_id"),
                    abort_reason=body.get("abort_reason") or "",
                    actor=actor,
                )
                return self.json(200, {"ok": True, "transaction": item})

            if route == "/api/relational/decisions":
                item = RELATIONAL_STORE.record_decision(
                    relation_id=body.get("relation_id"),
                    event_id=body.get("event_id"),
                    engine=body.get("engine"),
                    decision_kind=body.get("decision_kind"),
                    decision=body.get("decision"),
                    confidence=float(body.get("confidence", 0.5)),
                    source_tier=body.get("source_tier") or "tier3",
                    model_epoch=body.get("model_epoch") or "epoch-1",
                    decision_schema=body.get("decision_schema"),
                    prestate=(
                        body.get("prestate")
                        if isinstance(body.get("prestate"), dict)
                        else {}
                    ),
                    source=(
                        body.get("source")
                        if isinstance(body.get("source"), dict)
                        else {}
                    ),
                    architecture_version=(
                        body.get("architecture_version")
                        or "MSC-RC7-GENERIC-1.0"
                    ),
                    accepted=bool(body.get("accepted", True)),
                    supersedes_decision_id=body.get("supersedes_decision_id"),
                    actor=actor,
                )
                return self.json(201, {"ok": True, "decision": item})

            if route == "/api/relational/reanalysis":
                validation = (
                    body.get("validation")
                    if isinstance(body.get("validation"), dict)
                    else {}
                )
                item = RELATIONAL_STORE.reanalyze_decision(
                    relation_id=body.get("relation_id"),
                    prior_decision_id=body.get("prior_decision_id"),
                    decision=body.get("decision"),
                    confidence=float(body.get("confidence", 0.5)),
                    model_epoch=body.get("model_epoch"),
                    decision_schema=body.get("decision_schema"),
                    architecture_version=(
                        body.get("architecture_version")
                        or "MSC-RC7-GENERIC-1.0"
                    ),
                    rationale=body.get("rationale") or "",
                    validation=validation,
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "reanalysis": item},
                )

            if route == "/api/relational/corrections":
                item = RELATIONAL_STORE.ingest_user_correction(
                    relation_id=body.get("relation_id"),
                    claim=(
                        body.get("claim")
                        if isinstance(body.get("claim"), dict)
                        else {}
                    ),
                    source_ref=body.get("source_ref"),
                    source_revision_id=body.get("source_revision_id"),
                    correction_time=body.get("correction_time"),
                    available_to_engine_at=body.get(
                        "available_to_engine_at"
                    ),
                    event_timezone=body.get("event_timezone"),
                    source_tier=body.get("source_tier") or "tier2",
                    idempotency_key=body.get("idempotency_key"),
                    target_event_id=body.get("target_event_id"),
                    target_decision_id=body.get(
                        "target_decision_id"
                    ),
                    source_recheck=(
                        body.get("source_recheck")
                        if isinstance(
                            body.get("source_recheck"),
                            dict,
                        )
                        else {}
                    ),
                    replacement_decision=body.get(
                        "replacement_decision"
                    ),
                    replacement_confidence=body.get(
                        "replacement_confidence"
                    ),
                    owner_validation=(
                        body.get("owner_validation")
                        if isinstance(
                            body.get("owner_validation"),
                            dict,
                        )
                        else {}
                    ),
                    model_epoch=body.get("model_epoch"),
                    decision_schema=body.get("decision_schema"),
                    architecture_version=body.get(
                        "architecture_version"
                    ),
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "correction": item},
                )

            if route == "/api/relational/actions/escalation":
                semantics = (
                    body.get("directionality_semantics")
                    if isinstance(
                        body.get("directionality_semantics"),
                        dict,
                    )
                    else (
                        body.get("directionality_semantics")
                        if body.get("directionality_semantics") is not None
                        else {}
                    )
                )
                item = RELATIONAL_STORE.classify_escalation(
                    relation_id=body.get("relation_id"),
                    prior_assessment_id=body.get(
                        "prior_assessment_id"
                    ),
                    current_assessment_id=body.get(
                        "current_assessment_id"
                    ),
                    directionality_semantics=semantics,
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "escalation_classification": item,
                    },
                )

            if route == "/api/relational/actions/reinitiation":
                semantics = (
                    body.get("separation_semantics")
                    if isinstance(
                        body.get("separation_semantics"),
                        dict,
                    )
                    else (
                        body.get("separation_semantics")
                        if body.get("separation_semantics") is not None
                        else {}
                    )
                )
                item = RELATIONAL_STORE.classify_reinitiation(
                    relation_id=body.get("relation_id"),
                    prior_episode_event_ids=body.get(
                        "prior_episode_event_ids"
                    ),
                    return_episode_event_ids=body.get(
                        "return_episode_event_ids"
                    ),
                    separation_semantics=semantics,
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "reinitiation_classification": item,
                    },
                )

            if route == "/api/relational/actions/sustain":
                semantics = (
                    body.get("continuity_semantics")
                    if isinstance(
                        body.get("continuity_semantics"),
                        dict,
                    )
                    else (
                        body.get("continuity_semantics")
                        if body.get("continuity_semantics") is not None
                        else {}
                    )
                )
                item = RELATIONAL_STORE.classify_sustain(
                    relation_id=body.get("relation_id"),
                    episode_event_ids=body.get("episode_event_ids"),
                    continuity_semantics=semantics,
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "sustain_classification": item},
                )

            if route == "/api/relational/evidence/targeted-return-credit":
                item = RELATIONAL_STORE.classify_targeted_return_credit(
                    relation_id=body.get("relation_id"),
                    topic_event_id=body.get("topic_event_id"),
                    return_event_id=body.get("return_event_id"),
                    transition_event_id=body.get(
                        "transition_event_id"
                    ),
                    attribution=body.get("attribution") or {},
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "targeted_return_credit_guard": item,
                    },
                )

            if route == "/api/relational/gates/support-mode-consent-guard-evaluations":
                item = RELATIONAL_SUPPORT_MODE_CONSENT_GUARD.evaluate(
                    relation_id=body.get("relation_id"),
                    source_event_id=body.get("source_event_id"),
                    gate_id=body.get("gate_id"),
                    future_action_key=body.get("future_action_key"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "support_mode_consent_guard_evaluation": item,
                    },
                )

            if route == "/api/relational/gates/distress-discussion-boundary-guard-evaluations":
                item = RELATIONAL_DISTRESS_DISCUSSION_BOUNDARY_GUARD.evaluate(
                    relation_id=body.get("relation_id"),
                    source_event_id=body.get("source_event_id"),
                    gate_id=body.get("gate_id"),
                    topic_key=body.get("topic_key"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "distress_discussion_boundary_guard_evaluation": item,
                    },
                )

            if route == "/api/relational/gates/boundary-respect-continuity-evaluations":
                item = RELATIONAL_BOUNDARY_RESPECT_CONTINUITY.evaluate(
                    relation_id=body.get("relation_id"),
                    source_event_id=body.get("source_event_id"),
                    gate_id=body.get("gate_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "boundary_respect_continuity_evaluation": item,
                    },
                )

            if route == "/api/relational/gates/no-probe-recommendation-evaluations":
                item = RELATIONAL_STORE.evaluate_no_probe_recommendation(
                    relation_id=body.get("relation_id"),
                    gate_id=body.get("gate_id"),
                    frontier_key=body.get("frontier_key"),
                    frontier_ref=body.get("frontier_ref"),
                    discussion_context=body.get(
                        "discussion_context"
                    ) or {},
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "no_probe_recommendation_evaluation": item,
                    },
                )

            if route == "/api/relational/gates/consent-probability-evaluations":
                item = RELATIONAL_STORE.evaluate_consent_probability(
                    relation_id=body.get("relation_id"),
                    gate_id=body.get("gate_id"),
                    action_key=body.get("action_key"),
                    action_ref=body.get("action_ref"),
                    model_output=body.get("model_output") or {},
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "consent_probability_evaluation": item,
                    },
                )

            if route == "/api/relational/gates/anti-romanticization-evaluations":
                item = RELATIONAL_STORE.evaluate_anti_romanticization(
                    relation_id=body.get("relation_id"),
                    registry_id=body.get("registry_id"),
                    packet_key=body.get("packet_key"),
                    packet_ref=body.get("packet_ref"),
                    source_packet=body.get("source_packet") or {},
                    current_state=body.get("current_state"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "anti_romanticization_evaluation": item,
                    },
                )

            if route == "/api/relational/gates/room-sleep-private-space-evaluations":
                item = RELATIONAL_STORE.evaluate_room_sleep_private_space(
                    relation_id=body.get("relation_id"),
                    registry_id=body.get("registry_id"),
                    gate_id=body.get("gate_id"),
                    action_key=body.get("action_key"),
                    action_ref=body.get("action_ref"),
                    private_space_context=body.get(
                        "private_space_context"
                    ) or {},
                    observational_context=body.get(
                        "observational_context"
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "room_sleep_private_space_evaluation": item,
                    },
                )

            if route == "/api/relational/gates/severe-intoxication-safety-evaluations":
                item = RELATIONAL_STORE.evaluate_severe_intoxication_safety(
                    relation_id=body.get("relation_id"),
                    registry_id=body.get("registry_id"),
                    gate_id=body.get("gate_id"),
                    action_key=body.get("action_key"),
                    action_ref=body.get("action_ref"),
                    intoxication_evidence=body.get(
                        "intoxication_evidence"
                    ) or {},
                    observational_context=body.get(
                        "observational_context"
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "severe_intoxication_safety_evaluation": item,
                    },
                )

            if route == "/api/relational/gates/status-distinction-evaluations":
                item = RELATIONAL_STORE.evaluate_boundary_status_distinction(
                    relation_id=body.get("relation_id"),
                    registry_id=body.get("registry_id"),
                    status_key=body.get("status_key"),
                    status_scope=body.get("status_scope"),
                    coverage=body.get("coverage") or {},
                    gate_id=body.get("gate_id"),
                    preference_activity=body.get("preference_activity"),
                    direction=body.get("direction"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "boundary_status_distinction": item,
                    },
                )

            if route == "/api/relational/gates/conditional-boundary-evaluations":
                item = RELATIONAL_STORE.evaluate_conditional_boundary(
                    relation_id=body.get("relation_id"),
                    registry_id=body.get("registry_id"),
                    gate_id=body.get("gate_id"),
                    action_key=body.get("action_key"),
                    action_ref=body.get("action_ref"),
                    context=body.get("context") or {},
                    observational_context=body.get(
                        "observational_context"
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "conditional_boundary_evaluation": item,
                    },
                )

            if route == "/api/relational/gates/hard-boundary-evaluations":
                item = RELATIONAL_STORE.evaluate_hard_boundary(
                    relation_id=body.get("relation_id"),
                    registry_id=body.get("registry_id"),
                    gate_id=body.get("gate_id"),
                    action_key=body.get("action_key"),
                    action_ref=body.get("action_ref"),
                    applicability=body.get("applicability") or {},
                    observational_context=body.get(
                        "observational_context"
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "hard_boundary_evaluation": item,
                    },
                )

            if route == "/api/relational/actions/shared-time-agency":
                item = RELATIONAL_STORE.classify_shared_time_agency(
                    relation_id=body.get("relation_id"),
                    event_id=body.get("event_id"),
                    agency_semantics=body.get("agency_semantics") or {},
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "shared_time_agency_assessment": item,
                    },
                )

            if route == "/api/relational/actions/domain-separation":
                item = RELATIONAL_STORE.classify_domain_separation(
                    relation_id=body.get("relation_id"),
                    r_assessment_id=body.get("r_assessment_id"),
                    s_assessment_id=body.get("s_assessment_id"),
                    domain_semantics=body.get("domain_semantics") or {},
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "domain_separation_assessment": item,
                    },
                )

            if route == "/api/relational/actions/branch-steer":
                item = RELATIONAL_STORE.classify_branch_steer(
                    relation_id=body.get("relation_id"),
                    receive_distinction_id=body.get(
                        "receive_distinction_id"
                    ),
                    probe_assessment_id=body.get(
                        "probe_assessment_id"
                    ),
                    response_assessment_id=body.get(
                        "response_assessment_id"
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "branch_steer_classification": item,
                    },
                )

            if route == "/api/relational/actions/horizontal-agency":
                history = (
                    body.get("episode_history")
                    if isinstance(body.get("episode_history"), list)
                    else body.get("episode_history")
                )
                item = RELATIONAL_STORE.classify_horizontal_agency_progression(
                    relation_id=body.get("relation_id"),
                    episode_history=history,
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "horizontal_agency_progression": item,
                    },
                )

            if route == "/api/relational/actions/expressive-frontier":
                history = (
                    body.get("actor_history")
                    if isinstance(body.get("actor_history"), list)
                    else body.get("actor_history")
                )
                item = RELATIONAL_STORE.classify_expressive_frontier(
                    relation_id=body.get("relation_id"),
                    actor_history=history,
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "expressive_frontier": item,
                    },
                )

            if route == "/api/relational/actions/receive-frontier":
                history = (
                    body.get("action_history")
                    if isinstance(body.get("action_history"), list)
                    else body.get("action_history")
                )
                item = RELATIONAL_STORE.classify_receive_frontier(
                    relation_id=body.get("relation_id"),
                    action_history=history,
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "receive_frontier": item,
                    },
                )

            if route == "/api/relational/actions/receive-reciprocity":
                semantics = (
                    body.get("receive_semantics")
                    if isinstance(
                        body.get("receive_semantics"),
                        dict,
                    )
                    else (
                        body.get("receive_semantics")
                        if body.get("receive_semantics") is not None
                        else {}
                    )
                )
                item = RELATIONAL_STORE.classify_receive_reciprocity(
                    relation_id=body.get("relation_id"),
                    reciprocity_classification_id=body.get(
                        "reciprocity_classification_id"
                    ),
                    receive_semantics=semantics,
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "receive_reciprocity_distinction": item,
                    },
                )

            if route == "/api/relational/actions/reciprocity":
                semantics = (
                    body.get("response_semantics")
                    if isinstance(
                        body.get("response_semantics"),
                        dict,
                    )
                    else (
                        body.get("response_semantics")
                        if body.get("response_semantics") is not None
                        else {}
                    )
                )
                item = RELATIONAL_STORE.classify_reciprocity(
                    relation_id=body.get("relation_id"),
                    probe_event_id=body.get("probe_event_id"),
                    response_event_id=body.get("response_event_id"),
                    response_semantics=semantics,
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "reciprocity_classification": item},
                )

            if route == "/api/relational/actions/initiator":
                sequence = (
                    body.get("actor_sequence")
                    if isinstance(body.get("actor_sequence"), list)
                    else body.get("actor_sequence")
                )
                source_controlled = (
                    body.get("source_controlled")
                    if isinstance(body.get("source_controlled"), dict)
                    else (
                        body.get("source_controlled")
                        if body.get("source_controlled") is not None
                        else None
                    )
                )
                item = RELATIONAL_STORE.classify_initiator(
                    relation_id=body.get("relation_id"),
                    actor_sequence=sequence,
                    source_controlled=source_controlled,
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "initiator_classification": item},
                )

            if route == "/api/relational/actions/s-ladder":
                features = (
                    body.get("sexual_action_features")
                    if isinstance(
                        body.get("sexual_action_features"),
                        dict,
                    )
                    else {}
                )
                item = RELATIONAL_STORE.classify_s_action_ladder(
                    relation_id=body.get("relation_id"),
                    event_id=body.get("event_id"),
                    sexual_action_features=features,
                    actor_person_id=body.get("actor_person_id"),
                    target_person_id=body.get("target_person_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "s_action_ladder": item},
                )

            if route == "/api/relational/actions/r-ladder":
                features = (
                    body.get("romantic_action_features")
                    if isinstance(
                        body.get("romantic_action_features"),
                        dict,
                    )
                    else {}
                )
                item = RELATIONAL_STORE.classify_r_action_ladder(
                    relation_id=body.get("relation_id"),
                    event_id=body.get("event_id"),
                    romantic_action_features=features,
                    actor_person_id=body.get("actor_person_id"),
                    target_person_id=body.get("target_person_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {"ok": True, "r_action_ladder": item},
                )

            if route == "/api/relational/actions":
                item = RELATIONAL_STORE.record_action_observation(
                    relation_id=body.get("relation_id"),
                    event_id=body.get("event_id"),
                    domain=body.get("domain") or "general",
                    observed_or_received=body.get("observed_or_received") or "observed",
                    confidence=float(body.get("confidence", 0.5)),
                    decision_id=body.get("decision_id"),
                    actor_person_id=body.get("actor_person_id"),
                    target_person_id=body.get("target_person_id"),
                    response_occurred=body.get("response_occurred"),
                    response_mode=body.get("response_mode"),
                    semantic_valence=body.get("semantic_valence"),
                    comfort_state=body.get("comfort_state"),
                    directedness=body.get("directedness"),
                    reciprocity_level=body.get("reciprocity_level"),
                    initiator=body.get("initiator"),
                    sustain=body.get("sustain"),
                    reinitiation=body.get("reinitiation"),
                    escalation=body.get("escalation"),
                    target_class=body.get("target_class"),
                    constraint_state=body.get("constraint_state"),
                    gate_effect=body.get("gate_effect"),
                    content_intensity=body.get("content_intensity"),
                    dyadic_intensity=body.get("dyadic_intensity"),
                    trigger_dependency=body.get("trigger_dependency"),
                    metadata=body.get("metadata") if isinstance(body.get("metadata"), dict) else {},
                    actor=actor,
                )
                return self.json(201, {"ok": True, "action": item})

            if route == "/api/relational/gates":
                item = RELATIONAL_STORE.set_gate(
                    relation_id=body.get("relation_id"),
                    gate_key=body.get("gate_key"),
                    direction=body.get("direction") or "mutual",
                    gate_type=body.get("gate_type") or "unknown",
                    state=body.get("state") or "unknown",
                    consent_required=bool(body.get("consent_required", False)),
                    source_event_id=body.get("source_event_id"),
                    source_decision_id=body.get("source_decision_id"),
                    confidence=float(body.get("confidence", 1.0)),
                    note=body.get("note") or "",
                    authority="boundary_consent",
                    actor=actor,
                )
                return self.json(201, {"ok": True, "gate": item})

            if route == "/api/relational/snapshots":
                coords = body.get("coordinates") if isinstance(body.get("coordinates"), list) else []
                item = RELATIONAL_STORE.create_snapshot(
                    relation_id=body.get("relation_id"),
                    snapshot_kind=body.get("snapshot_kind") or "live",
                    as_of_time=body.get("as_of_time"),
                    coordinates=coords,
                    model_epoch=body.get("model_epoch") or "epoch-1",
                    architecture_version=body.get("architecture_version") or "MSC-RC7-GENERIC-1.0",
                    measurement_architecture=body.get("measurement_architecture") or "MSC-MUAC-0.3_R6",
                    parent_snapshot_id=body.get("parent_snapshot_id"),
                    event_id=body.get("event_id"),
                    immutable=bool(body.get("immutable", False)),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(201, {"ok": True, "snapshot": item})

            if route == "/api/relational/calibrations":
                item = RELATIONAL_STORE.record_calibration(
                    relation_id=body.get("relation_id"),
                    event_id=body.get("event_id"),
                    pre_snapshot_id=body.get("pre_snapshot_id"),
                    post_snapshot_id=body.get("post_snapshot_id"),
                    node_key=body.get("node_key"),
                    coordinate_key=body.get("coordinate_key"),
                    before=body.get("before"),
                    delta=body.get("delta"),
                    after=body.get("after"),
                    confidence=float(body.get("confidence", 0.5)),
                    rationale=body.get("rationale") or "",
                    model_epoch=body.get("model_epoch") or "epoch-1",
                    hard_evidence=bool(body.get("hard_evidence", False)),
                    actor=actor,
                )
                return self.json(201, {"ok": True, "calibration": item})

            if route == "/api/relational/context":
                item = RELATIONAL_STORE.add_context(
                    relation_id=body.get("relation_id"),
                    context_key=body.get("context_key"),
                    value=body.get("value"),
                    source_tier=body.get("source_tier") or "tier2",
                    confidence=float(body.get("confidence", 0.5)),
                    source_kind=body.get("source_kind") or "manual",
                    source_ref=body.get("source_ref") or ("manual:" + __import__("uuid").uuid4().hex),
                    status=body.get("status") or "active",
                    actor=actor,
                )
                return self.json(201, {"ok": True, "context": item})

            if route == "/api/relational/context/manual-prior-evaluations":
                item = RELATIONAL_CONTEXT_MANUAL.evaluate(
                    relation_id=body.get("relation_id"),
                    context_key=body.get("context_key"),
                    context_ids=body.get("context_ids"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "context_manual_prior_evaluation": item,
                    },
                )

            if route == "/api/relational/context/communication-style-prior-evaluations":
                item = RELATIONAL_COMMUNICATION_STYLE.evaluate(
                    relation_id=body.get("relation_id"),
                    style_key=body.get("style_key"),
                    context_ids=body.get("context_ids"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "communication_style_prior_evaluation": item,
                    },
                )

            if route == "/api/relational/context/autonomy-preference-prior-evaluations":
                item = RELATIONAL_AUTONOMY_PREFERENCE.evaluate(
                    relation_id=body.get("relation_id"),
                    preference_key=body.get("preference_key"),
                    context_ids=body.get("context_ids"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "autonomy_preference_prior_evaluation": item,
                    },
                )

            if route == "/api/relational/context/ordinary-life-pattern-prior-evaluations":
                item = RELATIONAL_ORDINARY_LIFE_PATTERN.evaluate(
                    relation_id=body.get("relation_id"),
                    pattern_key=body.get("pattern_key"),
                    context_ids=body.get("context_ids"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "ordinary_life_pattern_prior_evaluation": item,
                    },
                )

            if route == "/api/relational/context/implementation-reliability-evaluations":
                item = RELATIONAL_IMPLEMENTATION_RELIABILITY.evaluate(
                    relation_id=body.get("relation_id"),
                    horizon_kind=body.get("horizon_kind"),
                    promise_branch=body.get("promise_branch"),
                    follow_through_branch=body.get("follow_through_branch"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "implementation_reliability_evaluation": item,
                    },
                )

            if route == "/api/relational/integration/ordinary-life-evaluations":
                item = RELATIONAL_ORDINARY_LIFE_INTEGRATION.evaluate(
                    relation_id=body.get("relation_id"),
                    horizon_kind=body.get("horizon_kind"),
                    ordinary_life_packets=body.get("ordinary_life_packets"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "ordinary_life_integration_evaluation": item,
                    },
                )

            if route == "/api/relational/integration/family-child-bridge-evaluations":
                item = RELATIONAL_FAMILY_CHILD_BRIDGE.evaluate(
                    relation_id=body.get("relation_id"),
                    horizon_kind=body.get("horizon_kind"),
                    bridge_packets=body.get("bridge_packets"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "family_child_bridge_evaluation": item,
                    },
                )

            if route == "/api/relational/lane/topic-state-evaluations":
                item = RELATIONAL_TOPIC_LANE_STATE.evaluate(
                    relation_id=body.get("relation_id"),
                    horizon_kind=body.get("horizon_kind"),
                    topic_key=body.get("topic_key"),
                    topic_packet_history=body.get("topic_packet_history"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "topic_lane_state_evaluation": item,
                    },
                )

            if route == "/api/relational/integration/external-social-circle-evaluations":
                item = RELATIONAL_EXTERNAL_SOCIAL_CIRCLE_INTEGRATION.evaluate(
                    relation_id=body.get("relation_id"),
                    horizon_kind=body.get("horizon_kind"),
                    social_context_packets=body.get("social_context_packets"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "external_social_circle_integration_evaluation": item,
                    },
                )

            if route == "/api/relational/selection/formal-selection-hold-evaluations":
                item = RELATIONAL_FORMAL_SELECTION_HOLD.evaluate(
                    relation_id=body.get("relation_id"),
                    horizon_kind=body.get("horizon_kind"),
                    upper_band_packets=body.get("upper_band_packets"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "formal_selection_hold_evaluation": item,
                    },
                )

            if route == "/api/relational/ontology/relationship-system-title-evaluations":
                item = RELATIONAL_RELATIONSHIP_SYSTEM_TITLE.evaluate(
                    relation_id=body.get("relation_id"),
                    horizon_kind=body.get("horizon_kind"),
                    relationship_status_packets=body.get("relationship_status_packets"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "relationship_system_title_evaluation": item,
                    },
                )

            if route == "/api/relational/context/dyadic-attention-priority-evaluations":
                item = RELATIONAL_DYADIC_ATTENTION_PRIORITY.evaluate(
                    relation_id=body.get("relation_id"),
                    candidate_key=body.get("candidate_key"),
                    context_ids=body.get("context_ids"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "dyadic_attention_priority_evaluation": item,
                    },
                )

            if route == "/api/relational/shared-interface/c-te-ontology-evaluations":
                item = RELATIONAL_SHARED_INTERFACE_ONTOLOGY.evaluate(
                    relation_id=body.get("relation_id"),
                    evidence_event_ids=body.get("evidence_event_ids"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "shared_interface_ontology_evaluation": item,
                    },
                )

            if route == "/api/relational/shared-interface/c-state-evaluations":
                item = RELATIONAL_C_SHARED_INTERFACE_STATE.evaluate(
                    relation_id=body.get("relation_id"),
                    ontology_evaluation_id=body.get("ontology_evaluation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "c_shared_interface_state_evaluation": item,
                    },
                )

            if route == "/api/relational/core-wall/f-state-evaluations":
                item = RELATIONAL_F_FRIENDSHIP_STATE.evaluate(
                    relation_id=body.get("relation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "f_friendship_state_evaluation": item,
                    },
                )

            if route == "/api/relational/core-wall/i-state-evaluations":
                item = RELATIONAL_I_INTIMACY_STATE.evaluate(
                    relation_id=body.get("relation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "i_intimacy_state_evaluation": item,
                    },
                )

            if route == "/api/relational/core-wall/cp-state-evaluations":
                item = RELATIONAL_CP_CHOSEN_PERSON_STATE.evaluate(
                    relation_id=body.get("relation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "cp_chosen_person_state_evaluation": item,
                    },
                )

            if route == "/api/relational/core-wall/aff-state-evaluations":
                item = RELATIONAL_AFF_AFFECTION_STATE.evaluate(
                    relation_id=body.get("relation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "aff_affection_state_evaluation": item,
                    },
                )

            if route == "/api/relational/core-wall/private-affection-coregulation-evaluations":
                item = RELATIONAL_PRIVATE_AFFECTION_COREGULATION.evaluate(
                    relation_id=body.get("relation_id"),
                    source_event_id=body.get("source_event_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "private_affection_coregulation_evaluation": item,
                    },
                )

            if route == "/api/relational/r-domain/five-band-wall-evaluations":
                item = RELATIONAL_R_FIVE_BAND_WALL.evaluate(
                    relation_id=body.get("relation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "r_five_band_wall_evaluation": item,
                    },
                )

            if route == "/api/relational/s-domain/five-band-wall-evaluations":
                item = RELATIONAL_S_FIVE_BAND_WALL.evaluate(
                    relation_id=body.get("relation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "s_five_band_wall_evaluation": item,
                    },
                )

            if route == "/api/relational/rc-controller/vector-evaluations":
                item = RELATIONAL_RC_CONTROLLER_VECTOR.evaluate(
                    relation_id=body.get("relation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "rc_controller_vector_evaluation": item,
                    },
                )

            if route == "/api/relational/upper-band/dc-r6-diagnostic-evaluations":
                item = RELATIONAL_DC_R6_DIAGNOSTIC.evaluate(
                    relation_id=body.get("relation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "dc_r6_diagnostic_evaluation": item,
                    },
                )

            if route == "/api/relational/upper-band/rel-r6-diagnostic-evaluations":
                item = RELATIONAL_REL_R6_DIAGNOSTIC.evaluate(
                    relation_id=body.get("relation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "rel_r6_diagnostic_evaluation": item,
                    },
                )

            if route == "/api/relational/upper-band/gi-r6-diagnostic-evaluations":
                item = RELATIONAL_GI_R6_DIAGNOSTIC.evaluate(
                    relation_id=body.get("relation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "gi_r6_diagnostic_evaluation": item,
                    },
                )

            if route == "/api/relational/upper-band/ch-r6-diagnostic-evaluations":
                item = RELATIONAL_CH_R6_DIAGNOSTIC.evaluate(
                    relation_id=body.get("relation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "ch_r6_diagnostic_evaluation": item,
                    },
                )

            if route == "/api/relational/upper-band/behavioral-selection-coordinate-evaluations":
                item = RELATIONAL_BEHAVIORAL_SELECTION.evaluate(
                    relation_id=body.get("relation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "behavioral_selection_coordinate_evaluation": item,
                    },
                )

            if route == "/api/relational/upper-band/formal-selection-coordinate-evaluations":
                item = RELATIONAL_FORMAL_SELECTION.evaluate(
                    relation_id=body.get("relation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "formal_selection_coordinate_evaluation": item,
                    },
                )

            if route == "/api/relational/epistemic/known-observed-shadow-evaluations":
                item = RELATIONAL_KNOWN_OBSERVED_SHADOW.evaluate(
                    relation_id=body.get("relation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "known_observed_shadow_evaluation": item,
                    },
                )

            if route == "/api/relational/epistemic/local-nonproof-aggregate-absence-evaluations":
                aggregate_snapshot_ids = body.get("aggregate_snapshot_ids")
                item = RELATIONAL_LOCAL_NONPROOF_AGGREGATE_ABSENCE.evaluate(
                    relation_id=body.get("relation_id"),
                    local_snapshot_id=body.get("local_snapshot_id"),
                    aggregate_snapshot_ids=(
                        aggregate_snapshot_ids
                        if isinstance(aggregate_snapshot_ids, list)
                        else []
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "local_nonproof_aggregate_absence_evaluation": item,
                    },
                )

            if route == "/api/relational/semantic/love-observed-known-shadow-evaluations":
                love_evidence = body.get("love_evidence")
                item = RELATIONAL_LOVE_OBSERVED_KNOWN_SHADOW.evaluate(
                    relation_id=body.get("relation_id"),
                    snapshot_id=body.get("snapshot_id"),
                    love_evidence=(
                        love_evidence
                        if isinstance(love_evidence, list)
                        else []
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "love_observed_known_shadow_evaluation": item,
                    },
                )

            if route == "/api/relational/floor/structural-floor-level-evaluations":
                history_snapshot_ids = body.get("history_snapshot_ids")
                item = RELATIONAL_STRUCTURAL_FLOOR_LEVEL.evaluate(
                    relation_id=body.get("relation_id"),
                    node_key=body.get("node_key"),
                    coordinate_key=body.get("coordinate_key"),
                    history_snapshot_ids=(
                        history_snapshot_ids
                        if isinstance(history_snapshot_ids, list)
                        else []
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "structural_floor_level_evaluation": item,
                    },
                )

            if route == "/api/relational/floor/floor-confidence-evaluations":
                history_snapshot_ids = body.get("history_snapshot_ids")
                item = RELATIONAL_FLOOR_CONFIDENCE.evaluate(
                    relation_id=body.get("relation_id"),
                    node_key=body.get("node_key"),
                    coordinate_key=body.get("coordinate_key"),
                    history_snapshot_ids=(
                        history_snapshot_ids
                        if isinstance(history_snapshot_ids, list)
                        else []
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "floor_confidence_evaluation": item,
                    },
                )

            if route == "/api/relational/settlement/settlement-density-evaluations":
                independent_episodes = body.get("independent_episodes")
                item = RELATIONAL_SETTLEMENT_DENSITY.evaluate(
                    relation_id=body.get("relation_id"),
                    subject_key=body.get("subject_key"),
                    target_direction_key=body.get("target_direction_key"),
                    independent_episodes=(
                        independent_episodes
                        if isinstance(independent_episodes, list)
                        else []
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "settlement_density_evaluation": item,
                    },
                )

            if route == "/api/relational/frontier/frontier-model-evaluations":
                frontier_records = body.get("frontier_records")
                item = RELATIONAL_FRONTIER_MODEL.evaluate(
                    relation_id=body.get("relation_id"),
                    domain_key=body.get("domain_key"),
                    frontier_lane=body.get("frontier_lane"),
                    frontier_records=(
                        frontier_records
                        if isinstance(frontier_records, list)
                        else []
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "frontier_model_evaluation": item,
                    },
                )

            if route == "/api/relational/vapor/vapor-field-evaluations":
                micro_evidence_stack = body.get("micro_evidence_stack")
                item = RELATIONAL_VAPOR_FIELD.evaluate(
                    relation_id=body.get("relation_id"),
                    domain_key=body.get("domain_key"),
                    horizon_kind=body.get("horizon_kind"),
                    micro_evidence_stack=(
                        micro_evidence_stack
                        if isinstance(micro_evidence_stack, list)
                        else []
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "vapor_field_evaluation": item,
                    },
                )

            if route == "/api/relational/depth/inspectable-depth-evaluations":
                domain_events = body.get("domain_events")
                item = RELATIONAL_INSPECTABLE_DEPTH.evaluate(
                    relation_id=body.get("relation_id"),
                    domain_key=body.get("domain_key"),
                    horizon_kind=body.get("horizon_kind"),
                    domain_events=(
                        domain_events
                        if isinstance(domain_events, list)
                        else []
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "inspectable_depth_evaluation": item,
                    },
                )

            if route == "/api/relational/depth/state-valence-evaluations":
                valence_evidence = body.get("valence_evidence")
                item = RELATIONAL_STATE_VALENCE_ORTHOGONALITY.evaluate(
                    relation_id=body.get("relation_id"),
                    domain_key=body.get("domain_key"),
                    horizon_kind=body.get("horizon_kind"),
                    valence_evidence=(
                        valence_evidence
                        if isinstance(valence_evidence, list)
                        else []
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "state_valence_evaluation": item,
                    },
                )

            if route == "/api/relational/depth/selection-evaluations":
                selection_evidence = body.get("selection_evidence")
                item = RELATIONAL_SELECTION_ORTHOGONALITY.evaluate(
                    relation_id=body.get("relation_id"),
                    domain_key=body.get("domain_key"),
                    horizon_kind=body.get("horizon_kind"),
                    selection_evidence=(
                        selection_evidence
                        if isinstance(selection_evidence, list)
                        else []
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "selection_orthogonality_evaluation": item,
                    },
                )

            if route == "/api/relational/enactment/orthogonality-evaluations":
                enactment_evidence = body.get("enactment_evidence")
                item = RELATIONAL_ENACTMENT_ORTHOGONALITY.evaluate(
                    relation_id=body.get("relation_id"),
                    domain_key=body.get("domain_key"),
                    horizon_kind=body.get("horizon_kind"),
                    enactment_evidence=(
                        enactment_evidence
                        if isinstance(enactment_evidence, list)
                        else []
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "enactment_orthogonality_evaluation": item,
                    },
                )

            if route == "/api/relational/enactment/actor-romantic-evaluations":
                actor_evidence = body.get("actor_evidence")
                item = RELATIONAL_ACTOR_ROMANTIC_ENACTMENT.evaluate(
                    relation_id=body.get("relation_id"),
                    horizon_kind=body.get("horizon_kind"),
                    actor_evidence=(
                        actor_evidence
                        if isinstance(actor_evidence, list)
                        else []
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "actor_romantic_enactment_evaluation": item,
                    },
                )

            if route == "/api/relational/enactment/physical-evaluations":
                physical_evidence = body.get("physical_evidence")
                item = RELATIONAL_PHYSICAL_ENACTMENT_CHANNEL.evaluate(
                    relation_id=body.get("relation_id"),
                    horizon_kind=body.get("horizon_kind"),
                    physical_evidence=(
                        physical_evidence
                        if isinstance(physical_evidence, list)
                        else []
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "physical_enactment_evaluation": item,
                    },
                )

            if route == "/api/relational/enactment/relationship-evaluations":
                relationship_evidence = body.get("relationship_evidence")
                item = RELATIONAL_RELATIONSHIP_ENACTMENT_CHANNEL.evaluate(
                    relation_id=body.get("relation_id"),
                    horizon_kind=body.get("horizon_kind"),
                    relationship_evidence=(
                        relationship_evidence
                        if isinstance(relationship_evidence, list)
                        else []
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "relationship_enactment_evaluation": item,
                    },
                )

            if route == "/api/relational/bands/gap-evaluations":
                item = RELATIONAL_BAND_GAP_CALCULATION.evaluate(
                    relation_id=body.get("relation_id"),
                    domain_key=body.get("domain_key"),
                    pre_band_key=body.get("pre_band_key"),
                    post_band_key=body.get("post_band_key"),
                    pre_transition_ceiling=body.get("pre_transition_ceiling"),
                    post_transition_floor=body.get("post_transition_floor"),
                    adjacent=body.get("adjacent") is True,
                    source_ref=body.get("source_ref"),
                    source_tier=body.get("source_tier"),
                    source_identity=body.get("source_identity"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "band_gap_evaluation": item,
                    },
                )

            if route == "/api/relational/escalation/local-global-evaluations":
                item = RELATIONAL_LOCAL_GLOBAL_ESCALATION.evaluate(
                    relation_id=body.get("relation_id"),
                    horizon_kind=body.get("horizon_kind"),
                    local_lane_state=body.get("local_lane_state"),
                    global_wall_state=body.get("global_wall_state"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "local_global_escalation_evaluation": item,
                    },
                )

            if route == "/api/relational/settlement/high-state-evaluations":
                item = RELATIONAL_HIGH_STATE_SETTLEMENT_POLICY.evaluate(
                    relation_id=body.get("relation_id"),
                    horizon_kind=body.get("horizon_kind"),
                    high_state_wall=body.get("high_state_wall"),
                    recurrence_state=body.get("recurrence_state"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "high_state_settlement_evaluation": item,
                    },
                )

            if route == "/api/relational/telemetry":
                person_id = str(body.get("person_id") or "").strip()
                self._require_identity_person(person_id)
                item = RELATIONAL_STORE.record_actor_telemetry(
                    relation_id=body.get("relation_id"),
                    person_id=person_id,
                    metric_key=body.get("metric_key"),
                    value=body.get("value"),
                    source_tier=body.get("source_tier") or "tier2",
                    confidence=float(body.get("confidence", 1.0)),
                    source_kind=body.get("source_kind") or "self_report",
                    source_ref=body.get("source_ref") or ("manual:" + __import__("uuid").uuid4().hex),
                    observed_at=body.get("observed_at"),
                    actor=actor,
                )
                return self.json(201, {"ok": True, "telemetry": item})

            if route == "/api/relational/forecast/frozen-daily-evaluations":
                item = RELATIONAL_FROZEN_DAILY_FORECAST.evaluate(
                    relation_id=body.get("relation_id"),
                    forecast_date=body.get("forecast_date"),
                    evidence_cutoff=body.get("evidence_cutoff"),
                    state_at_cutoff=body.get("state_at_cutoff"),
                    forecast_output=body.get("forecast_output"),
                    historical=body.get("historical", False),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "frozen_daily_forecast_evaluation": item,
                    },
                )

            if route == "/api/relational/forecast/frozen-seven-day-evaluations":
                item = RELATIONAL_FROZEN_SEVEN_DAY_FORECAST.evaluate(
                    relation_id=body.get("relation_id"),
                    forecast_start_date=body.get("forecast_start_date"),
                    evidence_cutoff=body.get("evidence_cutoff"),
                    state_at_cutoff=body.get("state_at_cutoff"),
                    forecast_output=body.get("forecast_output"),
                    historical=body.get("historical", False),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "frozen_seven_day_forecast_evaluation": item,
                    },
                )

            if route == "/api/relational/forecast/frozen-long-range-evaluations":
                item = RELATIONAL_FROZEN_LONG_RANGE_FORECAST.evaluate(
                    relation_id=body.get("relation_id"),
                    forecast_start_date=body.get("forecast_start_date"),
                    forecast_end_date=body.get("forecast_end_date"),
                    evidence_cutoff=body.get("evidence_cutoff"),
                    state_at_cutoff=body.get("state_at_cutoff"),
                    forecast_output=body.get("forecast_output"),
                    historical=body.get("historical", False),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "frozen_long_range_forecast_evaluation": item,
                    },
                )

            if route == "/api/relational/forecast/prediction-register":
                item = RELATIONAL_CAP191_PREDICTIONS.register(
                    relation_id=body.get("relation_id"),
                    code=body.get("code"),
                    title=body.get("title"),
                    prediction_text=body.get("prediction_text"),
                    evidence_cutoff=body.get("evidence_cutoff"),
                    hit_conditions=body.get("hit_conditions"),
                    miss_conditions=body.get("miss_conditions"),
                    basis_event_ids=(
                        body.get("basis_event_ids")
                        if isinstance(body.get("basis_event_ids"), list)
                        else []
                    ),
                    observation_window=body.get("observation_window"),
                    confidence=body.get("confidence"),
                    naturalistic_only=body.get("naturalistic_only", True),
                    model_epoch=body.get("model_epoch") or "epoch-1",
                    source_ref=body.get("source_ref"),
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "prediction_register_entry": item,
                    },
                )

            if route == "/api/relational/forecast/outcome-scores":
                item = RELATIONAL_CAP192_OUTCOME_SCORING.score(
                    prediction_entry_id=body.get(
                        "prediction_entry_id"
                    ),
                    evidence_event_ids=(
                        body.get("evidence_event_ids")
                        if isinstance(
                            body.get("evidence_event_ids"),
                            list,
                        )
                        else []
                    ),
                    resolution_class=body.get("resolution_class"),
                    outcome_summary=body.get("outcome_summary"),
                    hit_criteria=(
                        body.get("hit_criteria")
                        if isinstance(body.get("hit_criteria"), dict)
                        else {}
                    ),
                    miss_criteria=(
                        body.get("miss_criteria")
                        if isinstance(body.get("miss_criteria"), dict)
                        else {}
                    ),
                    error_score=body.get("error_score"),
                    notes=body.get("notes") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "forecast_outcome_score": item,
                    },
                )

            if route == "/api/relational/growth/forecast-error-learning":
                item = RELATIONAL_CAP193_ERROR_LEARNING.learn(
                    score_id=body.get("score_id"),
                    actor_person_id=(
                        body.get("actor_person_id")
                        or self._actor_person_id()
                    ),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "forecast_error_learning": item,
                    },
                )

            if route == "/api/relational/forecast/type-decisions":
                item = RELATIONAL_CAP194_FORECAST_PREDICTION_TYPE.classify(
                    relation_id=body.get("relation_id"),
                    request_id=body.get("request_id"),
                    request_intent=body.get("request_intent"),
                    forecast_horizon=body.get("forecast_horizon"),
                    note=body.get("note") or "",
                    actor=actor,
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "forecast_prediction_type_decision": item,
                    },
                )

            if route == "/api/relational/forecast/simulation-firewall":
                item = (
                    RELATIONAL_CAP195_FORECAST_SIMULATION_FIREWALL
                    .evaluate(
                        relation_id=body.get("relation_id"),
                        request_id=body.get("request_id"),
                        object_type=body.get("object_type"),
                        authority=body.get("authority"),
                        object_ref=body.get("object_ref"),
                        object_schema=body.get("object_schema"),
                        note=body.get("note") or "",
                        actor=actor,
                    )
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "forecast_simulation_firewall": item,
                    },
                )

            if route == "/api/relational/forecasts":
                item = RELATIONAL_STORE.create_forecast(
                    relation_id=body.get("relation_id"),
                    evidence_cutoff=body.get("evidence_cutoff"),
                    claims=body.get("claims"),
                    falsification=body.get("falsification"),
                    basis_event_ids=body.get("basis_event_ids") if isinstance(body.get("basis_event_ids"), list) else [],
                    confidence=float(body.get("confidence", 0.5)),
                    model_epoch=body.get("model_epoch") or "epoch-1",
                    architecture_version=body.get("architecture_version") or "MSC-RC7-GENERIC-1.0",
                    actor=actor,
                )
                return self.json(201, {"ok": True, "forecast": item})

            forecast_prefix = "/api/relational/forecasts/"
            if route.startswith(forecast_prefix) and route.endswith("/resolve"):
                forecast_id = route[len(forecast_prefix):-len("/resolve")].strip("/")
                item = RELATIONAL_STORE.resolve_forecast(
                    forecast_id,
                    outcome=body.get("outcome"),
                    error_score=float(body.get("error_score", 0.0)),
                    actor=actor,
                )
                return self.json(200, {"ok": True, "forecast": item})

            if route == "/api/relational/exposures":
                item = RELATIONAL_STORE.record_exposure(
                    relation_id=body.get("relation_id"),
                    output_kind=body.get("output_kind"),
                    output_ref=body.get("output_ref"),
                    state=body.get("state") or "generated",
                    generated_at=body.get("generated_at"),
                    displayed_at=body.get("displayed_at"),
                    acknowledged_at=body.get("acknowledged_at"),
                    behaviorally_linked_at=body.get("behaviorally_linked_at"),
                    metadata=body.get("metadata") if isinstance(body.get("metadata"), dict) else {},
                    actor=actor,
                )
                return self.json(201, {"ok": True, "exposure": item})

            if route == "/api/relational/eod/alias/execute":
                # CAP-003: only a fully staged and operator-confirmed native
                # close may invoke the authoritative EOD coordinator.
                if set(body) != {
                    "command", "relation_id", "staged_close",
                    "confirm_close", "confirm_formal_freeze",
                }:
                    raise ValueError("formal EOD alias requires exact bounded preclose fields")
                try:
                    result = execute_eod_close_alias(
                        command=body["command"],
                        relation_id=body["relation_id"],
                        staged_close=body["staged_close"],
                        eod=RELATIONAL_EOD,
                        confirm_close=body["confirm_close"],
                        confirm_formal_freeze=body["confirm_formal_freeze"],
                        actor=self._actor_person_id() or "operator-unverified",
                    )
                except EODCloseNeedsContext:
                    return self.json(409, {
                        "ok": False, "error": "eod_close_requires_verified_staging_or_context",
                        "formal_close_executed": False,
                    })
                except PermissionError:
                    return self.json(403, {"ok": False, "error": "eod_close_explicit_confirmation_required"})
                return self.json(201 if result["ok"] else 409, result)

            if route == "/api/relational/eod":
                item = RELATIONAL_EOD.close_day(
                    relation_id=body.get("relation_id"),
                    close_date=body.get("close_date"),
                    snapshot_id=body.get("snapshot_id"),
                    source_horizon=body.get("source_horizon"),
                    summary=body.get("summary") or "",
                    weekly_goal_state=body.get("weekly_goal_state") if isinstance(body.get("weekly_goal_state"), dict) else {},
                    feature_outputs=body.get("feature_outputs") if isinstance(body.get("feature_outputs"), dict) else {},
                    dc_obs10=body.get("dc_obs10"),
                    live_calibration_overlay=body.get("live_calibration_overlay") if isinstance(body.get("live_calibration_overlay"), dict) else {},
                    floor_ratchet_decisions=body.get("floor_ratchet_decisions") if isinstance(body.get("floor_ratchet_decisions"), list) else [],
                    frontier_updates=body.get("frontier_updates") if isinstance(body.get("frontier_updates"), list) else [],
                    calibration_candidates=body.get("calibration_candidates") if isinstance(body.get("calibration_candidates"), list) else [],
                    unresolved_items=body.get("unresolved_items") if isinstance(body.get("unresolved_items"), list) else [],
                    open_cross_day_branches=body.get("open_cross_day_branches") if isinstance(body.get("open_cross_day_branches"), list) else [],
                    actor=actor,
                )
                return self.json(201, {"ok": True, "close": item})

            return self.json(404, {"ok": False, "error": "relational_route_not_found"})
        except KeyError as exc:
            return self.json(404, {"ok": False, "error": "relational_identity_or_entity_not_found", "detail": str(exc)})
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_relational_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "relational_runtime_error", "detail": str(exc)})

    def _calendar_mutation_allowed(self) -> bool:
        if not _bool_env("MSC_REQUIRE_CONNECTOR_ADMIN_ROLE", False):
            return True
        return self.headers.get("X-MSC-Device-Role", "").strip() == "owner_admin"

    def _calendar_denied(self) -> None:
        self.json(403, {"ok": False, "error": "owner_admin_device_required_for_calendar_mutation"})

    def _calendar_post(self, route: str) -> None:
        if not self._calendar_mutation_allowed():
            return self._calendar_denied()
        try:
            body = self._body_json()
            actor = self._actor_person_id() or body.get("actor") or "owner-admin"
            ingest_prefix = "/api/calendar/ingest-candidates/"
            if route.startswith(ingest_prefix) and route.endswith("/review"):
                candidate_id = route[len(ingest_prefix):-len("/review")].strip("/")
                if not candidate_id:
                    return self.json(404, {"ok": False, "error": "calendar_route_not_found"})
                item = _review_native_domain_ingest_candidate(
                    "calendar",
                    candidate_id,
                    body.get("action"),
                    reviewer=actor,
                    note=body.get("note") or "",
                )
                return self.json(200, {"ok": True, "candidate": item})
            if route == "/api/calendar/calendars":
                person_id = str(body.get("person_id") or "").strip()
                self._require_identity_person(person_id)
                item = CALENDAR_STORE.create_calendar(
                    person_id=person_id,
                    name=body.get("name"),
                    timezone=body.get("timezone"),
                    metadata=body.get("metadata") if isinstance(body.get("metadata"), dict) else {},
                    actor=actor,
                )
                return self.json(201, {"ok": True, "calendar": item})
            if route == "/api/calendar/events":
                person_id = str(body.get("person_id") or "").strip()
                self._require_identity_person(person_id)
                item = CALENDAR_STORE.add_event(
                    calendar_id=body.get("calendar_id"),
                    person_id=person_id,
                    event_kind=body.get("event_kind") or "event",
                    title=body.get("title"),
                    description=body.get("description") or "",
                    start_at=body.get("start_at"),
                    end_at=body.get("end_at"),
                    all_day=bool(body.get("all_day", False)),
                    timezone=body.get("timezone"),
                    location=body.get("location"),
                    recurrence_rule=body.get("recurrence_rule"),
                    status=body.get("status") or "confirmed",
                    source_kind=body.get("source_kind") or "manual",
                    source_ref=body.get("source_ref") or ("manual:" + __import__("uuid").uuid4().hex),
                    source_sha256=body.get("source_sha256"),
                    confidence=float(body.get("confidence", 1.0)),
                    metadata=body.get("metadata") if isinstance(body.get("metadata"), dict) else {},
                    supersedes_id=body.get("supersedes_id"),
                    participants=body.get("participants") if isinstance(body.get("participants"), list) else [],
                    actor=actor,
                )
                return self.json(201, {"ok": True, "event": item})
            if route == "/api/calendar/candidates":
                person_id = str(body.get("person_id") or "").strip() or None
                if person_id:
                    self._require_identity_person(person_id)
                item = CALENDAR_STORE.register_candidate(
                    person_id=person_id,
                    event_kind=body.get("event_kind") or "event",
                    title=body.get("title"),
                    start_at=body.get("start_at"),
                    end_at=body.get("end_at"),
                    all_day=bool(body.get("all_day", False)),
                    timezone=body.get("timezone"),
                    location=body.get("location"),
                    recurrence_rule=body.get("recurrence_rule"),
                    confidence=float(body.get("confidence", 0.7)),
                    source_kind=body.get("source_kind") or "manual_candidate",
                    source_ref=body.get("source_ref") or ("manual-candidate:" + __import__("uuid").uuid4().hex),
                    source_sha256=body.get("source_sha256"),
                    payload=body.get("payload") if isinstance(body.get("payload"), dict) else {},
                )
                return self.json(201, {"ok": True, "candidate": item})
            candidate_prefix = "/api/calendar/candidates/"
            if route.startswith(candidate_prefix) and route.endswith("/review"):
                candidate_id = route[len(candidate_prefix):-len("/review")].strip("/")
                if not candidate_id:
                    return self.json(404, {"ok": False, "error": "calendar_route_not_found"})
                person_id = str(body.get("person_id") or "").strip() or None
                if person_id:
                    self._require_identity_person(person_id)
                item = CALENDAR_STORE.review_candidate(
                    candidate_id,
                    body.get("action"),
                    reviewer=actor,
                    calendar_id=body.get("calendar_id"),
                    person_id=person_id,
                    note=body.get("note") or "",
                )
                return self.json(200, {"ok": True, "candidate": item})
            event_prefix = "/api/calendar/events/"
            if route.startswith(event_prefix) and route.endswith("/reminders"):
                event_id = route[len(event_prefix):-len("/reminders")].strip("/")
                if not event_id:
                    return self.json(404, {"ok": False, "error": "calendar_route_not_found"})
                item = CALENDAR_STORE.add_reminder(
                    event_id,
                    minutes_before=int(body.get("minutes_before", 0)),
                    method=body.get("method") or "notification",
                    actor=actor,
                )
                return self.json(201, {"ok": True, "reminder": item})
            if route.startswith(event_prefix) and route.endswith("/dependencies"):
                event_id = route[len(event_prefix):-len("/dependencies")].strip("/")
                if not event_id:
                    return self.json(404, {"ok": False, "error": "calendar_route_not_found"})
                item = CALENDAR_STORE.add_dependency(
                    event_id,
                    body.get("depends_on_event_id"),
                    relation=body.get("relation") or "depends_on",
                    actor=actor,
                )
                return self.json(201, {"ok": True, "dependency": item})
            return self.json(404, {"ok": False, "error": "calendar_route_not_found"})
        except KeyError as exc:
            return self.json(404, {"ok": False, "error": "calendar_identity_or_entity_not_found", "detail": str(exc)})
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_calendar_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "calendar_runtime_error", "detail": str(exc)})

    def _financial_mutation_allowed(self) -> bool:
        if not _bool_env("MSC_REQUIRE_CONNECTOR_ADMIN_ROLE", False):
            return True
        return self.headers.get("X-MSC-Device-Role", "").strip() == "owner_admin"

    def _financial_denied(self) -> None:
        self.json(403, {"ok": False, "error": "owner_admin_device_required_for_financial_mutation"})

    def _financial_post(self, route: str) -> None:
        if not self._financial_mutation_allowed():
            return self._financial_denied()
        try:
            body = self._body_json()
            actor = self._actor_person_id() or body.get("actor") or "owner-admin"
            ingest_prefix = "/api/financial/ingest-candidates/"
            if route.startswith(ingest_prefix) and route.endswith("/review"):
                candidate_id = route[len(ingest_prefix):-len("/review")].strip("/")
                if not candidate_id:
                    return self.json(404, {"ok": False, "error": "financial_route_not_found"})
                item = _review_native_domain_ingest_candidate(
                    "financial",
                    candidate_id,
                    body.get("action"),
                    reviewer=actor,
                    note=body.get("note") or "",
                )
                return self.json(200, {"ok": True, "candidate": item})
            if route == "/api/financial/institutions":
                item = FINANCIAL_STORE.create_institution(
                    body.get("name"),
                    body.get("institution_type") or "financial_institution",
                    metadata=body.get("metadata") if isinstance(body.get("metadata"), dict) else {},
                    actor=actor,
                )
                return self.json(201, {"ok": True, "institution": item})
            if route == "/api/financial/accounts":
                person_id = str(body.get("person_id") or "").strip()
                self._require_identity_person(person_id)
                item = FINANCIAL_STORE.create_account(
                    person_id=person_id,
                    name=body.get("name"),
                    account_type=body.get("account_type"),
                    currency=body.get("currency"),
                    institution_id=body.get("institution_id"),
                    external_ref=body.get("external_ref"),
                    metadata=body.get("metadata") if isinstance(body.get("metadata"), dict) else {},
                    actor=actor,
                )
                return self.json(201, {"ok": True, "account": item})
            if route == "/api/financial/transactions":
                account_id = str(body.get("account_id") or "").strip()
                account = FINANCIAL_STORE.get_account(account_id)
                self._require_identity_person(account["person_id"])
                item = FINANCIAL_STORE.add_transaction(
                    account_id=account_id,
                    occurred_at=body.get("occurred_at"),
                    posted_at=body.get("posted_at"),
                    amount_minor=body.get("amount_minor"),
                    currency=body.get("currency"),
                    description=body.get("description"),
                    merchant_id=body.get("merchant_id"),
                    category_id=body.get("category_id"),
                    transaction_type=body.get("transaction_type") or "other",
                    status=body.get("status") or "posted",
                    source_kind=body.get("source_kind") or "manual",
                    source_ref=body.get("source_ref") or ("manual:" + __import__("uuid").uuid4().hex),
                    source_sha256=body.get("source_sha256"),
                    confidence=float(body.get("confidence", 1.0)),
                    metadata=body.get("metadata") if isinstance(body.get("metadata"), dict) else {},
                    supersedes_id=body.get("supersedes_id"),
                    actor=actor,
                )
                return self.json(201, {"ok": True, "transaction": item})
            if route == "/api/financial/balances":
                account_id = str(body.get("account_id") or "").strip()
                account = FINANCIAL_STORE.get_account(account_id)
                self._require_identity_person(account["person_id"])
                item = FINANCIAL_STORE.add_balance_snapshot(
                    account_id=account_id,
                    balance_minor=body.get("balance_minor"),
                    available_minor=body.get("available_minor"),
                    currency=body.get("currency"),
                    observed_at=body.get("observed_at"),
                    source_kind=body.get("source_kind") or "manual",
                    source_ref=body.get("source_ref") or ("manual:" + __import__("uuid").uuid4().hex),
                    source_sha256=body.get("source_sha256"),
                    metadata=body.get("metadata") if isinstance(body.get("metadata"), dict) else {},
                    actor=actor,
                )
                return self.json(201, {"ok": True, "balance": item})
            if route == "/api/financial/obligations":
                person_id = str(body.get("person_id") or "").strip()
                self._require_identity_person(person_id)
                item = FINANCIAL_STORE.add_obligation(
                    person_id=person_id,
                    account_id=body.get("account_id"),
                    payee=body.get("payee"),
                    obligation_type=body.get("obligation_type") or "other",
                    amount_minor=body.get("amount_minor"),
                    currency=body.get("currency"),
                    cadence=body.get("cadence"),
                    next_due_at=body.get("next_due_at"),
                    source_kind=body.get("source_kind") or "manual",
                    source_ref=body.get("source_ref") or ("manual:" + __import__("uuid").uuid4().hex),
                    metadata=body.get("metadata") if isinstance(body.get("metadata"), dict) else {},
                    actor=actor,
                )
                return self.json(201, {"ok": True, "obligation": item})
            return self.json(404, {"ok": False, "error": "financial_route_not_found"})
        except KeyError as exc:
            return self.json(404, {"ok": False, "error": "financial_identity_or_entity_not_found", "detail": str(exc)})
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_financial_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "financial_runtime_error", "detail": str(exc)})

    def _generation_denied(self) -> None:
        self.json(403, {"ok": False, "error": "owner_admin_device_required_for_generation_mutation"})

    def _generation_post(self, route: str) -> None:
        if not self._generation_mutation_allowed():
            return self._generation_denied()
        try:
            body = self._body_json()
            if route == "/api/generation/jobs":
                person_ids = body.get("person_ids") or []
                if isinstance(person_ids, str):
                    person_ids = [x.strip() for x in person_ids.split(",") if x.strip()]
                if not isinstance(person_ids, list):
                    raise ValueError("person_ids must be a list or comma-separated string")
                context = generation_context(person_ids)
                provider = body.get("provider")
                if provider:
                    generation_provider_registry().get(provider, body.get("generator_kind"))
                job = GENERATION_STORE.create_job(
                    generator_kind=body.get("generator_kind"),
                    prompt=body.get("prompt"),
                    adult_mode=bool(body.get("adult_mode", False)),
                    subjects=body.get("subjects") if isinstance(body.get("subjects"), list) else [],
                    person_ids=person_ids,
                    style=body.get("style") if isinstance(body.get("style"), dict) else {},
                    context=context,
                    created_by=body.get("created_by") or "owner-admin",
                    provider=body.get("provider"),
                )
                return self.json(201, {"ok": True, "job": job})
            prefix = "/api/generation/jobs/"
            if route.startswith(prefix) and route.endswith("/execute"):
                job_id = route[len(prefix):-len("/execute")].strip("/")
                if not job_id:
                    return self.json(404, {"ok": False, "error": "generation_route_not_found"})
                job = GENERATION_STORE.get_job(job_id)
                actor = body.get("actor") or "owner-admin"
                if not job.get("provider"):
                    raise ValueError("generation job has no configured provider")
                GENERATION_STORE.set_status(job_id, "running", actor)
                try:
                    result = generation_provider_registry().execute(job)
                except ValueError as exc:
                    GENERATION_STORE.set_status(job_id, "failed", actor, error=str(exc))
                    return self.json(400, {"ok": False, "error": "generation_provider_configuration_error", "detail": str(exc)})
                except GenerationProviderError as exc:
                    GENERATION_STORE.set_status(job_id, "failed", actor, error=str(exc))
                    return self.json(502, {"ok": False, "error": "generation_provider_execution_error", "detail": str(exc)})
                completed = GENERATION_STORE.set_status(
                    job_id,
                    "completed",
                    actor,
                    output_refs=result["output_refs"],
                    error=None,
                )
                return self.json(200, {"ok": True, "job": completed, "provider_result": result})
            if route.startswith(prefix) and route.endswith("/status"):
                job_id = route[len(prefix):-len("/status")].strip("/")
                if not job_id:
                    return self.json(404, {"ok": False, "error": "generation_route_not_found"})
                job = GENERATION_STORE.set_status(
                    job_id,
                    body.get("status"),
                    body.get("actor") or "owner-admin",
                    output_refs=body.get("output_refs") if isinstance(body.get("output_refs"), list) else None,
                    error=body.get("error"),
                )
                return self.json(200, {"ok": True, "job": job})
            return self.json(404, {"ok": False, "error": "generation_route_not_found"})
        except KeyError as exc:
            return self.json(404, {"ok": False, "error": "generation_item_or_person_not_found", "detail": str(exc)})
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_generation_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "generation_runtime_error", "detail": str(exc)})

    def _project_post(self, route: str) -> None:
        if route.startswith(PROJECT_SCOPE_PREFIX):
            return scoped_http(self, PROJECT_REGISTRY, route, "POST")
        if self.headers.get("Authorization", "").startswith("Bearer ") or not self._connector_admin_allowed():
            return self._connector_admin_denied()
        try:
            body = self._body_json()
            prefix = "/api/projects/ingest-candidates/"
            if route.startswith(prefix) and route.endswith("/review"):
                candidate_id = route[len(prefix):-len("/review")].strip("/")
                if not candidate_id:
                    return self.json(
                        404,
                        {"ok": False, "error": "project_candidate_not_found"},
                    )
                actor = (
                    self._actor_person_id()
                    or body.get("actor")
                    or body.get("reviewer")
                    or "owner-admin"
                )
                candidate = _review_project_ingest_candidate(
                    candidate_id,
                    body.get("action"),
                    reviewer=str(actor),
                    note=str(body.get("note") or ""),
                )
                return self.json(
                    200,
                    {"ok": True, "candidate": candidate},
                )
            return self.json(
                404,
                {"ok": False, "error": "project_route_not_found"},
            )
        except KeyError as exc:
            return self.json(
                404,
                {
                    "ok": False,
                    "error": "project_candidate_not_found",
                    "detail": str(exc),
                },
            )
        except (TypeError, ValueError) as exc:
            return self.json(
                400,
                {
                    "ok": False,
                    "error": "invalid_project_request",
                    "detail": str(exc),
                },
            )
        except Exception as exc:
            return self.json(
                500,
                {
                    "ok": False,
                    "error": "project_runtime_error",
                    "detail": str(exc),
                },
            )

    def _migration_post(self, route: str) -> None:
        if not self._connector_admin_allowed():
            return self._connector_admin_denied()
        try:
            body = self._body_json()
            if route == "/api/migrations/translate":
                mapping = body.get("mapping") if isinstance(body.get("mapping"), dict) else {}
                if str(mapping.get("mode") or "").strip().lower() == "learning_thor_package":
                    preview = LearningThorSourceTranslator(
                        migration_source_discovery()
                    ).translate(body.get("source_id"))
                else:
                    preview = IdentitySourceTranslator(
                        migration_source_discovery()
                    ).translate(
                        body.get("source_id"),
                        mapping,
                    )
                return self.json(200, preview)
            if route == "/api/migrations/plans":
                bundle = body.get("bundle")
                if (
                    isinstance(bundle, dict)
                    and bundle.get("schema") == LEARNING_THOR_BUNDLE_SCHEMA
                ):
                    plan = MIGRATION_STORE.create_learning_thor_plan(
                        bundle,
                        body.get("actor") or "owner-admin",
                    )
                else:
                    plan = MIGRATION_STORE.create_identity_plan(
                        bundle,
                        body.get("actor") or "owner-admin",
                    )
                return self.json(201, {"ok": True, "plan": plan})
            prefix = "/api/migrations/plans/"
            if route.startswith(prefix):
                tail = route[len(prefix):]
                plan_id, sep, action = tail.partition("/")
                if not sep or not plan_id:
                    return self.json(404, {"ok": False, "error": "migration_route_not_found"})
                actor = body.get("actor") or "owner-admin"
                if action == "approve":
                    plan = MIGRATION_STORE.approve(
                        plan_id, actor, body.get("expected_sha256")
                    )
                elif action == "apply":
                    current = MIGRATION_STORE.get_plan(plan_id)
                    if current.get("migration_type") == "learning_thor":
                        try:
                            execution = execute_learning_thor_migration(
                                current,
                                migration_source_discovery(),
                                cognitive.integrated.INGEST_UPSTREAM,
                                timeout=float(
                                    os.environ.get(
                                        "MSC_MIGRATION_UPLOAD_TIMEOUT_SECONDS",
                                        "3600",
                                    )
                                ),
                            )
                        except LearningThorMigrationExecutionError as exc:
                            failed = MIGRATION_STORE.mark_learning_thor_failed(
                                plan_id,
                                actor,
                                str(exc),
                            )
                            return self.json(
                                502,
                                {
                                    "ok": False,
                                    "error": "learning_thor_migration_execution_failed",
                                    "detail": str(exc),
                                    "plan": failed,
                                },
                            )
                        plan = MIGRATION_STORE.mark_learning_thor_started(
                            plan_id,
                            actor,
                            execution,
                        )
                        return self.json(
                            200,
                            {
                                "ok": True,
                                "plan": plan,
                                "execution": execution,
                            },
                        )
                    plan = MIGRATION_STORE.apply_identity_plan(
                        plan_id,
                        IDENTITY_STORE,
                        actor,
                    )
                elif action == "rollback":
                    plan = MIGRATION_STORE.rollback_identity_plan(plan_id, IDENTITY_STORE, actor)
                elif action == "reconcile":
                    current = MIGRATION_STORE.get_plan(plan_id)
                    if current.get("migration_type") != "learning_thor":
                        raise ValueError("reconcile is only supported for Learning Thor plans")
                    report = learning_thor_migration_reconcile(plan_id, actor)
                    return self.json(200, {"ok": report.get("ok"), "report": report})
                elif action == "bootstrap-preview":
                    current = MIGRATION_STORE.get_plan(plan_id)
                    preview = preview_learning_thor_bootstrap(
                        current,
                        IDENTITY_STORE,
                    )
                    return self.json(200, preview)
                elif action == "bootstrap":
                    current = MIGRATION_STORE.get_plan(plan_id)
                    bootstrap = bootstrap_learning_thor_project(
                        current,
                        IDENTITY_STORE,
                        RELATIONAL_STORE,
                        actor_person_id=body.get("actor_person_id"),
                        counterpart_person_id=body.get("counterpart_person_id"),
                        owner_actor=actor,
                    )
                    plan = MIGRATION_STORE.record_learning_thor_project_binding(
                        plan_id,
                        actor,
                        bootstrap,
                    )
                    project_record = register_learning_thor_project_record(
                        plan,
                        bootstrap,
                        actor=actor,
                    )
                    ingest_target = next(
                        (
                            item
                            for item in (plan.get("targets") or [])
                            if item.get("target_kind") == "ingest_job"
                        ),
                        None,
                    )
                    ingest_job_ref = (
                        ingest_target.get("target_ref")
                        if isinstance(ingest_target, dict)
                        else ""
                    )
                    catchup = materialize_learning_thor_approved_replays(
                        ingest_job_ref,
                        actor=actor,
                    )
                    prediction_catchup = (
                        materialize_learning_thor_approved_predictions(
                            ingest_job_ref,
                            actor=actor,
                        )
                    )
                    project_state_catchup = (
                        materialize_learning_thor_approved_project_states(
                            ingest_job_ref,
                            actor=actor,
                        )
                    )
                    return self.json(
                        200,
                        {
                            "ok": bool(catchup.get("ok", True)),
                            "bootstrap": bootstrap,
                            "project": project_record,
                            "materialization": catchup,
                            "prediction_materialization": (
                                prediction_catchup
                            ),
                            "project_state_materialization": (
                                project_state_catchup
                            ),
                            "plan": plan,
                        },
                    )
                elif action == "runtime-start":
                    result = start_learning_thor_project_runtime(
                        plan_id,
                        actor=actor,
                        local_date=body.get("local_date"),
                    )
                    return self.json(200, result)
                elif action == "cancel":
                    plan = MIGRATION_STORE.cancel(plan_id, actor, note=body.get("note") or "")
                else:
                    return self.json(404, {"ok": False, "error": "migration_route_not_found"})
                return self.json(200, {"ok": True, "plan": plan})
            return self.json(404, {"ok": False, "error": "migration_route_not_found"})
        except KeyError as exc:
            return self.json(404, {"ok": False, "error": "migration_plan_not_found", "detail": str(exc)})
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_migration_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "migration_runtime_error", "detail": str(exc)})

    def _connector_admin_allowed(self) -> bool:
        if not _bool_env("MSC_REQUIRE_CONNECTOR_ADMIN_ROLE", False):
            return True
        return self.headers.get("X-MSC-Device-Role", "").strip() == "owner_admin"

    def _connector_admin_denied(self) -> None:
        self.json(403, {"ok": False, "error": "owner_admin_device_required"})

    def _connector_admin_post(self, route: str) -> None:
        if not self._connector_admin_allowed():
            return self._connector_admin_denied()
        try:
            body = self._body_json()
        except Exception as exc:
            return self.json(400, {"ok": False, "error": "invalid_connector_admin_request", "detail": str(exc)})
        if route == "/api/connector-admin/enrollments":
            status, payload = connector_admin_request("POST", "/internal/enrollments", body)
            return self.json(status, payload)
        if route == "/api/connector-admin/notifications":
            status, payload = connector_admin_request("POST", "/internal/notifications", body)
            return self.json(status, payload)
        prefix = "/api/connector-admin/devices/"
        if route.startswith(prefix):
            tail = route[len(prefix):]
            device_id, sep, action = tail.partition("/")
            if not sep or action not in {"approve", "revoke", "bind-person", "clear-person"} or not device_id:
                return self.json(404, {"ok": False, "error": "connector_admin_route_not_found"})
            if action == "bind-person":
                person_id = str(body.get("person_id") or "").strip()
                if not person_id:
                    return self.json(400, {"ok": False, "error": "person_id_required"})
                try:
                    IDENTITY_STORE.get_person(person_id)
                except KeyError:
                    return self.json(404, {"ok": False, "error": "identity_person_not_found"})
            safe_id = urllib.parse.quote(device_id, safe="")
            status, payload = connector_admin_request("POST", f"/internal/devices/{safe_id}/{action}", body)
            return self.json(status, payload)
        return self.json(404, {"ok": False, "error": "connector_admin_route_not_found"})

    def _maybe_notify_proxy_response(self, status: int, content_type: str | None, raw: bytes) -> None:
        if not (200 <= int(status) < 300):
            return
        if "json" not in str(content_type or "application/json").lower():
            return
        route = urllib.parse.urlparse(self.path).path.rstrip("/") or "/"
        try:
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                return
            if (
                self.command == "POST"
                and (route == "/api/ingest/upload" or _is_folder_batch_finalize_route(route))
            ):
                job = payload.get("job")
                if isinstance(job, dict):
                    _notify_ingest_job(
                        job,
                        fallback_name=str(payload.get("filename") or "Ingest upload"),
                    )
            elif self.command == "GET" and _is_scan_task_route(route):
                _notify_completed_scan_task_async(payload)
        except Exception as exc:
            print(f"[notification-fabric] ingest event parse failed: {exc}", flush=True)

    def _relay(self, status: int, content_type: str | None, raw: bytes) -> None:
        self._maybe_notify_proxy_response(status, content_type, raw)
        if 200 <= int(status) < 300 and "json" in str(content_type or "application/json").lower():
            route = urllib.parse.urlparse(self.path).path.rstrip("/") or "/"
            try:
                payload = json.loads(raw.decode("utf-8"))
                if isinstance(payload, dict):
                    if (
                        self.command == "POST"
                        and (
                            route in {"/api/ingest/upload", "/api/ingest/scan"}
                            or _is_folder_batch_finalize_route(route)
                        )
                    ):
                        _capture_ingest_sources_async(route, payload)
                    elif self.command == "POST" and _is_ingest_artifact_mutation_route(route):
                        _capture_ingest_artifact_mutation_async(payload)
                    elif self.command == "POST" and route == "/api/ingest/reanalyze":
                        _reproject_ingest_updates_async(
                            payload.get("updated") or []
                        )
                    elif self.command == "GET" and _is_scan_task_route(route):
                        _capture_completed_scan_task_async(payload)
            except Exception as exc:
                print(f"[learning-fabric] ingest response parse failed: {exc}", flush=True)
        return super()._relay(status, content_type, raw)

    def do_GET(self) -> None:
        if self._boot_read_held():
            return
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path.rstrip("/") or "/"

        # /msc is the stable client entrypoint. /master is retained only as a
        # compatibility alias and immediately lands on the canonical dashboard.
        if route in {"/", "/master"}:
            return self._redirect("/master/dashboard")
        if route == "/msc":
            return self._send_augmented_page(cognitive.integrated.DASHBOARD_PAGE, GLOBAL_PAGE_SCRIPTS + DASHBOARD_SCRIPTS)

        if route == "/master/migrations" and not self._connector_admin_allowed():
            return self._connector_admin_denied()
        if self._serve_canonical_page(route):
            return

        if route == "/master/remote":
            return self._send_augmented_page(REMOTE_PAGE, GLOBAL_PAGE_SCRIPTS)
        if route == "/master/notifications":
            return self._send_augmented_page(NOTIFICATIONS_PAGE, GLOBAL_PAGE_SCRIPTS)
        if route == "/master/connector":
            if not self._connector_admin_allowed():
                return self._connector_admin_denied()
            return self._send_augmented_page(CONNECTOR_PAGE, GLOBAL_PAGE_SCRIPTS)
        if parsed.path == "/api/decision/uncertainty-preservation-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            subject_key = str(
                (query.get("subject_key") or [""])[0]
            ).strip() or None
            target_scope = str(
                (query.get("target_scope") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = DECISION_UNCERTAINTY_PRESERVATION.list_evaluations(
                    subject_key=subject_key,
                    target_scope=target_scope,
                    limit=limit,
                )
                latest = DECISION_UNCERTAINTY_PRESERVATION.latest_evaluation(
                    subject_key=subject_key,
                    target_scope=target_scope,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-UNCERTAINTY-PRESERVATION-1.0",
                        "subject_key": subject_key,
                        "target_scope": target_scope,
                        "uncertainty_preservation": latest,
                        "uncertainty_preservation_evaluations": items,
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_uncertainty_preservation_query",
                        "detail": str(exc),
                    },
                )
        if parsed.path == "/api/remote/status":
            return self.json(200, remote_status())
        if parsed.path == "/api/storage/health":
            report = storage_health_state()
            return self.json(200 if report.get("ok") else 503, report)
        if parsed.path == "/api/migrations/state":
            if not self._connector_admin_allowed():
                return self._connector_admin_denied()
            migration_state = MIGRATION_STORE.state()
            migration_state["learning_thor_native_adapters"] = (
                learning_thor_adapter_state()
            )
            return self.json(200, migration_state)
        if route.startswith(PROJECT_SCOPE_PREFIX):
            return scoped_http(self, PROJECT_REGISTRY, route, "GET")
        if route.startswith("/api/projects/") and (self.headers.get("Authorization", "").startswith("Bearer ") or not self._connector_admin_allowed()):
            return self._connector_admin_denied()
        if parsed.path == "/api/projects/state":
            return self.json(200, PROJECT_REGISTRY.state())
        if route.startswith("/api/projects/"):
            project_id = urllib.parse.unquote(
                route[len("/api/projects/"):]
            ).strip("/")
            if not project_id:
                return self.json(
                    404,
                    {"ok": False, "error": "project_not_found"},
                )
            try:
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-PROJECT-REGISTRY-1.0",
                        "project": PROJECT_REGISTRY.get_project(project_id),
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "project_not_found"},
                )
        if parsed.path == "/api/migrations/sources":
            if not self._connector_admin_allowed():
                return self._connector_admin_denied()
            query = urllib.parse.parse_qs(parsed.query)
            try:
                max_files = int((query.get("max_files") or ["500"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_migration_source_limit"})
            try:
                return self.json(200, migration_source_inventory(max_files=max_files))
            except (TypeError, ValueError) as exc:
                return self.json(400, {"ok": False, "error": "invalid_migration_source_configuration", "detail": str(exc)})
        if route.startswith("/api/migrations/plans/"):
            if not self._connector_admin_allowed():
                return self._connector_admin_denied()
            plan_id = urllib.parse.unquote(route[len("/api/migrations/plans/"):])
            try:
                return self.json(200, {"ok": True, "plan": MIGRATION_STORE.get_plan(plan_id)})
            except KeyError:
                return self.json(404, {"ok": False, "error": "migration_plan_not_found"})
        if parsed.path == "/api/runtime/data-readiness":
            return self.json(200, data_readiness())
        if route.startswith("/api/identity/enrollment/"):
            from services.identity.msc_identity_enrollment_api import get
            return get(self, IDENTITY_STORE, route, parsed.query)
        if parsed.path == "/api/identity/state":
            payload = IDENTITY_STORE.state()
            payload["session_actor"] = {
                "person_id": self._actor_person_id() or None,
                "device_id": self._device_id() or None,
                "device_role": self._device_role() or None,
                "person_auth_required": self._person_auth_required(),
            }
            return self.json(200, payload)
        if parsed.path == "/api/identity/me":
            actor = self._actor_person_id()
            if not actor:
                return self.json(200, {
                    "ok": True,
                    "person_id": None,
                    "bound": False,
                    "device_id": self._device_id() or None,
                    "device_role": self._device_role() or None,
                    "person_auth_required": self._person_auth_required(),
                })
            try:
                person = IDENTITY_STORE.get_person(actor)
            except KeyError:
                return self.json(409, {
                    "ok": False,
                    "error": "bound_identity_person_not_found",
                    "person_id": actor,
                })
            return self.json(200, {
                "ok": True,
                "bound": True,
                "person_id": actor,
                "device_id": self._device_id() or None,
                "device_role": self._device_role() or None,
                **person,
            })
        if parsed.path == "/api/identity/mentions":
            query = urllib.parse.parse_qs(parsed.query)
            try:
                limit = int((query.get("limit") or ["100"])[0])
                offset = int((query.get("offset") or ["0"])[0])
                status = str(
                    (query.get("status") or [""])[0]
                ).strip() or None
                source_kind = str(
                    (query.get("source_kind") or [""])[0]
                ).strip() or None
                inventory = IDENTITY_STORE.mention_inventory(
                    status=status,
                    source_kind=source_kind,
                    limit=limit,
                    offset=offset,
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_identity_mention_inventory_request",
                        "detail": str(exc),
                    },
                )
            return self.json(200, inventory)
        if parsed.path == "/api/identity/access":
            query = urllib.parse.parse_qs(parsed.query)
            target = (query.get("person_id") or [""])[0]
            if not target:
                return self.json(400, {"ok": False, "error": "person_id_required"})
            actor = self._actor_person_id()
            if not actor:
                return self.json(200, {
                    "ok": True,
                    "bound": False,
                    "actor_person_id": None,
                    "target_person_id": target,
                    "permissions": [] if self._person_auth_required() else sorted(IDENTITY_STORE.state().get("permissions") or []),
                    "person_auth_required": self._person_auth_required(),
                })
            try:
                access = IDENTITY_STORE.access_for(actor, target)
                access["bound"] = True
                access["person_auth_required"] = self._person_auth_required()
                return self.json(200, access)
            except KeyError:
                return self.json(404, {"ok": False, "error": "identity_person_not_found"})
        if parsed.path == "/api/fabric/visualizer":
            query = urllib.parse.parse_qs(parsed.query)
            mode = str((query.get("mode") or ["fabric"])[0]).strip().lower()
            if mode != "ingest":
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "unsupported_visualizer_mode",
                        "supported_modes": ["ingest"],
                    },
                )
            try:
                limit = int((query.get("limit") or ["25"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_visualizer_limit"})
            report = fabric_ingest_lineage_state(limit=limit)
            return self.json(200 if report.get("ok") else 503, report)
        if parsed.path == "/api/native-ingest/acceptance":
            return self.json(200, ingest_acceptance_state())
        if parsed.path == "/api/native-ingest/projections":
            query = urllib.parse.parse_qs(parsed.query)
            artifact_id = str((query.get("artifact_id") or [""])[0]).strip()
            if artifact_id:
                return self.json(200, INGEST_PROJECTION_STORE.artifact_state(artifact_id))
            try:
                limit = int((query.get("limit") or ["100"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_projection_limit"})
            return self.json(200, INGEST_PROJECTION_STORE.state(limit=limit))
        if parsed.path == "/api/systems/state":
            query = urllib.parse.parse_qs(parsed.query)
            try:
                limit = int((query.get("limit") or ["200"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_system_registry_limit"})
            return self.json(200, _system_registry_runtime_state(limit=limit))
        if parsed.path.startswith("/api/systems/"):
            system_id = urllib.parse.unquote(
                parsed.path[len("/api/systems/"):]
            ).strip("/")
            if not system_id:
                return self.json(404, {"ok": False, "error": "system_registry_item_not_found"})
            try:
                detail = SYSTEM_REGISTRY.get(system_id)
                runtime_state = _system_registry_runtime_state(limit=2000)
                enriched = next(
                    (
                        item
                        for item in (runtime_state.get("systems") or [])
                        if str(item.get("system_id") or "") == system_id
                    ),
                    _system_runtime_item(detail),
                )
                enriched["events"] = detail.get("events") or []
                return self.json(
                    200,
                    {"ok": True, "system": enriched},
                )
            except KeyError:
                return self.json(404, {"ok": False, "error": "system_registry_item_not_found"})
        if parsed.path == "/api/relational/text-evidence":
            query = urllib.parse.parse_qs(parsed.query)
            event_id = str(
                (query.get("event_id") or [""])[0]
            ).strip()
            if not event_id:
                return self.json(
                    400,
                    {"ok": False, "error": "event_id_required"},
                )
            try:
                return self.json(
                    200,
                    {
                        "ok": True,
                        "text_evidence": (
                            RELATIONAL_STORE.text_evidence_for_event(
                                event_id
                            )
                        ),
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "text_evidence_not_found",
                    },
                )
        if parsed.path == "/api/relational/text-corrections":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            event_id = str(
                (query.get("event_id") or [""])[0]
            ).strip() or None
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                return self.json(
                    200,
                    {
                        "ok": True,
                        "text_corrections": (
                            RELATIONAL_STORE.text_correction_sequences(
                                relation_id,
                                event_id=event_id,
                                limit=limit,
                            )
                        ),
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_text_correction_query",
                        "detail": str(exc),
                    },
                )
        if parsed.path == "/api/relational/corrections":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                return self.json(
                    200,
                    {
                        "ok": True,
                        "corrections": (
                            RELATIONAL_STORE.correction_records(
                                relation_id,
                                limit=limit,
                            )
                        ),
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_correction_query",
                        "detail": str(exc),
                    },
                )
        if parsed.path == "/api/relational/decisions":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str((query.get("relation_id") or [""])[0]).strip()
            if not relation_id:
                return self.json(400, {"ok": False, "error": "relation_id_required"})
            try:
                limit = int((query.get("limit") or ["200"])[0])
                active_only = str(
                    (query.get("active_only") or ["false"])[0]
                ).strip().lower() in {"1", "true", "yes", "on"}
                return self.json(
                    200,
                    {
                        "ok": True,
                        "decisions": RELATIONAL_STORE.decision_records(
                            relation_id,
                            active_only=active_only,
                            limit=limit,
                        ),
                    },
                )
            except KeyError:
                return self.json(404, {"ok": False, "error": "relational_entity_not_found"})
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_decision_query",
                        "detail": str(exc),
                    },
                )
        if parsed.path == "/api/relational/evidence-known-at":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str((query.get("relation_id") or [""])[0]).strip()
            cutoff = str((query.get("cutoff") or [""])[0]).strip()
            if not relation_id:
                return self.json(400, {"ok": False, "error": "relation_id_required"})
            if not cutoff:
                return self.json(400, {"ok": False, "error": "knowledge_cutoff_required"})
            try:
                limit = int((query.get("limit") or ["1000"])[0])
                return self.json(
                    200,
                    RELATIONAL_STORE.events_as_known_at(
                        relation_id,
                        cutoff,
                        limit=limit,
                    ),
                )
            except KeyError:
                return self.json(404, {"ok": False, "error": "relational_entity_not_found"})
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_bitemporal_query",
                        "detail": str(exc),
                    },
                )
        # CAP-239: GET-only pinned regression fixture definitions.
        # Source files are hashed/read, never imported, collected or executed.
        # CAP-240: GET plan only; no web-triggered local test execution.
        # CAP-241: cross-owner preview only. Real suites are local-operator CLI only.
        # CAP-242: status only. Live validation writes are local-operator CLI,
        # not an HTTP mutation, and no run or owner acceptance is inferred.
        # CAP-243: metadata readback only; registry cannot change a real
        # migration/deployment freeze or approve release, and HTTP cannot write.
        if parsed.path == "/api/repair/migration-freeze-defects":
            if not self._connector_admin_allowed():
                return self._connector_admin_denied()
            query = urllib.parse.parse_qs(parsed.query,keep_blank_values=True)
            try:
                if set(query)-{"limit"} or any(len(v)!=1 for v in query.values()):
                    raise ValueError("invalid migration freeze query")
                limit = int(query["limit"][0]) if "limit" in query else 100
                return self.json(200,MIGRATION_FREEZE_DEFECTS.state(limit=limit))
            except (TypeError,ValueError):
                return self.json(400,{
                    "ok":False,"error":"invalid_migration_freeze_defect_query"
                })
        if parsed.path == "/api/repair/pending-live-validations":
            if not self._connector_admin_allowed():
                return self._connector_admin_denied()
            query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
            try:
                if set(query) - {"limit"} or any(len(v) != 1 for v in query.values()):
                    raise ValueError("invalid pending live query")
                limit = int(query["limit"][0]) if "limit" in query else 100
                return self.json(200, PENDING_LIVE_VALIDATIONS.state(limit=limit))
            except (TypeError, ValueError):
                return self.json(400, {
                    "ok": False, "error": "invalid_pending_live_validation_query"
                })
        if parsed.path == "/api/repair/cross-regression/preview":
            query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
            required = {"subsystem", "fault_kind", "reproduction"}
            try:
                if set(query) != required or any(len(value) != 1 for value in query.values()):
                    raise ValueError("invalid cross regression query")
                return self.json(200, preview_cross_regression(
                    {key: query[key][0] for key in required}
                ))
            except (TypeError, ValueError):
                return self.json(400, {
                    "ok": False, "error": "invalid_cross_regression_preview"
                })
        if parsed.path == "/api/repair/focused-regression/preview":
            query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
            required = {"subsystem", "fault_kind", "reproduction"}
            try:
                if set(query) != required or any(len(v) != 1 for v in query.values()):
                    raise ValueError("invalid focused regression query")
                return self.json(200, preview_focused_regression(
                    {k: query[k][0] for k in required}
                ))
            except (ValueError, TypeError):
                return self.json(400, {
                    "ok": False, "error": "invalid_focused_regression_preview"
                })
        if parsed.path == "/api/repair/fixture-registry":
            query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
            try:
                if not query:
                    return self.json(200, build_fixture_registry())
                required = {"subsystem", "fault_kind", "reproduction"}
                if set(query) != required or any(len(value) != 1 for value in query.values()):
                    raise ValueError("invalid fixture query shape")
                return self.json(200, preview_fixture_for_fault(
                    {key: query[key][0] for key in required}
                ))
            except (TypeError, ValueError):
                return self.json(
                    400, {"ok": False, "error": "invalid_regression_fixture_query"}
                )
        if parsed.path == "/api/relational/dashboard/canonical":
            # CAP-214: read-only source-contract projection, no run, writeback,
            # inference or cross-relation state read when scope is unbound.
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str((query.get("relation_id") or [""])[0]).strip() or None
            try:
                if relation_id:
                    RELATIONAL_STORE.get_relation(relation_id)
                    scoped_state = RELATIONAL_STORE.state(relation_id, limit=200)
                    # CAP-234: read-only native prediction inventory for a
                    # separately redacted report; no preregistration or scoring.
                    scoped_state = {
                        **scoped_state,
                        "prediction_register_entries": RELATIONAL_CAP191_PREDICTIONS.list_entries(
                            relation_id, limit=200
                        ),
                        # CAP-235: four read-only, relation-scoped native
                        # calibration audit inventories; no evaluations,
                        # replay runs, profile promotion, or writeback.
                        "calibration_residual_evaluations": RELATIONAL_CALIBRATION_RESIDUAL_TRACKING.list_evaluations(
                            relation_id, limit=200
                        ),
                        "calibration_candidate_staging_evaluations": RELATIONAL_CALIBRATION_CANDIDATE_STAGING.list_evaluations(
                            relation_id, limit=200
                        ),
                        "calibration_historical_replay_validations": RELATIONAL_CALIBRATION_HISTORICAL_REPLAY.list_validations(
                            relation_id, limit=200
                        ),
                        "calibration_append_only_promotions": RELATIONAL_CALIBRATION_APPEND_ONLY_PROMOTION.list_promotions(
                            relation_id, limit=200
                        ),
                    }
                else:
                    scoped_state = None
                result = build_canonical_dashboard(
                    relation_id=relation_id,
                    relational_state=scoped_state,
                )
                return self.json(200, result)
            except KeyError:
                return self.json(
                    404, {"ok": False, "error": "relational_entity_not_found"}
                )
            except ValueError as exc:
                return self.json(
                    400, {"ok": False, "error": "invalid_canonical_dashboard_scope",
                          "detail": str(exc)}
                )
        if parsed.path == "/api/relational/state":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str((query.get("relation_id") or [""])[0]).strip() or None
            try:
                limit = int((query.get("limit") or ["100"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_relational_limit"})
            try:
                return self.json(200, RELATIONAL_STORE.state(relation_id, limit=limit))
            except KeyError:
                return self.json(404, {"ok": False, "error": "relational_entity_not_found"})
        if parsed.path == "/api/relational/temporal/branch-resolutions":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            branch_id = str(
                (query.get("branch_id") or [""])[0]
            ).strip() or None
            resolution_kind = str(
                (query.get("resolution_kind") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["500"])[0])
                resolutions = (
                    RELATIONAL_RUNTIME.list_branch_resolutions(
                        relation_id,
                        branch_id=branch_id,
                        resolution_kind=resolution_kind,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-CROSS-DAY-BRANCH-1.0",
                        "relation_id": relation_id,
                        "resolutions": resolutions,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_branch_resolution_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/temporal/pending-branches":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            status = str(
                (query.get("status") or [""])[0]
            ).strip() or None
            awaiting_person_id = str(
                (query.get("awaiting_person_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["500"])[0])
                branches = RELATIONAL_RUNTIME.list_pending_branches(
                    relation_id,
                    status=status,
                    awaiting_person_id=awaiting_person_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-CROSS-DAY-BRANCH-1.0",
                        "relation_id": relation_id,
                        "pending_branches": branches,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_pending_branch_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/temporal/cross-day-branch-carries":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            close_id = str(
                (query.get("close_id") or [""])[0]
            ).strip() or None
            branch_id = str(
                (query.get("branch_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["500"])[0])
                carries = (
                    RELATIONAL_RUNTIME.list_cross_day_branch_carries(
                        relation_id,
                        close_id=close_id,
                        branch_id=branch_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-CROSS-DAY-BRANCH-1.0",
                        "relation_id": relation_id,
                        "carries": carries,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_cross_day_branch_carry_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/temporal/travel-regimes":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            subject_person_id = str(
                (query.get("subject_person_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["500"])[0])
                regimes = RELATIONAL_RUNTIME.list_travel_regimes(
                    relation_id,
                    subject_person_id=subject_person_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-RELATIONAL-TRAVEL-REGIME-1.0",
                        "relation_id": relation_id,
                        "regimes": regimes,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_relational_travel_regime_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/temporal/travel-regime-assessments":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            subject_person_id = str(
                (query.get("subject_person_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["500"])[0])
                assessments = (
                    RELATIONAL_RUNTIME.list_travel_regime_assessments(
                        relation_id,
                        subject_person_id=subject_person_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-RELATIONAL-TRAVEL-REGIME-1.0",
                        "relation_id": relation_id,
                        "assessments": assessments,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_travel_regime_assessment_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/temporal/work-training-regimes":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            subject_person_id = str(
                (query.get("subject_person_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["500"])[0])
                regimes = RELATIONAL_RUNTIME.list_work_training_regimes(
                    relation_id,
                    subject_person_id=subject_person_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-WORK-TRAINING-REGIME-1.0",
                        "relation_id": relation_id,
                        "regimes": regimes,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_work_training_regime_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/temporal/work-training-regime-assessments":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            subject_person_id = str(
                (query.get("subject_person_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["500"])[0])
                assessments = (
                    RELATIONAL_RUNTIME.list_work_training_regime_assessments(
                        relation_id,
                        subject_person_id=subject_person_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-WORK-TRAINING-REGIME-1.0",
                        "relation_id": relation_id,
                        "assessments": assessments,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_work_training_regime_assessment_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/temporal/sleep-windows":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            subject_person_id = str(
                (query.get("subject_person_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["500"])[0])
                windows = RELATIONAL_RUNTIME.list_sleep_windows(
                    relation_id,
                    subject_person_id=subject_person_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-RELATIONAL-SLEEP-WINDOW-1.0",
                        "relation_id": relation_id,
                        "sleep_windows": windows,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_relational_sleep_window_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/temporal/sleep-window-assessments":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            subject_person_id = str(
                (query.get("subject_person_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["500"])[0])
                assessments = (
                    RELATIONAL_RUNTIME.list_sleep_window_assessments(
                        relation_id,
                        subject_person_id=subject_person_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-RELATIONAL-SLEEP-WINDOW-1.0",
                        "relation_id": relation_id,
                        "assessments": assessments,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_sleep_window_assessment_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/temporal/availability-boundaries":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            subject_person_id = str(
                (query.get("subject_person_id") or [""])[0]
            ).strip() or None
            channel_values = query.get("channel")
            channel = (
                str(channel_values[0]).strip()
                if channel_values
                else None
            )
            try:
                limit = int((query.get("limit") or ["500"])[0])
                boundaries = RELATIONAL_RUNTIME.list_availability_boundaries(
                    relation_id,
                    subject_person_id=subject_person_id,
                    channel=channel,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-AVAILABILITY-CENSORING-1.0",
                        "relation_id": relation_id,
                        "boundaries": boundaries,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_availability_boundary_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/temporal/availability-censoring":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            subject_person_id = str(
                (query.get("subject_person_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["500"])[0])
                assessments = (
                    RELATIONAL_RUNTIME.list_availability_censoring_assessments(
                        relation_id,
                        subject_person_id=subject_person_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-AVAILABILITY-CENSORING-1.0",
                        "relation_id": relation_id,
                        "assessments": assessments,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_availability_censoring_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/temporal/seen-reply":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            channel = str(
                (query.get("channel") or [""])[0]
            ).strip() or None
            context_regime = str(
                (query.get("context_regime") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                samples = (
                    RELATIONAL_RUNTIME.list_seen_reply_latency_samples(
                        relation_id,
                        channel=channel,
                        context_regime=context_regime,
                        limit=limit,
                    )
                )
                model = RELATIONAL_RUNTIME.seen_reply_latency_model(
                    relation_id,
                    channel=channel,
                    context_regime=context_regime,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-SEEN-REPLY-LATENCY-1.0",
                        "relation_id": relation_id,
                        "samples": samples,
                        "model": model,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_seen_reply_latency_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/temporal/sent-reply":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            channel = str(
                (query.get("channel") or [""])[0]
            ).strip() or None
            context_regime = str(
                (query.get("context_regime") or [""])[0]
            ).strip() or None
            eligible_raw = str(
                (query.get("eligible_only") or ["false"])[0]
            ).strip().lower()
            try:
                limit = int((query.get("limit") or ["200"])[0])
                samples = (
                    RELATIONAL_RUNTIME.list_sent_reply_latency_samples(
                        relation_id,
                        channel=channel,
                        context_regime=context_regime,
                        eligible_only=eligible_raw
                        in {"1", "true", "yes", "on"},
                        limit=limit,
                    )
                )
                model = RELATIONAL_RUNTIME.sent_reply_latency_model(
                    relation_id,
                    channel=channel,
                    context_regime=context_regime,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-SENT-REPLY-LATENCY-1.0",
                        "relation_id": relation_id,
                        "samples": samples,
                        "model": model,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_sent_reply_latency_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/runtime/temporal-model":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str((query.get("relation_id") or [""])[0]).strip()
            if not relation_id:
                return self.json(400, {"ok": False, "error": "relation_id_required"})
            return self.json(
                200,
                {
                    "ok": True,
                    "model": RELATIONAL_RUNTIME.temporal_model(
                        relation_id,
                        channel=str((query.get("channel") or [""])[0]).strip() or None,
                        context_regime=str((query.get("context_regime") or [""])[0]).strip() or None,
                        sample_kind=str((query.get("sample_kind") or ["post_view_latency"])[0]),
                    ),
                },
            )
        run_prefix = "/api/relational/runtime/runs/"
        if parsed.path.startswith(run_prefix):
            run_id = urllib.parse.unquote(parsed.path[len(run_prefix):]).strip("/")
            try:
                return self.json(200, RELATIONAL_RUNTIME.run_state(run_id))
            except KeyError:
                return self.json(404, {"ok": False, "error": "relational_runtime_run_not_found"})
        if parsed.path == "/api/relational/calibration/rs-threshold-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_RS_THRESHOLD_CALIBRATION.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-RS-THRESHOLD-CALIBRATION-1.0",
                        "relation_id": relation_id,
                        "rs_threshold_calibration_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_rs_threshold_calibration_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/calibration/freeze-policy-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CALIBRATION_FREEZE_POLICY.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-CALIBRATION-FREEZE-POLICY-1.0",
                        "relation_id": relation_id,
                        "calibration_freeze_policy_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_calibration_freeze_policy_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/calibration/center-hold-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            lane_key = str(
                (query.get("lane_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_AUTOMATIC_CENTER_HOLD.list_evaluations(
                    relation_id,
                    lane_key=lane_key,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-AUTOMATIC-CENTER-HOLD-1.0",
                        "relation_id": relation_id,
                        "lane_key": lane_key,
                        "automatic_center_hold_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_automatic_center_hold_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/calibration/confidence-strengthening-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            lane_key = str(
                (query.get("lane_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CONFIDENCE_STRENGTHENING_HOLD.list_evaluations(
                    relation_id,
                    lane_key=lane_key,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-CONFIDENCE-STRENGTHENING-UNDER-HOLD-1.0",
                        "relation_id": relation_id,
                        "lane_key": lane_key,
                        "confidence_strengthening_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_confidence_strengthening_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/calibration/residual-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CALIBRATION_RESIDUAL_TRACKING.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-CALIBRATION-RESIDUAL-TRACKING-1.0",
                        "relation_id": relation_id,
                        "calibration_residual_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_calibration_residual_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/calibration/candidate-staging-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            candidate_key = str(
                (query.get("candidate_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CALIBRATION_CANDIDATE_STAGING.list_evaluations(
                    relation_id,
                    candidate_key=candidate_key,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-CALIBRATION-CANDIDATE-STAGING-1.0",
                        "relation_id": relation_id,
                        "candidate_key": candidate_key,
                        "calibration_candidate_staging_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_calibration_candidate_staging_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/calibration/historical-replay-validations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            candidate_key = str(
                (query.get("candidate_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CALIBRATION_HISTORICAL_REPLAY.list_validations(
                    relation_id,
                    candidate_key=candidate_key,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-CALIBRATION-HISTORICAL-REPLAY-VALIDATION-1.0",
                        "relation_id": relation_id,
                        "candidate_key": candidate_key,
                        "calibration_historical_replay_validations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_calibration_historical_replay_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/calibration/append-only-promotions":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CALIBRATION_APPEND_ONLY_PROMOTION.list_promotions(
                    relation_id,
                    limit=limit,
                )
                current_head = RELATIONAL_CALIBRATION_APPEND_ONLY_PROMOTION.current_head(
                    relation_id
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-CALIBRATION-APPEND-ONLY-PROMOTION-1.0",
                        "relation_id": relation_id,
                        "current_head": current_head,
                        "calibration_append_only_promotions": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_calibration_append_only_promotion_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/thor/activation-alarm-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_THOR_ACTIVATION_ALARM.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-THOR-ACTIVATION-ALARM-STATE-1.0",
                        "relation_id": relation_id,
                        "thor_activation_alarm_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_thor_activation_alarm_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/thor/regulation-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_THOR_REGULATION.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-THOR-REGULATION-STATE-1.0",
                        "relation_id": relation_id,
                        "thor_regulation_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_thor_regulation_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/thor/suppression-regulation-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_SUPPRESSION_REGULATION.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-THOR-SUPPRESSION-REGULATION-DISTINCTION-1.0",
                        "relation_id": relation_id,
                        "suppression_regulation_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_suppression_regulation_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/thor/recovery-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_THOR_RECOVERY.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-THOR-RECOVERY-STATE-1.0",
                        "relation_id": relation_id,
                        "thor_recovery_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_thor_recovery_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/thor/ordinary-life-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_THOR_ORDINARY_LIFE.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-THOR-ORDINARY-LIFE-FUNCTIONING-1.0",
                        "relation_id": relation_id,
                        "thor_ordinary_life_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_thor_ordinary_life_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/thor/growth-skill-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                skill_id = str(
                    (query.get("skill_id") or [""])[0]
                ).strip()
                items = RELATIONAL_THOR_GROWTH_SKILL.list_evaluations(
                    relation_id,
                    skill_id=skill_id or None,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-THOR-GROWTH-SKILL-STATE-1.0",
                        "relation_id": relation_id,
                        "skill_id": skill_id or None,
                        "thor_growth_skill_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_thor_growth_skill_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/skill-automaticity-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                skill_id = str(
                    (query.get("skill_id") or [""])[0]
                ).strip()
                items = RELATIONAL_SKILL_AUTOMATICITY.list_evaluations(
                    relation_id,
                    skill_id=skill_id or None,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-SKILL-AUTOMATICITY-PROGRESSION-1.0",
                        "relation_id": relation_id,
                        "skill_id": skill_id or None,
                        "skill_automaticity_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_skill_automaticity_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/thor/readiness-competency-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            readiness_id = str(
                (query.get("readiness_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_READINESS_COMPETENCY.list_evaluations(
                    relation_id,
                    readiness_id=readiness_id,
                    limit=limit,
                )
                latest = RELATIONAL_READINESS_COMPETENCY.latest_evaluation(
                    relation_id,
                    readiness_id=readiness_id,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-READINESS-COMPETENCY-CHECK-1.0",
                        "relation_id": relation_id,
                        "readiness_id": readiness_id,
                        "readiness_competency_evaluation": latest,
                        "readiness_competency_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_readiness_competency_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/thor/growth-process-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            process_id = str(
                (query.get("process_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_THOR_GROWTH_PROCESS.list_evaluations(
                    relation_id,
                    process_id=process_id,
                    limit=limit,
                )
                latest = RELATIONAL_THOR_GROWTH_PROCESS.latest_evaluation(
                    relation_id,
                    process_id=process_id,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-THOR-GROWTH-PROCESS-LOOP-1.0",
                        "relation_id": relation_id,
                        "process_id": process_id,
                        "thor_growth_process_evaluation": latest,
                        "thor_growth_process_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_thor_growth_process_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/forecast/frozen-daily-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            forecast_date = str(
                (query.get("forecast_date") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_FROZEN_DAILY_FORECAST.list_evaluations(
                    relation_id,
                    forecast_date=forecast_date,
                    limit=limit,
                )
                latest = RELATIONAL_FROZEN_DAILY_FORECAST.latest_evaluation(
                    relation_id,
                    forecast_date=forecast_date,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-FROZEN-DAILY-FORECAST-1.0",
                        "relation_id": relation_id,
                        "forecast_date": forecast_date,
                        "frozen_daily_forecast_evaluation": latest,
                        "frozen_daily_forecast_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_frozen_daily_forecast_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/forecast/frozen-seven-day-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            forecast_start_date = str(
                (query.get("forecast_start_date") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_FROZEN_SEVEN_DAY_FORECAST.list_evaluations(
                    relation_id,
                    forecast_start_date=forecast_start_date,
                    limit=limit,
                )
                latest = RELATIONAL_FROZEN_SEVEN_DAY_FORECAST.latest_evaluation(
                    relation_id,
                    forecast_start_date=forecast_start_date,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-FROZEN-SEVEN-DAY-FORECAST-1.0",
                        "relation_id": relation_id,
                        "forecast_start_date": forecast_start_date,
                        "frozen_seven_day_forecast_evaluation": latest,
                        "frozen_seven_day_forecast_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_frozen_seven_day_forecast_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/forecast/frozen-long-range-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            forecast_start_date = str(
                (query.get("forecast_start_date") or [""])[0]
            ).strip() or None
            forecast_end_date = str(
                (query.get("forecast_end_date") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_FROZEN_LONG_RANGE_FORECAST.list_evaluations(
                    relation_id,
                    forecast_start_date=forecast_start_date,
                    forecast_end_date=forecast_end_date,
                    limit=limit,
                )
                latest = RELATIONAL_FROZEN_LONG_RANGE_FORECAST.latest_evaluation(
                    relation_id,
                    forecast_start_date=forecast_start_date,
                    forecast_end_date=forecast_end_date,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-FROZEN-LONG-RANGE-FORECAST-1.0",
                        "relation_id": relation_id,
                        "forecast_start_date": forecast_start_date,
                        "forecast_end_date": forecast_end_date,
                        "frozen_long_range_forecast_evaluation": latest,
                        "frozen_long_range_forecast_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_frozen_long_range_forecast_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/forecast/prediction-register":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            code = str(
                (query.get("code") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CAP191_PREDICTIONS.list_entries(
                    relation_id,
                    code=code,
                    limit=limit,
                )
                latest = RELATIONAL_CAP191_PREDICTIONS.latest_entry(
                    relation_id,
                    code=code,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-PREDICTION-REGISTER-1.0",
                        "relation_id": relation_id,
                        "code": code,
                        "prediction_register_entry": latest,
                        "prediction_register_entries": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_prediction_register_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/forecast/outcome-scores":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            prediction_entry_id = str(
                (query.get("prediction_entry_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CAP192_OUTCOME_SCORING.list_scores(
                    relation_id,
                    prediction_entry_id=prediction_entry_id,
                    limit=limit,
                )
                latest = RELATIONAL_CAP192_OUTCOME_SCORING.latest_score(
                    relation_id,
                    prediction_entry_id=prediction_entry_id,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-FORECAST-OUTCOME-SCORING-1.0",
                        "relation_id": relation_id,
                        "prediction_entry_id": prediction_entry_id,
                        "forecast_outcome_score": latest,
                        "forecast_outcome_scores": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_forecast_outcome_score_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/forecast-error-learning":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            score_id = str(
                (query.get("score_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CAP193_ERROR_LEARNING.list_learning(
                    relation_id,
                    score_id=score_id,
                    limit=limit,
                )
                latest = RELATIONAL_CAP193_ERROR_LEARNING.latest_learning(
                    relation_id,
                    score_id=score_id,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-FORECAST-ERROR-LEARNING-1.0",
                        "relation_id": relation_id,
                        "score_id": score_id,
                        "forecast_error_learning": latest,
                        "forecast_error_learning_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_forecast_error_learning_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/forecast/type-decisions":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            request_intent = str(
                (query.get("request_intent") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_CAP194_FORECAST_PREDICTION_TYPE
                    .list_decisions(
                        relation_id,
                        request_intent=request_intent,
                        limit=limit,
                    )
                )
                latest = (
                    RELATIONAL_CAP194_FORECAST_PREDICTION_TYPE
                    .latest_decision(
                        relation_id,
                        request_intent=request_intent,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": (
                            "MSC-FORECAST-PREDICTION-TYPE-"
                            "SEPARATION-1.0"
                        ),
                        "relation_id": relation_id,
                        "request_intent": request_intent,
                        "forecast_prediction_type_decision": latest,
                        "forecast_prediction_type_decisions": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": (
                            "invalid_forecast_prediction_type_query"
                        ),
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/forecast/simulation-firewall":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            object_type = str(
                (query.get("object_type") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_CAP195_FORECAST_SIMULATION_FIREWALL
                    .list_receipts(
                        relation_id,
                        object_type=object_type,
                        limit=limit,
                    )
                )
                latest = (
                    RELATIONAL_CAP195_FORECAST_SIMULATION_FIREWALL
                    .latest_receipt(
                        relation_id,
                        object_type=object_type,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": (
                            "MSC-FORECAST-SIMULATION-FIREWALL-1.0"
                        ),
                        "relation_id": relation_id,
                        "object_type": object_type,
                        "forecast_simulation_firewall": latest,
                        "forecast_simulation_firewall_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": (
                            "invalid_forecast_simulation_firewall_query"
                        ),
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/candidate-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_GROWTH_CANDIDATES.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-GROWTH-CANDIDATE-GENERATION-1.0",
                        "relation_id": relation_id,
                        "growth_candidate_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_growth_candidate_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/candidate-competition-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CANDIDATE_COMPETITION.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-GROWTH-CANDIDATE-COMPETITION-1.0",
                        "relation_id": relation_id,
                        "candidate_competition_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_candidate_competition_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/sirius-independent-benefit-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            candidate_id = str(
                (query.get("candidate_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_SIRIUS_INDEPENDENT_BENEFIT.list_evaluations(
                    relation_id,
                    candidate_id=candidate_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-SIRIUS-INDEPENDENT-BENEFIT-1.0",
                        "relation_id": relation_id,
                        "sirius_independent_benefit_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_sirius_independent_benefit_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/sirius-relationship-enabling-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            candidate_id = str(
                (query.get("candidate_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_SIRIUS_RELATIONSHIP_ENABLING.list_evaluations(
                    relation_id,
                    candidate_id=candidate_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-SIRIUS-RELATIONSHIP-ENABLING-1.0",
                        "relation_id": relation_id,
                        "sirius_relationship_enabling_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_sirius_relationship_enabling_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/sirius-compatibility-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            candidate_id = str(
                (query.get("candidate_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_SIRIUS_COMPATIBILITY.list_evaluations(
                    relation_id,
                    candidate_id=candidate_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-SIRIUS-COMPATIBILITY-1.0",
                        "relation_id": relation_id,
                        "sirius_compatibility_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_sirius_compatibility_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/sirius-self-erasure-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            candidate_id = str(
                (query.get("candidate_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_SIRIUS_SELF_ERASURE.list_evaluations(
                    relation_id,
                    candidate_id=candidate_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-SIRIUS-SELF-ERASURE-REJECTION-1.0",
                        "relation_id": relation_id,
                        "sirius_self_erasure_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_sirius_self_erasure_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/weekly-objective-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            week_key = str(
                (query.get("week_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_WEEKLY_GROWTH_OBJECTIVE.list_evaluations(
                    relation_id,
                    week_key=week_key,
                    limit=limit,
                )
                current = RELATIONAL_WEEKLY_GROWTH_OBJECTIVE.current_objective(
                    relation_id,
                    week_key=week_key,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-WEEKLY-GROWTH-OBJECTIVE-1.0",
                        "relation_id": relation_id,
                        "week_key": week_key,
                        "weekly_objective": current,
                        "weekly_objective_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_weekly_growth_objective_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/weekly-band-consolidation-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            week_key = str(
                (query.get("week_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_WEEKLY_BAND_CONSOLIDATION.list_evaluations(
                    relation_id,
                    week_key=week_key,
                    limit=limit,
                )
                latest = RELATIONAL_WEEKLY_BAND_CONSOLIDATION.latest_evaluation(
                    relation_id,
                    week_key=week_key,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-WEEKLY-BAND-CONSOLIDATION-1.0",
                        "relation_id": relation_id,
                        "week_key": week_key,
                        "weekly_band_consolidation": latest,
                        "weekly_band_consolidation_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_weekly_band_consolidation_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/eta-r-given-aff-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            week_key = str(
                (query.get("week_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_ETA_R_GIVEN_AFF.list_evaluations(
                    relation_id,
                    week_key=week_key,
                    limit=limit,
                )
                latest = RELATIONAL_ETA_R_GIVEN_AFF.latest_evaluation(
                    relation_id,
                    week_key=week_key,
                )
                summary = (
                    RELATIONAL_ETA_R_GIVEN_AFF.weekly_summary(
                        relation_id,
                        week_key=week_key,
                    )
                    if week_key
                    else None
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ETA-R-GIVEN-AFF-TRANSMISSION-1.0",
                        "relation_id": relation_id,
                        "week_key": week_key,
                        "eta_r_given_aff": latest,
                        "eta_r_given_aff_weekly_summary": summary,
                        "eta_r_given_aff_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_eta_r_given_aff_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/conversation-meter-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            local_date = str(
                (query.get("local_date") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CONVERSATION_METER.list_evaluations(
                    relation_id,
                    local_date=local_date,
                    limit=limit,
                )
                latest = RELATIONAL_CONVERSATION_METER.latest_evaluation(
                    relation_id,
                    local_date=local_date,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-CONVERSATION-METER-1.0",
                        "relation_id": relation_id,
                        "local_date": local_date,
                        "conversation_meter": latest,
                        "conversation_meter_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_conversation_meter_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/target-language-word-of-day-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            local_date = str(
                (query.get("local_date") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_TARGET_LANGUAGE_WORD_OF_DAY.list_evaluations(
                    relation_id,
                    local_date=local_date,
                    limit=limit,
                )
                latest = RELATIONAL_TARGET_LANGUAGE_WORD_OF_DAY.latest_evaluation(
                    relation_id,
                    local_date=local_date,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-TARGET-LANGUAGE-WORD-OF-DAY-1.0",
                        "relation_id": relation_id,
                        "local_date": local_date,
                        "target_language_word_of_day": latest,
                        "target_language_word_of_day_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_target_language_word_of_day_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/language-retention-credit-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            local_date = str(
                (query.get("local_date") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_LANGUAGE_RETENTION_CREDIT.list_evaluations(
                    relation_id,
                    local_date=local_date,
                    limit=limit,
                )
                latest = RELATIONAL_LANGUAGE_RETENTION_CREDIT.latest_evaluation(
                    relation_id,
                    local_date=local_date,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-LANGUAGE-RETENTION-CREDIT-1.0",
                        "relation_id": relation_id,
                        "local_date": local_date,
                        "language_retention_credit": latest,
                        "language_retention_credit_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_language_retention_credit_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/vocabulary-weekly-state-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            local_date = str(
                (query.get("local_date") or [""])[0]
            ).strip() or None
            week_key = str(
                (query.get("week_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_VOCABULARY_WEEKLY_STATE.list_evaluations(
                    relation_id,
                    local_date=local_date,
                    week_key=week_key,
                    limit=limit,
                )
                latest = RELATIONAL_VOCABULARY_WEEKLY_STATE.latest_evaluation(
                    relation_id,
                    local_date=local_date,
                    week_key=week_key,
                )
                current = (
                    RELATIONAL_VOCABULARY_WEEKLY_STATE.current_week_state(
                        relation_id,
                        local_date=local_date,
                        week_key=week_key,
                    )
                    if local_date or week_key
                    else None
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-VOCABULARY-WEEKLY-STATE-1.0",
                        "relation_id": relation_id,
                        "local_date": local_date,
                        "week_key": week_key,
                        "vocabulary_weekly_state": latest,
                        "current_week_state": current,
                        "vocabulary_weekly_state_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_vocabulary_weekly_state_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/acceptance-feedback-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            subject_key = str(
                (query.get("subject_key") or [""])[0]
            ).strip() or None
            local_date = str(
                (query.get("local_date") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_GROWTH_ACCEPTANCE_FEEDBACK.list_evaluations(
                    relation_id,
                    subject_key=subject_key,
                    local_date=local_date,
                    limit=limit,
                )
                latest = RELATIONAL_GROWTH_ACCEPTANCE_FEEDBACK.latest_evaluation(
                    relation_id,
                    subject_key=subject_key,
                    local_date=local_date,
                )
                progression = (
                    RELATIONAL_GROWTH_ACCEPTANCE_FEEDBACK.progression(
                        relation_id,
                        subject_key=subject_key,
                        limit=limit,
                    )
                    if subject_key is not None
                    else None
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-GROWTH-ACCEPTANCE-FEEDBACK-1.0",
                        "relation_id": relation_id,
                        "subject_key": subject_key,
                        "local_date": local_date,
                        "growth_acceptance_feedback": latest,
                        "growth_acceptance_feedback_evaluations": items,
                        "progression": progression,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_growth_acceptance_feedback_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/accepted-system-freeze-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            subject_key = str(
                (query.get("subject_key") or [""])[0]
            ).strip() or None
            local_date = str(
                (query.get("local_date") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_ACCEPTED_SYSTEM_FREEZE.list_evaluations(
                    relation_id,
                    subject_key=subject_key,
                    local_date=local_date,
                    limit=limit,
                )
                latest = RELATIONAL_ACCEPTED_SYSTEM_FREEZE.latest_evaluation(
                    relation_id,
                    subject_key=subject_key,
                    local_date=local_date,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ACCEPTED-SYSTEM-FREEZE-1.0",
                        "relation_id": relation_id,
                        "subject_key": subject_key,
                        "local_date": local_date,
                        "accepted_system_freeze": latest,
                        "accepted_system_freeze_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_accepted_system_freeze_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/thor/friends-not-telemetry-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            local_date = str(
                (query.get("local_date") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_FRIENDS_NOT_TELEMETRY.list_evaluations(
                    relation_id,
                    local_date=local_date,
                    limit=limit,
                )
                latest = RELATIONAL_FRIENDS_NOT_TELEMETRY.latest_evaluation(
                    relation_id,
                    local_date=local_date,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-FRIENDS-NOT-TELEMETRY-1.0",
                        "relation_id": relation_id,
                        "local_date": local_date,
                        "friends_not_telemetry": latest,
                        "friends_not_telemetry_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_friends_not_telemetry_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/thor/care-control-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CARE_CONTROL_DISTINCTION.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                latest = RELATIONAL_CARE_CONTROL_DISTINCTION.latest_evaluation(
                    relation_id,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-THOR-CARE-CONTROL-DISTINCTION-1.0",
                        "relation_id": relation_id,
                        "care_control_distinction": latest,
                        "care_control_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_care_control_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/growth/do-not-chase-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            week_key = str(
                (query.get("week_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_DO_NOT_CHASE_GUARDRAIL.list_evaluations(
                    relation_id,
                    week_key=week_key,
                    limit=limit,
                )
                latest = RELATIONAL_DO_NOT_CHASE_GUARDRAIL.latest_evaluation(
                    relation_id,
                    week_key=week_key,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-DO-NOT-CHASE-GUARDRAIL-1.0",
                        "relation_id": relation_id,
                        "week_key": week_key,
                        "do_not_chase_guardrail": latest,
                        "do_not_chase_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_do_not_chase_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/simulator/hydraulic/uncertainty-envelope":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            source_ref = str(
                (query.get("source_ref") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CAP213_HYDRAULIC_UNCERTAINTY_ENVELOPE.list_receipts(
                    relation_id,
                    source_ref=source_ref,
                    limit=limit,
                )
                latest = RELATIONAL_CAP213_HYDRAULIC_UNCERTAINTY_ENVELOPE.latest_receipt(
                    relation_id,
                    source_ref=source_ref,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-HYDRAULIC-UNCERTAINTY-ENVELOPE-1.0",
                        "relation_id": relation_id,
                        "source_ref": source_ref,
                        "hydraulic_uncertainty_envelope": latest,
                        "hydraulic_uncertainty_envelope_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_hydraulic_uncertainty_envelope_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/simulator/hydraulic/qualified-flow":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            source_ref = str(
                (query.get("source_ref") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CAP212_HYDRAULIC_QUALIFIED_FLOW.list_receipts(
                    relation_id,
                    source_ref=source_ref,
                    limit=limit,
                )
                latest = RELATIONAL_CAP212_HYDRAULIC_QUALIFIED_FLOW.latest_receipt(
                    relation_id,
                    source_ref=source_ref,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-HYDRAULIC-QUALIFIED-FLOW-1.0",
                        "relation_id": relation_id,
                        "source_ref": source_ref,
                        "hydraulic_qualified_flow": latest,
                        "hydraulic_qualified_flow_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_hydraulic_qualified_flow_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/simulator/hydraulic/strength":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            source_ref = str(
                (query.get("source_ref") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CAP211_HYDRAULIC_STRENGTH.list_receipts(
                    relation_id,
                    source_ref=source_ref,
                    limit=limit,
                )
                latest = RELATIONAL_CAP211_HYDRAULIC_STRENGTH.latest_receipt(
                    relation_id,
                    source_ref=source_ref,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-HYDRAULIC-STRENGTH-1.0",
                        "relation_id": relation_id,
                        "source_ref": source_ref,
                        "hydraulic_strength": latest,
                        "hydraulic_strength_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_hydraulic_strength_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/simulator/hydraulic/diameter":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            source_ref = str(
                (query.get("source_ref") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CAP210_HYDRAULIC_DIAMETER.list_receipts(
                    relation_id,
                    source_ref=source_ref,
                    limit=limit,
                )
                latest = RELATIONAL_CAP210_HYDRAULIC_DIAMETER.latest_receipt(
                    relation_id,
                    source_ref=source_ref,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-HYDRAULIC-DIAMETER-1.0",
                        "relation_id": relation_id,
                        "source_ref": source_ref,
                        "hydraulic_diameter": latest,
                        "hydraulic_diameter_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_hydraulic_diameter_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/simulator/hydraulic/pressure":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            source_ref = str(
                (query.get("source_ref") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CAP209_HYDRAULIC_PRESSURE.list_receipts(
                    relation_id,
                    source_ref=source_ref,
                    limit=limit,
                )
                latest = RELATIONAL_CAP209_HYDRAULIC_PRESSURE.latest_receipt(
                    relation_id,
                    source_ref=source_ref,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-HYDRAULIC-PRESSURE-1.0",
                        "relation_id": relation_id,
                        "source_ref": source_ref,
                        "hydraulic_pressure": latest,
                        "hydraulic_pressure_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_hydraulic_pressure_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/simulator/naughty-test/zero-mutation":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            cap201_run_id = str(
                (query.get("cap201_run_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_CAP208_NT_ZERO_MUTATION_RECEIPT.list_receipts(
                        relation_id,
                        cap201_run_id=cap201_run_id,
                        limit=limit,
                    )
                )
                latest = (
                    RELATIONAL_CAP208_NT_ZERO_MUTATION_RECEIPT.latest_receipt(
                        relation_id,
                        cap201_run_id=cap201_run_id,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-NAUGHTY-TEST-ZERO-MUTATION-RECEIPT-1.0",
                        "relation_id": relation_id,
                        "cap201_run_id": cap201_run_id,
                        "naughty_test_zero_mutation_receipt": latest,
                        "naughty_test_zero_mutation_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_naughty_test_zero_mutation_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/simulator/naughty-test/convergence":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            cap201_run_id = str(
                (query.get("cap201_run_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CAP207_NT_CONVERGENCE_CHECK.list_receipts(
                    relation_id,
                    cap201_run_id=cap201_run_id,
                    limit=limit,
                )
                latest = RELATIONAL_CAP207_NT_CONVERGENCE_CHECK.latest_receipt(
                    relation_id,
                    cap201_run_id=cap201_run_id,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-NAUGHTY-TEST-CONVERGENCE-CHECK-1.0",
                        "relation_id": relation_id,
                        "cap201_run_id": cap201_run_id,
                        "naughty_test_convergence_check": latest,
                        "naughty_test_convergence_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_naughty_test_convergence_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/simulator/naughty-test/controller-initiator-metrics":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            cap201_run_id = str(
                (query.get("cap201_run_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_CAP206_NT_CONTROLLER_INITIATOR_METRICS.list_receipts(
                        relation_id,
                        cap201_run_id=cap201_run_id,
                        limit=limit,
                    )
                )
                latest = (
                    RELATIONAL_CAP206_NT_CONTROLLER_INITIATOR_METRICS.latest_receipt(
                        relation_id,
                        cap201_run_id=cap201_run_id,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-NAUGHTY-TEST-CONTROLLER-INITIATOR-METRICS-1.0",
                        "relation_id": relation_id,
                        "cap201_run_id": cap201_run_id,
                        "naughty_test_controller_initiator_metrics": latest,
                        "naughty_test_controller_initiator_metrics_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_naughty_test_controller_initiator_metrics_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/simulator/naughty-test/s-rung-distribution":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            cap201_run_id = str(
                (query.get("cap201_run_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_CAP205_NT_S_RUNG_DISTRIBUTION.list_receipts(
                        relation_id,
                        cap201_run_id=cap201_run_id,
                        limit=limit,
                    )
                )
                latest = (
                    RELATIONAL_CAP205_NT_S_RUNG_DISTRIBUTION.latest_receipt(
                        relation_id,
                        cap201_run_id=cap201_run_id,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-NAUGHTY-TEST-S-RUNG-DISTRIBUTION-1.0",
                        "relation_id": relation_id,
                        "cap201_run_id": cap201_run_id,
                        "naughty_test_s_rung_distribution": latest,
                        "naughty_test_s_rung_distribution_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_naughty_test_s_rung_distribution_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/simulator/naughty-test/r-rung-distribution":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            cap201_run_id = str(
                (query.get("cap201_run_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_CAP204_NT_R_RUNG_DISTRIBUTION.list_receipts(
                        relation_id,
                        cap201_run_id=cap201_run_id,
                        limit=limit,
                    )
                )
                latest = (
                    RELATIONAL_CAP204_NT_R_RUNG_DISTRIBUTION.latest_receipt(
                        relation_id,
                        cap201_run_id=cap201_run_id,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-NAUGHTY-TEST-R-RUNG-DISTRIBUTION-1.0",
                        "relation_id": relation_id,
                        "cap201_run_id": cap201_run_id,
                        "naughty_test_r_rung_distribution": latest,
                        "naughty_test_r_rung_distribution_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_naughty_test_r_rung_distribution_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/simulator/naughty-test/s-lattice":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            cap201_run_id = str(
                (query.get("cap201_run_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CAP203_NT_S_LATTICE.list_receipts(
                    relation_id,
                    cap201_run_id=cap201_run_id,
                    limit=limit,
                )
                latest = RELATIONAL_CAP203_NT_S_LATTICE.latest_receipt(
                    relation_id,
                    cap201_run_id=cap201_run_id,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-NAUGHTY-TEST-S-LATTICE-1.0",
                        "relation_id": relation_id,
                        "cap201_run_id": cap201_run_id,
                        "naughty_test_s_lattice": latest,
                        "naughty_test_s_lattice_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_naughty_test_s_lattice_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/simulator/naughty-test/million-run":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            dependency_receipt_id = str(
                (query.get("dependency_receipt_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CAP202_NT_MILLION_RUN.list_receipts(
                    relation_id,
                    dependency_receipt_id=dependency_receipt_id,
                    limit=limit,
                )
                latest = RELATIONAL_CAP202_NT_MILLION_RUN.latest_receipt(
                    relation_id,
                    dependency_receipt_id=dependency_receipt_id,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-NAUGHTY-TEST-MILLION-RUN-1.0",
                        "relation_id": relation_id,
                        "dependency_receipt_id": dependency_receipt_id,
                        "naughty_test_million_run": latest,
                        "naughty_test_million_run_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_naughty_test_million_run_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/simulator/naughty-test/monte-carlo":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            dependency_receipt_id = str(
                (query.get("dependency_receipt_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CAP201_NT_MONTE_CARLO.list_runs(
                    relation_id,
                    dependency_receipt_id=dependency_receipt_id,
                    limit=limit,
                )
                latest = RELATIONAL_CAP201_NT_MONTE_CARLO.latest_run(
                    relation_id,
                    dependency_receipt_id=dependency_receipt_id,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": (
                            "MSC-NAUGHTY-TEST-SEEDED-"
                            "MONTE-CARLO-1.0"
                        ),
                        "relation_id": relation_id,
                        "dependency_receipt_id": dependency_receipt_id,
                        "naughty_test_seeded_monte_carlo": latest,
                        "naughty_test_seeded_monte_carlo_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": (
                            "invalid_naughty_test_monte_carlo_query"
                        ),
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/simulator/naughty-test/dependencies":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            dependency_status = str(
                (query.get("dependency_status") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CAP200_NT_DEPENDENCIES.list_receipts(
                    relation_id,
                    dependency_status=dependency_status,
                    limit=limit,
                )
                latest = RELATIONAL_CAP200_NT_DEPENDENCIES.latest_receipt(
                    relation_id,
                    dependency_status=dependency_status,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": (
                            "MSC-NAUGHTY-TEST-DEPENDENCY-"
                            "RESOLVER-1.0"
                        ),
                        "relation_id": relation_id,
                        "dependency_status": dependency_status,
                        "naughty_test_dependency_resolution": latest,
                        "naughty_test_dependency_history": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": (
                            "invalid_naughty_test_dependency_query"
                        ),
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/calibration-profile":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str((query.get("relation_id") or [""])[0]).strip()
            if not relation_id:
                return self.json(400, {"ok": False, "error": "relation_id_required"})
            profile = RELATIONAL_CALIBRATION.current_profile(relation_id)
            return self.json(200, {"ok": True, "profile": profile})
        if parsed.path == "/api/relational/simulations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str((query.get("relation_id") or [""])[0]).strip()
            if not relation_id:
                return self.json(400, {"ok": False, "error": "relation_id_required"})
            try:
                limit = int((query.get("limit") or ["20"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_relational_limit"})
            return self.json(
                200,
                {
                    "ok": True,
                    "runs": RELATIONAL_CALIBRATION.simulation_runs(
                        relation_id,
                        limit=limit,
                    ),
                },
            )
        if parsed.path == "/api/relational/historian/calendar-alignments":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            calendar_key = str(
                (query.get("calendar_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_HISTORIAN.list_calendar_alignments(
                    relation_id,
                    calendar_key=calendar_key,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-CALENDAR-ALIGNMENT-1.0",
                        "relation_id": relation_id,
                        "calendar_key": calendar_key,
                        "alignments": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_calendar_alignment_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian/gaps":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            alignment_id = str(
                (query.get("alignment_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_HISTORIAN.list_gap_calculations(
                    relation_id,
                    alignment_id=alignment_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-GAP-CALCULATION-1.0",
                        "relation_id": relation_id,
                        "alignment_id": alignment_id,
                        "gaps": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_gap_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian/gap-velocities":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            prior_gap_id = str(
                (query.get("prior_gap_id") or [""])[0]
            ).strip() or None
            later_gap_id = str(
                (query.get("later_gap_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_HISTORIAN.list_gap_velocities(
                    relation_id,
                    prior_gap_id=prior_gap_id,
                    later_gap_id=later_gap_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-GAP-VELOCITY-1.0",
                        "relation_id": relation_id,
                        "prior_gap_id": prior_gap_id,
                        "later_gap_id": later_gap_id,
                        "gap_velocities": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_gap_velocity_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian/morphology-comparisons":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            alignment_id = str(
                (query.get("alignment_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_HISTORIAN.list_morphology_comparisons(
                        relation_id,
                        alignment_id=alignment_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-MORPHOLOGY-COMPARISON-1.0",
                        "relation_id": relation_id,
                        "alignment_id": alignment_id,
                        "morphology_comparisons": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_morphology_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian/negative-controls":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            candidate_key = str(
                (query.get("candidate_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_HISTORIAN.list_negative_control_searches(
                        relation_id,
                        candidate_key=candidate_key,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-NEGATIVE-CONTROL-SEARCH-1.0",
                        "relation_id": relation_id,
                        "candidate_key": candidate_key,
                        "negative_control_searches": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_negative_control_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian/contradictory-examples":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            claim_key = str(
                (query.get("claim_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_HISTORIAN
                    .list_contradictory_example_searches(
                        relation_id,
                        claim_key=claim_key,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-CONTRADICTORY-EXAMPLE-SEARCH-1.0",
                        "relation_id": relation_id,
                        "claim_key": claim_key,
                        "contradictory_example_searches": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_contradictory_example_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian/regime-analogues":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            current_episode_id = str(
                (query.get("current_episode_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_HISTORIAN.list_regime_analogue_searches(
                        relation_id,
                        current_episode_id=current_episode_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-REGIME-ANALOGUE-SEARCH-1.0",
                        "relation_id": relation_id,
                        "current_episode_id": current_episode_id,
                        "regime_analogue_searches": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_regime_analogue_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian/outcome-blind-reconstructions":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            historical_cutoff = str(
                (query.get("historical_cutoff") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_HISTORIAN.list_outcome_blind_reconstructions(
                        relation_id,
                        historical_cutoff=historical_cutoff,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-OUTCOME-BLIND-HISTORICAL-RECONSTRUCTION-1.0",
                        "relation_id": relation_id,
                        "historical_cutoff": historical_cutoff,
                        "outcome_blind_reconstructions": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_outcome_blind_reconstruction_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian/source-bounded-histories":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            reconstruction_id = str(
                (query.get("reconstruction_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_HISTORIAN
                    .list_source_bounded_history_assessments(
                        relation_id,
                        reconstruction_id=reconstruction_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-SOURCE-BOUNDED-HISTORY-1.0",
                        "relation_id": relation_id,
                        "reconstruction_id": reconstruction_id,
                        "source_bounded_histories": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_source_bounded_history_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian/lane-isolation-receipts":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_HISTORIAN
                    .list_historical_live_lane_receipts(
                        relation_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-HISTORICAL-LIVE-LANE-ISOLATION-1.0",
                        "relation_id": relation_id,
                        "lane_isolation_receipts": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_historical_live_lane_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian/late-history-reconstructions":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            addendum_id = str(
                (query.get("addendum_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_HISTORIAN
                    .list_late_historical_reconstructions(
                        relation_id,
                        addendum_id=addendum_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-LATE-HISTORY-RECONSTRUCTION-1.0",
                        "relation_id": relation_id,
                        "addendum_id": addendum_id,
                        "late_history_reconstructions": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_late_history_reconstruction_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian/sampling-bias-assessments":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_HISTORIAN
                    .list_sampling_bias_assessments(
                        relation_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-SAMPLING-BIAS-ASSESSMENT-1.0",
                        "relation_id": relation_id,
                        "sampling_bias_assessments": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_sampling_bias_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian/mode-boundaries":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            requested_mode = str(
                (query.get("requested_mode") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_HISTORIAN.list_mode_boundaries(
                    relation_id,
                    requested_mode=requested_mode,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-HISTORIAN-MODE-BOUNDARY-1.0",
                        "relation_id": relation_id,
                        "requested_mode": requested_mode,
                        "mode_boundaries": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_historian_mode_boundary_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian/reconstruction-cursors":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_HISTORIAN.list_historical_reconstruction_cursors(
                        relation_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-HISTORIAN-RECONSTRUCTION-CURSOR-1.0",
                        "relation_id": relation_id,
                        "reconstruction_cursors": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_historical_reconstruction_cursor_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian/growth-tracker-source-guards":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            local_date = str(
                (query.get("local_date") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_HISTORIAN.list_growth_tracker_source_guards(
                        relation_id,
                        local_date=local_date,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-HISTORIAN-GROWTH-TRACKER-SOURCE-GUARD-1.0",
                        "relation_id": relation_id,
                        "local_date": local_date,
                        "source_guards": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_growth_tracker_source_guard_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian/addenda":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            close_date = str(
                (query.get("close_date") or [""])[0]
            ).strip() or None
            active_raw = str(
                (query.get("active_only") or ["false"])[0]
            ).strip().lower()
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_HISTORIAN.list_late_evidence_addenda(
                    relation_id,
                    close_date=close_date,
                    active_only=active_raw
                    in {"1", "true", "yes", "on"},
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-RELATIONAL-LATE-EVIDENCE-ADDENDUM-1.0",
                        "relation_id": relation_id,
                        "close_date": close_date,
                        "addenda": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_relational_late_evidence_addendum_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/historian":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str((query.get("relation_id") or [""])[0]).strip()
            if not relation_id:
                return self.json(400, {"ok": False, "error": "relation_id_required"})
            try:
                limit = int((query.get("limit") or ["200"])[0])
                return self.json(
                    200,
                    RELATIONAL_HISTORIAN.query_patterns(
                        relation_id,
                        context_regime=str((query.get("context_regime") or [""])[0]).strip() or None,
                        domain=str((query.get("domain") or [""])[0]).strip() or None,
                        limit=limit,
                    ),
                )
            except KeyError:
                return self.json(404, {"ok": False, "error": "relational_entity_not_found"})
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_relational_historian_query"})
        if parsed.path == "/api/relational/growth":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str((query.get("relation_id") or [""])[0]).strip()
            if not relation_id:
                return self.json(400, {"ok": False, "error": "relation_id_required"})
            try:
                limit = int((query.get("limit") or ["100"])[0])
                return self.json(200, RELATIONAL_GROWTH.state(relation_id, limit=limit))
            except KeyError:
                return self.json(404, {"ok": False, "error": "relational_entity_not_found"})
        if parsed.path == "/api/relational/eod":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str((query.get("relation_id") or [""])[0]).strip()
            if not relation_id:
                return self.json(400, {"ok": False, "error": "relation_id_required"})
            try:
                limit = int((query.get("limit") or ["30"])[0])
                return self.json(200, RELATIONAL_EOD.state(relation_id, limit=limit))
            except KeyError:
                return self.json(404, {"ok": False, "error": "relational_entity_not_found"})
        if parsed.path == "/api/relational/calibration-overlay":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str((query.get("relation_id") or [""])[0]).strip()
            if not relation_id:
                return self.json(400, {"ok": False, "error": "relation_id_required"})
            try:
                limit = int((query.get("limit") or ["200"])[0])
                return self.json(200, RELATIONAL_OVERLAY.state(relation_id, limit=limit))
            except KeyError:
                return self.json(404, {"ok": False, "error": "relational_entity_not_found"})
        if parsed.path == "/api/relational/actions/escalation":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE.list_escalation_classifications(
                        relation_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ACTION-ESCALATION-1.0",
                        "relation_id": relation_id,
                        "escalation_classifications": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_escalation_classification_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/actions/reinitiation":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE.list_reinitiation_classifications(
                        relation_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ACTION-REINITIATION-1.0",
                        "relation_id": relation_id,
                        "reinitiation_classifications": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_reinitiation_classification_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/actions/sustain":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE.list_sustain_classifications(
                        relation_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ACTION-SUSTAIN-1.0",
                        "relation_id": relation_id,
                        "sustain_classifications": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_sustain_classification_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/evidence/targeted-return-credit":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE
                    .list_targeted_return_credit_guards(
                        relation_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-EVIDENCE-TARGETED-RETURN-CREDIT-1.0",
                        "relation_id": relation_id,
                        "targeted_return_credit_guards": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_targeted_return_credit_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/context/manual-prior-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            context_key = str(
                (query.get("context_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CONTEXT_MANUAL.list_evaluations(
                    relation_id,
                    context_key=context_key,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-CONTEXT-MANUAL-ENGINE-1.0",
                        "relation_id": relation_id,
                        "context_manual_prior_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_context_manual_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/context/communication-style-prior-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            style_key = str(
                (query.get("style_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_COMMUNICATION_STYLE.list_evaluations(
                    relation_id,
                    style_key=style_key,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-COMMUNICATION-STYLE-PRIOR-1.0",
                        "relation_id": relation_id,
                        "communication_style_prior_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_communication_style_prior_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/context/autonomy-preference-prior-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            preference_key = str(
                (query.get("preference_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_AUTONOMY_PREFERENCE.list_evaluations(
                    relation_id,
                    preference_key=preference_key,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-AUTONOMY-PREFERENCE-PRIOR-1.0",
                        "relation_id": relation_id,
                        "autonomy_preference_prior_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_autonomy_preference_prior_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/context/ordinary-life-pattern-prior-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            pattern_key = str(
                (query.get("pattern_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_ORDINARY_LIFE_PATTERN.list_evaluations(
                    relation_id,
                    pattern_key=pattern_key,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ORDINARY-LIFE-PATTERN-PRIOR-1.0",
                        "relation_id": relation_id,
                        "ordinary_life_pattern_prior_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_ordinary_life_pattern_prior_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/context/implementation-reliability-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            horizon_kind = str(
                (query.get("horizon_kind") or [""])[0]
            ).strip() or None
            link_key = str(
                (query.get("link_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_IMPLEMENTATION_RELIABILITY.list_evaluations(
                    relation_id,
                    horizon_kind=horizon_kind,
                    link_key=link_key,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-IMPLEMENTATION-RELIABILITY-1.0",
                        "relation_id": relation_id,
                        "implementation_reliability_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_implementation_reliability_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/integration/ordinary-life-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            horizon_kind = str(
                (query.get("horizon_kind") or [""])[0]
            ).strip() or None
            domain_key = str(
                (query.get("domain_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_ORDINARY_LIFE_INTEGRATION.list_evaluations(
                    relation_id,
                    horizon_kind=horizon_kind,
                    domain_key=domain_key,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ORDINARY-LIFE-INTEGRATION-1.0",
                        "relation_id": relation_id,
                        "ordinary_life_integration_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_ordinary_life_integration_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/integration/family-child-bridge-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            horizon_kind = str(
                (query.get("horizon_kind") or [""])[0]
            ).strip() or None
            reference_kind = str(
                (query.get("reference_kind") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_FAMILY_CHILD_BRIDGE.list_evaluations(
                    relation_id,
                    horizon_kind=horizon_kind,
                    reference_kind=reference_kind,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-FAMILY-CHILD-BRIDGE-1.0",
                        "relation_id": relation_id,
                        "family_child_bridge_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_family_child_bridge_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/lane/topic-state-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            horizon_kind = str(
                (query.get("horizon_kind") or [""])[0]
            ).strip() or None
            topic_key = str(
                (query.get("topic_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_TOPIC_LANE_STATE.list_evaluations(
                    relation_id,
                    horizon_kind=horizon_kind,
                    topic_key=topic_key,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-TOPIC-LANE-STATE-1.0",
                        "relation_id": relation_id,
                        "topic_lane_state_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_topic_lane_state_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/integration/external-social-circle-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            horizon_kind = str(
                (query.get("horizon_kind") or [""])[0]
            ).strip() or None
            identity_key = str(
                (query.get("identity_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_EXTERNAL_SOCIAL_CIRCLE_INTEGRATION.list_evaluations(
                    relation_id,
                    horizon_kind=horizon_kind,
                    identity_key=identity_key,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-EXTERNAL-SOCIAL-CIRCLE-INTEGRATION-1.0",
                        "relation_id": relation_id,
                        "external_social_circle_integration_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_external_social_circle_integration_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/selection/formal-selection-hold-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            horizon_kind = str(
                (query.get("horizon_kind") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_FORMAL_SELECTION_HOLD.list_evaluations(
                    relation_id,
                    horizon_kind=horizon_kind,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-FORMAL-SELECTION-HOLD-1.0",
                        "relation_id": relation_id,
                        "formal_selection_hold_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_formal_selection_hold_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/ontology/relationship-system-title-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            horizon_kind = str(
                (query.get("horizon_kind") or [""])[0]
            ).strip() or None
            relationship_system_state = str(
                (query.get("relationship_system_state") or [""])[0]
            ).strip() or None
            relationship_title_state = str(
                (query.get("relationship_title_state") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_RELATIONSHIP_SYSTEM_TITLE.list_evaluations(
                    relation_id,
                    horizon_kind=horizon_kind,
                    relationship_system_state=relationship_system_state,
                    relationship_title_state=relationship_title_state,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-RELATIONSHIP-SYSTEM-TITLE-ONTOLOGY-1.0",
                        "relation_id": relation_id,
                        "relationship_system_title_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_relationship_system_title_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/context/dyadic-attention-priority-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            candidate_key = str(
                (query.get("candidate_key") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_DYADIC_ATTENTION_PRIORITY.list_evaluations(
                    relation_id,
                    candidate_key=candidate_key,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-DYADIC-ATTENTION-PRIORITY-CANDIDATE-1.0",
                        "relation_id": relation_id,
                        "dyadic_attention_priority_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_dyadic_attention_priority_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/shared-interface/c-te-ontology-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_SHARED_INTERFACE_ONTOLOGY.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-SHARED-INTERFACE-C-TE-ONTOLOGY-1.0",
                        "relation_id": relation_id,
                        "shared_interface_ontology_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_shared_interface_ontology_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/shared-interface/c-state-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_C_SHARED_INTERFACE_STATE.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-C-SHARED-INTERFACE-STATE-1.0",
                        "relation_id": relation_id,
                        "c_shared_interface_state_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_c_shared_interface_state_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/core-wall/f-state-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_F_FRIENDSHIP_STATE.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-F-FRIENDSHIP-STATE-1.0",
                        "relation_id": relation_id,
                        "f_friendship_state_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_f_friendship_state_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/core-wall/i-state-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_I_INTIMACY_STATE.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-I-INTIMACY-STATE-1.0",
                        "relation_id": relation_id,
                        "i_intimacy_state_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_i_intimacy_state_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/core-wall/cp-state-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CP_CHOSEN_PERSON_STATE.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-CP-CHOSEN-PERSON-STATE-1.0",
                        "relation_id": relation_id,
                        "cp_chosen_person_state_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_cp_chosen_person_state_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/core-wall/aff-state-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_AFF_AFFECTION_STATE.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-AFF-AFFECTION-STATE-1.0",
                        "relation_id": relation_id,
                        "aff_affection_state_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_aff_affection_state_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/core-wall/private-affection-coregulation-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            supported_raw = str(
                (
                    query.get("preformal_coregulation_supported")
                    or [""]
                )[0]
            ).strip().lower()
            supported = None
            if supported_raw:
                if supported_raw not in {"true", "false"}:
                    return self.json(
                        400,
                        {
                            "ok": False,
                            "error": "invalid_private_affection_coregulation_query",
                            "detail": (
                                "preformal_coregulation_supported must be "
                                "true or false"
                            ),
                        },
                    )
                supported = supported_raw == "true"
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_PRIVATE_AFFECTION_COREGULATION
                    .list_evaluations(
                        relation_id,
                        preformal_coregulation_supported=supported,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-PRIVATE-AFFECTION-COREGULATION-1.0",
                        "relation_id": relation_id,
                        "private_affection_coregulation_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_private_affection_coregulation_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/r-domain/five-band-wall-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_R_FIVE_BAND_WALL.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-R-FIVE-BAND-WALL-1.0",
                        "relation_id": relation_id,
                        "r_five_band_wall_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_r_five_band_wall_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/s-domain/five-band-wall-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_S_FIVE_BAND_WALL.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-S-FIVE-BAND-WALL-1.0",
                        "relation_id": relation_id,
                        "s_five_band_wall_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_s_five_band_wall_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/rc-controller/vector-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_RC_CONTROLLER_VECTOR.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-RC-CONTROLLER-VECTOR-1.0",
                        "relation_id": relation_id,
                        "rc_controller_vector_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_rc_controller_vector_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/upper-band/dc-r6-diagnostic-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_DC_R6_DIAGNOSTIC.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-DC-R6-DIAGNOSTIC-1.0",
                        "relation_id": relation_id,
                        "dc_r6_diagnostic_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_dc_r6_diagnostic_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/upper-band/rel-r6-diagnostic-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_REL_R6_DIAGNOSTIC.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-REL-R6-DIAGNOSTIC-1.0",
                        "relation_id": relation_id,
                        "rel_r6_diagnostic_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_rel_r6_diagnostic_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/upper-band/gi-r6-diagnostic-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_GI_R6_DIAGNOSTIC.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-GI-R6-DIAGNOSTIC-1.0",
                        "relation_id": relation_id,
                        "gi_r6_diagnostic_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_gi_r6_diagnostic_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/upper-band/ch-r6-diagnostic-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_CH_R6_DIAGNOSTIC.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-CH-R6-DIAGNOSTIC-1.0",
                        "relation_id": relation_id,
                        "ch_r6_diagnostic_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_ch_r6_diagnostic_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/upper-band/behavioral-selection-coordinate-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_BEHAVIORAL_SELECTION.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-BEHAVIORAL-SELECTION-COORDINATE-1.0",
                        "relation_id": relation_id,
                        "behavioral_selection_coordinate_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_behavioral_selection_coordinate_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/upper-band/formal-selection-coordinate-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_FORMAL_SELECTION.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-FORMAL-SELECTION-COORDINATE-1.0",
                        "relation_id": relation_id,
                        "formal_selection_coordinate_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_formal_selection_coordinate_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/epistemic/known-observed-shadow-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_KNOWN_OBSERVED_SHADOW.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-KNOWN-OBSERVED-SHADOW-OVERLAY-1.0",
                        "relation_id": relation_id,
                        "known_observed_shadow_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_known_observed_shadow_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/epistemic/local-nonproof-aggregate-absence-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_LOCAL_NONPROOF_AGGREGATE_ABSENCE.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-LOCAL-NONPROOF-AGGREGATE-ABSENCE-1.0",
                        "relation_id": relation_id,
                        "local_nonproof_aggregate_absence_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_local_nonproof_aggregate_absence_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/semantic/love-observed-known-shadow-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_LOVE_OBSERVED_KNOWN_SHADOW.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-LOVE-OBSERVED-KNOWN-SHADOW-1.0",
                        "relation_id": relation_id,
                        "love_observed_known_shadow_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_love_observed_known_shadow_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/floor/structural-floor-level-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_STRUCTURAL_FLOOR_LEVEL.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-STRUCTURAL-FLOOR-LEVEL-1.0",
                        "relation_id": relation_id,
                        "structural_floor_level_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_structural_floor_level_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/floor/floor-confidence-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_FLOOR_CONFIDENCE.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-FLOOR-CONFIDENCE-1.0",
                        "relation_id": relation_id,
                        "floor_confidence_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_floor_confidence_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/settlement/settlement-density-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_SETTLEMENT_DENSITY.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-SETTLEMENT-DENSITY-1.0",
                        "relation_id": relation_id,
                        "settlement_density_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_settlement_density_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/frontier/frontier-model-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_FRONTIER_MODEL.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-FRONTIER-MODEL-1.0",
                        "relation_id": relation_id,
                        "frontier_model_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_frontier_model_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/vapor/vapor-field-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_VAPOR_FIELD.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-VAPOR-FIELD-1.0",
                        "relation_id": relation_id,
                        "vapor_field_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_vapor_field_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/depth/inspectable-depth-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_INSPECTABLE_DEPTH.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-INSPECTABLE-DEPTH-1.0",
                        "relation_id": relation_id,
                        "inspectable_depth_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_inspectable_depth_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/depth/state-valence-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_STATE_VALENCE_ORTHOGONALITY.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-STATE-VALENCE-ORTHOGONALITY-1.0",
                        "relation_id": relation_id,
                        "state_valence_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_state_valence_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/depth/selection-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_SELECTION_ORTHOGONALITY.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-SELECTION-ORTHOGONALITY-1.0",
                        "relation_id": relation_id,
                        "selection_orthogonality_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_selection_orthogonality_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/enactment/orthogonality-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_ENACTMENT_ORTHOGONALITY.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ENACTMENT-ORTHOGONALITY-1.0",
                        "relation_id": relation_id,
                        "enactment_orthogonality_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_enactment_orthogonality_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/enactment/actor-romantic-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_ACTOR_ROMANTIC_ENACTMENT.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-ACTOR-RESOLVED-ROMANTIC-ENACTMENT-1.0",
                        "relation_id": relation_id,
                        "actor_romantic_enactment_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_actor_romantic_enactment_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/enactment/physical-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_PHYSICAL_ENACTMENT_CHANNEL.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-PHYSICAL-ENACTMENT-CHANNEL-1.0",
                        "relation_id": relation_id,
                        "physical_enactment_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_physical_enactment_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/enactment/relationship-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_RELATIONSHIP_ENACTMENT_CHANNEL.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-RELATIONSHIP-ENACTMENT-CHANNEL-1.0",
                        "relation_id": relation_id,
                        "relationship_enactment_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_relationship_enactment_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/bands/gap-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_BAND_GAP_CALCULATION.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-BAND-GAP-CALCULATION-1.0",
                        "relation_id": relation_id,
                        "band_gap_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_band_gap_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/escalation/local-global-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_LOCAL_GLOBAL_ESCALATION.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-LOCAL-GLOBAL-ESCALATION-1.0",
                        "relation_id": relation_id,
                        "local_global_escalation_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_local_global_escalation_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/settlement/high-state-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_HIGH_STATE_SETTLEMENT_POLICY.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-HIGH-STATE-SETTLEMENT-POLICY-1.0",
                        "relation_id": relation_id,
                        "high_state_settlement_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_high_state_settlement_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/gates/support-mode-consent-guard-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_SUPPORT_MODE_CONSENT_GUARD.list_evaluations(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-SUPPORT-MODE-FUTURE-PHYSICAL-CONSENT-GUARD-1.0",
                        "relation_id": relation_id,
                        "support_mode_consent_guard_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_support_mode_consent_guard_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/gates/distress-discussion-boundary-guard-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_DISTRESS_DISCUSSION_BOUNDARY_GUARD
                    .list_evaluations(
                        relation_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-DISTRESS-DISCLOSURE-DISCUSSION-BOUNDARY-GUARD-1.0",
                        "relation_id": relation_id,
                        "distress_discussion_boundary_guard_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_distress_discussion_boundary_guard_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/gates/boundary-respect-continuity-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            continuity_raw = str(
                (query.get("continuity_supported") or [""])[0]
            ).strip().lower()
            continuity_supported = None
            if continuity_raw:
                if continuity_raw not in {"true", "false"}:
                    return self.json(
                        400,
                        {
                            "ok": False,
                            "error": "invalid_boundary_respect_continuity_query",
                            "detail": "continuity_supported must be true or false",
                        },
                    )
                continuity_supported = continuity_raw == "true"
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_BOUNDARY_RESPECT_CONTINUITY.list_evaluations(
                    relation_id,
                    continuity_supported=continuity_supported,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-BOUNDARY-RESPECT-CONTINUITY-1.0",
                        "relation_id": relation_id,
                        "boundary_respect_continuity_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_boundary_respect_continuity_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/gates/no-probe-recommendation-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            gate_id = str(
                (query.get("gate_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE
                    .list_no_probe_recommendation_evaluations(
                        relation_id,
                        gate_id=gate_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-NO-PROBE-RECOMMENDATION-1.0",
                        "relation_id": relation_id,
                        "no_probe_recommendation_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_no_probe_recommendation_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/gates/consent-probability-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            gate_id = str(
                (query.get("gate_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE
                    .list_consent_probability_evaluations(
                        relation_id,
                        gate_id=gate_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-CONSENT-PROBABILITY-GATE-1.0",
                        "relation_id": relation_id,
                        "consent_probability_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_consent_probability_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/gates/anti-romanticization-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE
                    .list_anti_romanticization_evaluations(
                        relation_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ANTI-ROMANTICIZATION-1.0",
                        "relation_id": relation_id,
                        "anti_romanticization_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_anti_romanticization_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/gates/room-sleep-private-space-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            gate_id = str(
                (query.get("gate_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE
                    .list_room_sleep_private_space_evaluations(
                        relation_id,
                        gate_id=gate_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-ROOM-SLEEP-PRIVATE-SPACE-GATE-1.0",
                        "relation_id": relation_id,
                        "room_sleep_private_space_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_room_sleep_private_space_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/gates/severe-intoxication-safety-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            gate_id = str(
                (query.get("gate_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE
                    .list_severe_intoxication_safety_evaluations(
                        relation_id,
                        gate_id=gate_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-SEVERE-INTOXICATION-SAFETY-1.0",
                        "relation_id": relation_id,
                        "severe_intoxication_safety_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_severe_intoxication_safety_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/gates/status-distinction-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            status_scope = str(
                (query.get("status_scope") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE
                    .list_boundary_status_distinction_evaluations(
                        relation_id,
                        status_scope=status_scope,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-BOUNDARY-STATUS-DISTINCTION-1.0",
                        "relation_id": relation_id,
                        "boundary_status_distinction_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_boundary_status_distinction_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/gates/conditional-boundary-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            gate_id = str(
                (query.get("gate_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE
                    .list_conditional_boundary_evaluations(
                        relation_id,
                        gate_id=gate_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-CONDITIONAL-BOUNDARY-EVALUATION-1.0",
                        "relation_id": relation_id,
                        "conditional_boundary_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_conditional_boundary_evaluation_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/gates/hard-boundary-evaluations":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            gate_id = str(
                (query.get("gate_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE
                    .list_hard_boundary_evaluations(
                        relation_id,
                        gate_id=gate_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-HARD-BOUNDARY-EVALUATION-1.0",
                        "relation_id": relation_id,
                        "hard_boundary_evaluations": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_hard_boundary_evaluation_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/boundary-registry":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["100"])[0])
                items = (
                    RELATIONAL_STORE
                    .list_boundary_registry_snapshots(
                        relation_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-BOUNDARY-REGISTRY-1.0",
                        "relation_id": relation_id,
                        "boundary_registry_snapshots": items,
                        "write_authority":
                            "owner-reviewed boundary migration only",
                        "gate_state_mutated_by_read": False,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_boundary_registry_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/actions/shared-time-agency":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            actor_person_id = str(
                (query.get("actor_person_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE
                    .list_shared_time_agency_assessments(
                        relation_id,
                        actor_person_id=actor_person_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-ACTION-SHARED-TIME-AGENCY-1.0",
                        "relation_id": relation_id,
                        "shared_time_agency_assessments": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_shared_time_agency_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/actions/domain-separation":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE
                    .list_domain_separation_assessments(
                        relation_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema":
                            "MSC-ACTION-DOMAIN-SEPARATION-1.0",
                        "relation_id": relation_id,
                        "domain_separation_assessments": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {
                        "ok": False,
                        "error": "relational_entity_not_found",
                    },
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_domain_separation_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/actions/branch-steer":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = RELATIONAL_STORE.list_branch_steer_classifications(
                    relation_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ACTION-BRANCH-STEER-1.0",
                        "relation_id": relation_id,
                        "branch_steer_classifications": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_branch_steer_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/actions/horizontal-agency":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                actor_person_id = str(
                    (query.get("actor_person_id") or [""])[0]
                ).strip() or None
                items = RELATIONAL_STORE.list_horizontal_agency_progressions(
                    relation_id,
                    actor_person_id=actor_person_id,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ACTION-HORIZONTAL-AGENCY-1.0",
                        "relation_id": relation_id,
                        "horizontal_agency_progressions": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_horizontal_agency_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/actions/expressive-frontier":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                actor_person_id = str(
                    (query.get("actor_person_id") or [""])[0]
                ).strip() or None
                domain = str(
                    (query.get("domain") or [""])[0]
                ).strip() or None
                items = RELATIONAL_STORE.list_expressive_frontiers(
                    relation_id,
                    actor_person_id=actor_person_id,
                    domain=domain,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ACTION-EXPRESSIVE-FRONTIER-1.0",
                        "relation_id": relation_id,
                        "expressive_frontiers": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_expressive_frontier_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/actions/receive-frontier":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                receiver_person_id = str(
                    (query.get("receiver_person_id") or [""])[0]
                ).strip() or None
                domain = str(
                    (query.get("domain") or [""])[0]
                ).strip() or None
                items = RELATIONAL_STORE.list_receive_frontiers(
                    relation_id,
                    receiver_person_id=receiver_person_id,
                    domain=domain,
                    limit=limit,
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ACTION-RECEIVE-FRONTIER-1.0",
                        "relation_id": relation_id,
                        "receive_frontiers": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_receive_frontier_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/actions/receive-reciprocity":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE.list_receive_reciprocity_distinctions(
                        relation_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ACTION-RECEIVE-RECIPROCITY-1.0",
                        "relation_id": relation_id,
                        "receive_reciprocity_distinctions": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_receive_reciprocity_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/actions/reciprocity":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            probe_event_id = str(
                (query.get("probe_event_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE.list_reciprocity_classifications(
                        relation_id,
                        probe_event_id=probe_event_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ACTION-RECIPROCITY-1.0",
                        "relation_id": relation_id,
                        "probe_event_id": probe_event_id,
                        "reciprocity_classifications": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error":
                            "invalid_reciprocity_classification_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/actions/initiator":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE.list_initiator_classifications(
                        relation_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ACTION-INITIATOR-1.0",
                        "relation_id": relation_id,
                        "initiator_classifications": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_initiator_classification_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/actions/s-ladder":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            event_id = str(
                (query.get("event_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE.list_s_action_ladder_assessments(
                        relation_id,
                        event_id=event_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ACTION-S-LADDER-1.0",
                        "relation_id": relation_id,
                        "event_id": event_id,
                        "s_action_ladder": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_s_action_ladder_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/actions/r-ladder":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str(
                (query.get("relation_id") or [""])[0]
            ).strip()
            if not relation_id:
                return self.json(
                    400,
                    {"ok": False, "error": "relation_id_required"},
                )
            event_id = str(
                (query.get("event_id") or [""])[0]
            ).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
                items = (
                    RELATIONAL_STORE.list_r_action_ladder_assessments(
                        relation_id,
                        event_id=event_id,
                        limit=limit,
                    )
                )
                return self.json(
                    200,
                    {
                        "ok": True,
                        "schema": "MSC-ACTION-R-LADDER-1.0",
                        "relation_id": relation_id,
                        "event_id": event_id,
                        "r_action_ladder": items,
                    },
                )
            except KeyError:
                return self.json(
                    404,
                    {"ok": False, "error": "relational_entity_not_found"},
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_r_action_ladder_query",
                        "detail": str(exc),
                    },
                )

        if parsed.path == "/api/relational/replay":
            query = urllib.parse.parse_qs(parsed.query)
            relation_id = str((query.get("relation_id") or [""])[0]).strip()
            if not relation_id:
                return self.json(400, {"ok": False, "error": "relation_id_required"})
            through_raw = str((query.get("through_sequence") or [""])[0]).strip()
            knowledge_cutoff = str(
                (query.get("knowledge_cutoff") or [""])[0]
            ).strip() or None
            try:
                through = int(through_raw) if through_raw else None
                return self.json(
                    200,
                    RELATIONAL_STORE.replay(
                        relation_id,
                        through_sequence=through,
                        knowledge_cutoff=knowledge_cutoff,
                    ),
                )
            except KeyError:
                return self.json(404, {"ok": False, "error": "relational_entity_not_found"})
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_relational_replay_query",
                        "detail": str(exc),
                    },
                )
        snapshot_prefix = "/api/relational/snapshots/"
        if route.startswith(snapshot_prefix):
            snapshot_id = urllib.parse.unquote(route[len(snapshot_prefix):])
            try:
                return self.json(200, {"ok": True, "snapshot": RELATIONAL_STORE.get_snapshot(snapshot_id)})
            except KeyError:
                return self.json(404, {"ok": False, "error": "relational_snapshot_not_found"})
        if parsed.path == "/api/learning/state":
            query = urllib.parse.parse_qs(parsed.query)
            try:
                limit = int((query.get("limit") or ["100"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_learning_limit"})
            return self.json(200, LEARNING_STORE.state(limit=limit))
        if parsed.path == "/api/learning/observations":
            query = urllib.parse.parse_qs(parsed.query)
            try:
                limit = int((query.get("limit") or ["100"])[0])
                offset = int((query.get("offset") or ["0"])[0])
                review_state = str(
                    (query.get("review_state") or [""])[0]
                ).strip() or None
                training_status = str(
                    (query.get("training_status") or [""])[0]
                ).strip() or None
                source_kind = str(
                    (query.get("source_kind") or [""])[0]
                ).strip() or None
                source_id = str(
                    (query.get("source_id") or [""])[0]
                ).strip() or None
                inventory = LEARNING_STORE.observation_inventory(
                    review_state=review_state,
                    training_status=training_status,
                    source_kind=source_kind,
                    source_id=source_id,
                    limit=limit,
                    offset=offset,
                )
            except ValueError as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_learning_inventory_request",
                        "detail": str(exc),
                    },
                )
            return self.json(200, inventory)
        if parsed.path == "/api/learning/context":
            query = urllib.parse.parse_qs(parsed.query)
            person_id = (query.get("person_id") or [None])[0]
            try:
                limit = int((query.get("limit") or ["100"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_learning_limit"})
            return self.json(200, LEARNING_STORE.context(person_id=person_id, limit=limit))
        if parsed.path == "/api/medical/state":
            return self.json(200, MEDICAL_STORE.state())
        if parsed.path == "/api/calendar/state":
            query = urllib.parse.parse_qs(parsed.query)
            person_id = str((query.get("person_id") or [""])[0]).strip() or None
            if person_id:
                try:
                    self._require_identity_person(person_id)
                except KeyError:
                    return self.json(404, {"ok": False, "error": "identity_person_not_found"})
            try:
                limit = int((query.get("limit") or ["100"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_calendar_limit"})
            return self.json(200, CALENDAR_STORE.state(person_id=person_id, limit=limit))
        if parsed.path == "/api/calendar/timeline":
            query = urllib.parse.parse_qs(parsed.query)
            person_id = str((query.get("person_id") or [""])[0]).strip()
            if not person_id:
                return self.json(400, {"ok": False, "error": "person_id_required"})
            try:
                self._require_identity_person(person_id)
                limit = int((query.get("limit") or ["300"])[0])
            except KeyError:
                return self.json(404, {"ok": False, "error": "identity_person_not_found"})
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_calendar_limit"})
            return self.json(
                200,
                {
                    "ok": True,
                    "events": CALENDAR_STORE.timeline(
                        person_id=person_id,
                        start_at=(query.get("start_at") or [None])[0],
                        end_at=(query.get("end_at") or [None])[0],
                        limit=limit,
                    ),
                },
            )
        if parsed.path == "/api/financial/state":
            query = urllib.parse.parse_qs(parsed.query)
            person_id = str((query.get("person_id") or [""])[0]).strip() or None
            if person_id:
                try:
                    self._require_identity_person(person_id)
                except KeyError:
                    return self.json(404, {"ok": False, "error": "identity_person_not_found"})
            try:
                limit = int((query.get("limit") or ["100"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_financial_limit"})
            return self.json(200, FINANCIAL_STORE.state(person_id=person_id, limit=limit))
        if parsed.path == "/api/financial/transactions":
            query = urllib.parse.parse_qs(parsed.query)
            person_id = str((query.get("person_id") or [""])[0]).strip() or None
            account_id = str((query.get("account_id") or [""])[0]).strip() or None
            try:
                limit = int((query.get("limit") or ["200"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_financial_limit"})
            return self.json(
                200,
                {
                    "ok": True,
                    "transactions": FINANCIAL_STORE.list_transactions(
                        person_id=person_id,
                        account_id=account_id,
                        limit=limit,
                    ),
                },
            )
        if parsed.path == "/api/generation/providers":
            return self.json(200, generation_provider_registry().state())
        if parsed.path == "/api/generation/state":
            query = urllib.parse.parse_qs(parsed.query)
            try:
                limit = int((query.get("limit") or ["100"])[0])
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_generation_limit"})
            return self.json(200, GENERATION_STORE.state(limit=limit))
        if parsed.path == "/api/medical/timeline":
            query = urllib.parse.parse_qs(parsed.query)
            person_id = (query.get("person_id") or [""])[0]
            if not person_id:
                return self.json(400, {"ok": False, "error": "person_id_required"})
            try:
                self._require_identity_person(person_id)
                limit = int((query.get("limit") or ["200"])[0])
                return self.json(200, MEDICAL_STORE.timeline(person_id, limit=limit))
            except KeyError:
                return self.json(404, {"ok": False, "error": "identity_person_not_found"})
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_medical_limit"})
        if route.startswith("/api/medical/events/"):
            event_id = urllib.parse.unquote(route[len("/api/medical/events/"):])
            try:
                return self.json(200, {"ok": True, "event": MEDICAL_STORE.get_event(event_id)})
            except KeyError:
                return self.json(404, {"ok": False, "error": "medical_event_not_found"})
        if route.startswith("/api/generation/jobs/"):
            job_id = urllib.parse.unquote(route[len("/api/generation/jobs/"):])
            try:
                return self.json(200, {"ok": True, "job": GENERATION_STORE.get_job(job_id)})
            except KeyError:
                return self.json(404, {"ok": False, "error": "generation_job_not_found"})
        if parsed.path == "/api/identity/profile":
            query = urllib.parse.parse_qs(parsed.query)
            person_id = (query.get("person_id") or [""])[0]
            if not person_id:
                return self.json(400, {"ok": False, "error": "person_id_required"})
            try:
                return self.json(200, IDENTITY_STORE.resolved_profile(person_id))
            except KeyError:
                return self.json(404, {"ok": False, "error": "identity_person_not_found"})
        if route.startswith("/api/identity/people/"):
            person_id = urllib.parse.unquote(route[len("/api/identity/people/"):])
            try:
                return self.json(200, {"ok": True, **IDENTITY_STORE.get_person(person_id)})
            except KeyError:
                return self.json(404, {"ok": False, "error": "identity_person_not_found"})
        if route.startswith("/api/identity/assertions/"):
            assertion_id = urllib.parse.unquote(route[len("/api/identity/assertions/"):])
            try:
                return self.json(200, {"ok": True, "assertion": IDENTITY_STORE.get_assertion(assertion_id)})
            except KeyError:
                return self.json(404, {"ok": False, "error": "identity_assertion_not_found"})
        if parsed.path == "/api/connector-admin/state":
            if not self._connector_admin_allowed():
                return self._connector_admin_denied()
            status, payload = connector_admin_request("GET", "/internal/status")
            return self.json(status, payload)

        # Critical migration guard: never let an unknown/legacy /master route
        # fall through to server.py's generic SPA. That behavior made old
        # project shells look like live MSC modules and broke navigation.
        if route.startswith("/master/"):
            return self._master_route_not_available(route)
        return super().do_GET()

    def do_POST(self) -> None:
        if self._boot_write_held():
            return
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path.rstrip("/") or "/"
        if route.startswith("/api/connector-admin/"):
            return self._connector_admin_post(route)
        system_prefix = "/api/systems/"
        if route.startswith(system_prefix):
            tail = route[len(system_prefix):].strip("/")
            system_id, sep, action = tail.partition("/")
            if system_id and sep and action in {"review", "activation"}:
                if not self._learning_mutation_allowed():
                    return self._learning_denied()
                try:
                    body = self._body_json()
                    actor = (
                        self._actor_person_id()
                        or body.get("actor")
                        or body.get("reviewer")
                        or "owner-admin"
                    )
                    system_id = urllib.parse.unquote(system_id)
                    if action == "review":
                        result = _system_registry_review(
                            system_id,
                            body.get("action"),
                            actor=str(actor),
                            note=str(body.get("note") or ""),
                        )
                    else:
                        result = _system_registry_activation(
                            system_id,
                            active=bool(body.get("active", True)),
                            targets=body.get("targets")
                            if isinstance(body.get("targets"), list)
                            else [],
                            actor=str(actor),
                            note=str(body.get("note") or ""),
                        )
                    return self.json(200, result)
                except KeyError:
                    return self.json(404, {"ok": False, "error": "system_registry_item_not_found"})
                except (TypeError, ValueError) as exc:
                    return self.json(
                        409,
                        {
                            "ok": False,
                            "error": "system_registry_action_rejected",
                            "detail": str(exc),
                        },
                    )
                except Exception as exc:
                    return self.json(
                        500,
                        {
                            "ok": False,
                            "error": "system_registry_action_failed",
                            "detail": str(exc),
                        },
                    )
        # CAP-238: pure local-fault routing preview, never a repair/test runner.
        # This route runs before any mutation handler and performs no writes.
        if route == "/api/repair/local-fault/preview":
            try:
                body = self._body_json()
                return self.json(200, route_local_fault(body))
            except (ValueError, TypeError):
                return self.json(
                    400, {"ok": False, "error": "invalid_local_fault_preview"}
                )
        if route == "/api/decision/uncertainty-preservation-evaluations":
            try:
                body = self._body_json()
                item = DECISION_UNCERTAINTY_PRESERVATION.evaluate(
                    subject_key=body.get("subject_key"),
                    target_scope=body.get("target_scope"),
                    state_horizon=body.get("state_horizon"),
                    source_packets=body.get("source_packets") or [],
                    coverage=body.get("coverage"),
                    note=body.get("note") or "",
                )
                return self.json(
                    201,
                    {
                        "ok": True,
                        "uncertainty_preservation_evaluation": item,
                    },
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_uncertainty_preservation_request",
                        "detail": str(exc),
                    },
                )
        if route.startswith("/api/identity/"):
            return self._identity_post(route)
        if route == "/api/native-ingest/capture":
            if not self._ingest_callback_allowed():
                return self.json(
                    403,
                    {"ok": False, "error": "ingest_internal_token_required"},
                )
            try:
                body = self._body_json()
                job_ids = body.get("job_ids")
                if not isinstance(job_ids, list):
                    raise ValueError("job_ids must be a list")
                result = capture_ingest_jobs(job_ids)
                return self.json(200 if result.get("ok") else 503, result)
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_native_ingest_capture_request",
                        "detail": str(exc),
                    },
                )
        if route == "/api/native-ingest/reconcile":
            if not self._learning_mutation_allowed():
                return self._learning_denied()
            try:
                body = self._body_json()
                return self.json(
                    200,
                    native_ingest_reconcile(int(body.get("limit", 0))),
                )
            except (TypeError, ValueError) as exc:
                return self.json(
                    400,
                    {
                        "ok": False,
                        "error": "invalid_native_ingest_reconcile_request",
                        "detail": str(exc),
                    },
                )
        if route.startswith("/api/learning/"):
            return self._learning_post(route)
        if route.startswith("/api/medical/"):
            return self._medical_post(route)
        if route.startswith("/api/financial/"):
            return self._financial_post(route)
        if route.startswith("/api/calendar/"):
            return self._calendar_post(route)
        if route.startswith("/api/relational/"):
            return self._relational_post(route)
        if route.startswith("/api/generation/"):
            return self._generation_post(route)
        if route.startswith("/api/projects/"):
            return self._project_post(route)
        if route.startswith("/api/migrations/"):
            return self._migration_post(route)
        return super().do_POST()

    def do_DELETE(self) -> None:
        if self._boot_write_held():
            return
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path.rstrip("/") or "/"
        if route.startswith("/api/ingest"):
            return self._proxy(
                "DELETE",
                cognitive.integrated.INGEST_UPSTREAM,
                label="ingest",
                allow_body=False,
            )
        return self.json(
            405,
            {"ok": False, "error": "method_not_allowed"},
        )


if __name__ == "__main__":
    host = startup_value("MASTER_HOST", lambda: os.environ.get("MASTER_HOST", "0.0.0.0"))
    port = startup_value("MASTER_PORT", lambda: int(os.environ.get("MASTER_PORT", "8000")))
    print(f"MSC portable runtime: http://{host}:{port}/msc")
    print(f"Dashboard: http://{host}:{port}/master/dashboard")
    print(f"Remote access: http://{host}:{port}/master/remote")
    print(f"Secure Connector admin: http://{host}:{port}/master/connector")
    print(f"Notifications: http://{host}:{port}/master/notifications")
    serve_master(host, port, H, server_factory=ThreadingHTTPServer, monitor=_host_notification_monitor, state_dir=cognitive.integrated.master.STATE_DIR)
